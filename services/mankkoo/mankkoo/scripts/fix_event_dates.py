"""One-off script: lists events dated before a lower version of their stream and corrects their dates.

Dates never go backwards within a stream (docs/adr/0002), and the check only guards new events.
Events stored earlier may break it. Correcting them is a deliberate exception to leaving stored
events unchanged.

Back up the database first (`task backup db=<name>`), then run from `services/mankkoo`
against the database in DB_HOST, DB_PORT, DB_NAME, DB_USERNAME and DB_PASSWORD:

    uv run python -m mankkoo.scripts.fix_event_dates                                        # lists the events, changes nothing
    uv run python -m mankkoo.scripts.fix_event_dates --date <stream id>:<version>=<date>    # shows what a correction would do
    uv run python -m mankkoo.scripts.fix_event_dates --date ... --confirm                   # corrects, then rebuilds the views

Run it again afterwards: it should report nothing.
"""

import argparse
import sys
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Iterable, Sequence

import mankkoo.database as db
import mankkoo.views as views


@dataclass(frozen=True)
class DatedEvent:
    version: int
    day: date


@dataclass(frozen=True)
class Break:
    """An event dated before `after`, a lower version of the same stream."""

    event: DatedEvent
    after: DatedEvent


@dataclass(frozen=True)
class Correction:
    stream_id: str
    version: int
    day: date


@dataclass(frozen=True)
class StreamDates:
    id: str
    name: str
    events: list[DatedEvent]


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="List events dated before a lower version of their stream, and correct their dates."
    )
    parser.add_argument(
        "--date",
        dest="corrections",
        action="append",
        default=[],
        type=__parse_correction,
        metavar="STREAM_ID:VERSION=YYYY-MM-DD",
        help="the corrected date of an event; repeat it for every event to correct",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="store the corrections; without it nothing is changed",
    )
    args = parser.parse_args(argv)

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            streams = __load(cur, lock=args.confirm)
            __print_breaks(streams)
            if not args.corrections:
                if args.confirm:
                    print(
                        "\nNothing was changed: supply the corrected dates with --date."
                    )
                return
            __check_and_show(streams, args.corrections)
            if args.confirm:
                __apply(cur, args.corrections)
    if not args.confirm:
        print(
            "\nNothing was changed. Back up the database, then run again with --confirm."
        )
        return
    # updating an event does not notify the running app, so the views are rebuilt here, from all events
    views.update_views(date.min)
    print(f"\nCorrected {len(args.corrections)} events. The views were rebuilt.")


def find_breaks(events: Iterable[DatedEvent]) -> list[Break]:
    """Events in version order; the latest date so far is the one an event must not precede."""
    breaks: list[Break] = []
    latest: DatedEvent | None = None
    for event in events:
        if latest is not None and event.day < latest.day:
            breaks.append(Break(event, latest))
        elif latest is None or event.day > latest.day:
            latest = event
    return breaks


def __parse_correction(text: str) -> Correction:
    try:
        target, day = text.split("=")
        stream_id, version = target.split(":")
        return Correction(
            str(uuid.UUID(stream_id)), int(version), date.fromisoformat(day)
        )
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"'{text}' is not STREAM_ID:VERSION=YYYY-MM-DD"
        )


def __load(cur, lock: bool) -> list[StreamDates]:
    # the lock append_event takes, so that nothing is appended between planning and storing
    cur.execute(
        f"SELECT id, name FROM streams ORDER BY name, id{' FOR UPDATE' if lock else ''};"
    )
    streams = []
    for stream_id, name in cur.fetchall():
        # the same date as append_event compares, so both agree on what is out of order
        cur.execute(
            "SELECT version, occured_at::date FROM events WHERE stream_id = %s AND removed_at IS NULL ORDER BY version;",
            (stream_id,),
        )
        streams.append(
            StreamDates(
                str(stream_id),
                name,
                [DatedEvent(version, day) for version, day in cur.fetchall()],
            )
        )
    return streams


def __check_and_show(streams: list[StreamDates], corrections: list[Correction]) -> None:
    """Refuses all corrections when one cannot be made or leaves its stream out of order."""
    by_id = {stream.id: stream for stream in streams}
    __refuse_unknown_or_repeated(by_id, corrections)
    per_stream = __group_by_stream(corrections)
    refused = False
    for stream_id, stream_corrections in per_stream.items():
        stream = by_id[stream_id]
        days = {c.version: c.day for c in stream_corrections}
        events = [
            DatedEvent(e.version, days.get(e.version, e.day)) for e in stream.events
        ]
        if find_breaks(events):
            print(
                "\nRefused: the corrections leave a stream out of order. Nothing was changed."
            )
            __print_breaks([StreamDates(stream.id, stream.name, events)])
            refused = True
    if refused:
        sys.exit(1)

    print("\nCorrections:")
    for stream_id, stream_corrections in per_stream.items():
        stream = by_id[stream_id]
        print(f"{stream.name} ({stream.id})")
        for correction in sorted(stream_corrections, key=lambda c: c.version):
            old = next(e.day for e in stream.events if e.version == correction.version)
            print(
                f"  version {correction.version}: {old.isoformat()} -> {correction.day.isoformat()}"
            )


def __refuse_unknown_or_repeated(
    by_id: dict[str, StreamDates], corrections: list[Correction]
) -> None:
    refused = False
    seen = set()
    for correction in corrections:
        stream = by_id.get(correction.stream_id)
        if stream is None or correction.version not in {
            e.version for e in stream.events
        }:
            print(
                f"\nNo such event: version {correction.version} of stream {correction.stream_id}"
            )
            refused = True
        elif (correction.stream_id, correction.version) in seen:
            print(
                f"\nVersion {correction.version} of stream {correction.stream_id} is given more than once"
            )
            refused = True
        seen.add((correction.stream_id, correction.version))
    if refused:
        sys.exit(1)


def __group_by_stream(corrections: list[Correction]) -> dict[str, list[Correction]]:
    grouped: dict[str, list[Correction]] = {}
    for correction in corrections:
        grouped.setdefault(correction.stream_id, []).append(correction)
    return grouped


def __apply(cur, corrections: list[Correction]) -> None:
    """Only the date of an event changes: its version, time of day, type and data stay as they are."""
    for correction in corrections:
        cur.execute(
            "UPDATE events SET occured_at = %s::date + occured_at::time WHERE stream_id = %s AND version = %s AND removed_at IS NULL;",
            (correction.day, correction.stream_id, correction.version),
        )
        if cur.rowcount != 1:
            raise RuntimeError(
                f"Expected to correct one event (version {correction.version} of stream {correction.stream_id}), but {cur.rowcount} were found"
            )


def __print_breaks(streams: list[StreamDates]) -> None:
    reports = [(stream, find_breaks(stream.events)) for stream in streams]
    reports = [(stream, breaks) for stream, breaks in reports if breaks]
    if not reports:
        print("Nothing to fix.")
    for stream, breaks in reports:
        print(f"{stream.name} ({stream.id})")
        for found in breaks:
            print(
                f"  version {found.event.version} is dated {found.event.day.isoformat()}, "
                f"before version {found.after.version} dated {found.after.day.isoformat()}"
            )


if __name__ == "__main__":
    main()
