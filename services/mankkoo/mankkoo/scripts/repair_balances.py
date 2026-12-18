"""One-off script: repairs deposits and withdrawals stored without a balance.

Deposits and withdrawals added by hand on the Streams page used to be stored without a balance
and with the amount as text. Every figure reads the balance of an account's latest event, so
such an account dropped out of the totals. Like the correction of dates (docs/adr/0002), this
is a deliberate exception to leaving stored events unchanged.

Back up the database first (`task backup db=<name>`), then run from `services/mankkoo`
against the database in DB_HOST, DB_PORT, DB_NAME, DB_USERNAME and DB_PASSWORD:

    uv run python -m mankkoo.scripts.repair_balances             # lists what would change, changes nothing
    uv run python -m mankkoo.scripts.repair_balances --confirm   # repairs, then rebuilds the views

Run it again afterwards: it should report nothing.
"""

import argparse
from dataclasses import dataclass
from datetime import date
from typing import Sequence

from psycopg2.extras import Json

import mankkoo.database as db
import mankkoo.views as views
from mankkoo.account import operation
from mankkoo.account.operation import StoredEvent

STREAM_TYPES = ("account", "retirement")


@dataclass(frozen=True)
class StreamRepair:
    stream_id: str
    name: str
    repair: operation.Repair


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Repair deposits and withdrawals stored without a balance."
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="store the repairs; without it nothing is changed",
    )
    args = parser.parse_args(argv)

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            reports = __plan(cur)
            __print(reports)
            if args.confirm:
                __apply(cur, reports)
    if not any(report.repair.fixes for report in reports):
        return
    if not args.confirm:
        print(
            "\nNothing was changed. Back up the database, then run again with --confirm."
        )
    else:
        # updating an event does not notify the running app, so the views are rebuilt here, from all events
        views.update_views(date.min)
        print("\nRepaired. The views were rebuilt.")


def __plan(cur) -> list[StreamRepair]:
    # the lock append_event takes, so that nothing is appended between planning and storing
    cur.execute(
        "SELECT id, name FROM streams WHERE type = ANY(%s) ORDER BY name, id FOR UPDATE;",
        (list(STREAM_TYPES),),
    )
    reports = []
    for stream_id, name in cur.fetchall():
        cur.execute(
            "SELECT version, type, data FROM events WHERE stream_id = %s AND removed_at IS NULL ORDER BY version;",
            (stream_id,),
        )
        repair = operation.repair(
            StoredEvent(version, event_type, data)
            for version, event_type, data in cur.fetchall()
        )
        if repair.fixes or repair.mismatches or repair.unrepairable:
            reports.append(StreamRepair(str(stream_id), name, repair))
    return reports


def __apply(cur, reports: list[StreamRepair]) -> None:
    """Only the data of an event changes: its version, date and type stay as they are."""
    for report in reports:
        for fix in report.repair.fixes:
            cur.execute(
                "UPDATE events SET data = %s WHERE stream_id = %s AND version = %s AND removed_at IS NULL;",
                (Json(fix.data), report.stream_id, fix.version),
            )
            if cur.rowcount != 1:
                raise RuntimeError(
                    f"Expected to repair one event of {report.name} (version {fix.version}), but {cur.rowcount} were found"
                )


def __print(reports: list[StreamRepair]) -> None:
    if not reports:
        print("Nothing to repair.")
    for report in reports:
        print(f"{report.name} ({report.stream_id})")
        for fix in report.repair.fixes:
            print(f"  version {fix.version}: balance {fix.data['balance']:.2f}")
        for mismatch in report.repair.mismatches:
            print(
                f"  version {mismatch.version}: stored balance does not follow from the repaired one: "
                f"expected balance {mismatch.expected:.2f}, stored {mismatch.stored:.2f}. It is left as it is."
            )
        for event in report.repair.unrepairable:
            print(
                f"  version {event.version}: cannot be repaired, the events after it are left as they are. {event.reason}"
            )


if __name__ == "__main__":
    main()
