import json
import uuid
from datetime import date, datetime
from uuid import UUID

import psycopg2

import mankkoo.database as db
from mankkoo.base_logger import log

log.basicConfig(level=log.DEBUG)


class EventDatedBeforeLatest(Exception):
    """An event is dated before the latest event of its stream (docs/adr/0002)."""

    def __init__(self, latest_date: date):
        self.latest_date = latest_date
        super().__init__(
            f"The latest event of this stream is dated {latest_date.isoformat()}. "
            "An event cannot be dated before it."
        )


class Stream:
    def __init__(
        self,
        id: UUID,
        type: str,
        subtype: str,
        name: str,
        bank: str,
        active: bool,
        version: int,
        metadata: dict,
        labels: dict = {},
    ):
        self.id = id
        self.type = type
        self.subtype = subtype
        self.name = name
        self.bank = bank
        self.active = active
        self.version = version
        self.metadata = metadata
        self.labels = labels

    def __str__(self):
        return f"Stream(id={self.id}, type={self.type}, subtype={self.subtype}, name={self.name}, bank={self.bank}, active={self.active} version={self.version}, metadata={self.metadata}, labels={self.labels})"

    def __eq__(self, other):
        if not isinstance(other, Stream):
            return NotImplemented

        return (
            self.id == other.id
            and self.type == other.type
            and self.subtype == other.subtype
            and self.name == other.name
            and self.bank == other.bank
            and self.active == other.active
            and self.version == other.version
            and self.metadata == other.metadata
            and self.labels == other.labels
        )

    def __hash__(self):
        return hash(
            self.id,
            self.type,
            self.subtype,
            self.name,
            self.bank,
            self.active,
            self.version,
            self.metadata,
        )


class Event:
    def __init__(
        self,
        stream_type: str,
        stream_id: UUID,
        event_type: str,
        data: dict,
        occured_at: datetime,
        version=1,
        event_id: UUID | None = None,
    ):
        if event_id is None:
            event_id = uuid.uuid4()
        self.id = event_id
        self.stream_type = stream_type
        self.stream_id = stream_id
        self.event_type = event_type
        self.version = version
        self.data = data
        self.occured_at = occured_at

    def __str__(self):
        return f"""
        Event(id={self.id}, stream_type={self.stream_type}, stream_id={self.stream_id},
        event_type={self.event_type}, data={self.data}, occured_at={self.occured_at}, version={self.version})
        """

    def __eq__(self, other):
        if not isinstance(other, Event):
            return NotImplemented

        return (
            self.id == other.id
            and self.stream_type == other.stream_type
            and self.stream_id == other.stream_id
            and self.event_type == other.event_type
            and self.version == other.version
            and self.occured_at == other.occured_at
            and self.data == other.data
        )

    def __hash__(self):
        return hash(
            self.id,
            self.stream_type,
            self.stream_id,
            self.event_type,
            self.version,
            self.occured_at,
            self.data,
        )


def create(streams: list[Stream]):
    log.info("Storing {len(streams)} stream(s)...")
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            for stream in streams:
                log.info(f"Inserting stream: {stream}...")
                cur.execute(
                    "INSERT INTO streams (id, type, subtype, name, bank, active, version, metadata, labels) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        str(stream.id),
                        stream.type,
                        stream.subtype,
                        stream.name,
                        stream.bank,
                        stream.active,
                        stream.version,
                        json.dumps(stream.metadata),
                        json.dumps(stream.labels),
                    ),
                )
            conn.commit()


def store(events: list[Event]):
    log.info(f"Storing {len(events)} event(s)...")
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            for event in events:
                log.info(f"Storing {event}...")
                try:
                    cur.execute(
                        "SELECT append_event(%s::uuid, %s::jsonb, %s::text, %s::uuid, %s::text, %s, %s::bigint);",
                        (
                            str(event.id),
                            json.dumps(event.data),
                            event.event_type,
                            str(event.stream_id),
                            event.stream_type,
                            event.occured_at,
                            event.version,
                        ),
                    )
                except psycopg2.Error as error:
                    if error.pgcode == db.EVENT_DATED_BEFORE_LATEST:
                        raise EventDatedBeforeLatest(
                            date.fromisoformat(str(error.diag.message_detail))
                        ) from error
                    raise
            conn.commit()
    log.info("All events have been stored")


def remove_events_from(stream_id: UUID, version: int) -> int:
    """Soft-deletes the event of the given version and every later one, returns how many were removed.

    The stream goes back to the version before the removed one, so the next event reuses it.
    Versions start at 1: there is no event to remove below it, and 0 must not take the whole stream along.
    """
    if version < 1:
        return 0

    log.info(f"Removing events from version {version} of the stream {stream_id}...")
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM streams WHERE id = %s::uuid FOR UPDATE;",
                (str(stream_id),),
            )
            cur.execute(
                """
                WITH removed AS (
                    UPDATE events SET removed_at = now()
                    WHERE stream_id = %s::uuid AND version >= %s AND removed_at IS NULL
                    RETURNING occured_at
                )
                SELECT count(*), min(occured_at)::date::text FROM removed;
                """,
                (str(stream_id), version),
            )
            removed, oldest_occured_date = cur.fetchone()
            if removed:
                cur.execute(
                    "UPDATE streams SET version = %s WHERE id = %s::uuid;",
                    (version - 1, str(stream_id)),
                )
                # the listener recomputes the views from this date, as it does after an insert
                cur.execute(
                    "SELECT pg_notify('events_added', %s);", (oldest_occured_date,)
                )
            conn.commit()
    return removed


def load(stream_id: UUID) -> list[Event]:
    log.info(f"Loading events for a stream {stream_id}...")
    result = []

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT id, stream_id, type, data, version, occured_at FROM events WHERE stream_id = '{str(stream_id)}' AND removed_at IS NULL ORDER BY version"
            )
            rows = cur.fetchall()

            for row in rows:
                result.append(
                    Event(
                        event_id=uuid.UUID(row[0]),
                        stream_id=uuid.UUID(row[1]),
                        event_type=row[2],
                        data=row[3],
                        version=row[4],
                        occured_at=row[5],
                        stream_type="account",
                    )
                )

    return result


def load_latest_event_id(stream_id: str) -> Event | None:
    log.info(f"Loading latest event from a stream {stream_id}...")
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT e.id, e.stream_id, e.type AS event_type, e.data, e.version, e.occured_at, s.type AS stream_type FROM events e JOIN streams s ON e.stream_id=s.id WHERE e.stream_id = '{str(stream_id)}' AND e.removed_at IS NULL ORDER BY version DESC LIMIT 1"
            )
            row = cur.fetchone()

    if row is None:
        return None

    return Event(
        event_id=uuid.UUID(row[0]),
        stream_id=uuid.UUID(row[1]),
        event_type=row[2],
        data=row[3],
        version=row[4],
        occured_at=row[5],
        stream_type=row[6],
    )


def get_stream_by_id(stream_id: str) -> Stream | None:
    log.info(f'Loading stream by id "{stream_id}"...')
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT id, type, subtype, name, bank, active, version, metadata, labels from streams WHERE id = '{stream_id}'"
            )
            result = cur.fetchone()
            if result is None:
                return None
            else:
                (
                    id,
                    type,
                    subtype,
                    name,
                    bank,
                    active,
                    version,
                    metadata,
                    labels,
                ) = result
    return Stream(
        uuid.UUID(id),
        type,
        subtype,
        name,
        bank,
        active,
        version,
        metadata or {},
        labels or {},
    )


def get_stream_by_metadata(key: str, value) -> Stream | None:
    log.info(
        f"Loading stream by its matadata property key '{key}' and value '{value}'..."
    )
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT id, type, subtype, name, bank, active, version, metadata, labels FROM streams WHERE metadata ->> '{key}' = '{value}'"
            )
            result = cur.fetchone()
            if result is None:
                return None
            else:
                (
                    id,
                    type,
                    subtype,
                    name,
                    bank,
                    active,
                    version,
                    metadata,
                    labels,
                ) = result
    return Stream(
        uuid.UUID(id),
        type,
        subtype,
        name,
        bank,
        active,
        version,
        metadata or {},
        labels or {},
    )


def get_stream_metadata(stream_id: UUID) -> dict:
    log.info("Loading stream's '{stream_id}' metadata...")
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(f"SELECT metadata from streams WHERE id = '{str(stream_id)}'")
            (metadata,) = cur.fetchone()
    return metadata


def update_stream_metadata(stream_id: UUID, metadata: dict):
    log.info(f"Updating stream '{stream_id}' with metdata '{metadata}'...")
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE streams SET metadata = %s::jsonb WHERE id = %s::uuid;",
                (json.dumps(metadata), str(stream_id)),
            )
            conn.commit()


def update_stream_labels(stream_id: UUID, labels: dict):
    log.info(f"Updating stream '{stream_id}' with labels '{labels}'...")
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE streams SET labels = %s::jsonb WHERE id = %s::uuid;",
                (json.dumps(labels), str(stream_id)),
            )
            conn.commit()


def get_all_streams() -> dict:
    # get map of accountNumber: stream_id (uuid)
    result = {}

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT metadata-> 'accountNumber' AS account_number, id FROM streams;"
            )
            rows = cur.fetchall()

            for row in rows:
                result[row[0]] = uuid.UUID(row[1])

    return result
