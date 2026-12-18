import os

import psycopg2

from mankkoo.base_logger import log

log.basicConfig(level=log.DEBUG)

account_columns = [
    "Account",
    "Date",
    "Title",
    "Details",
    "Category",
    "Comment",
    "Operation",
    "Currency",
    "Balance",
]
invest_columns = [
    "Active",
    "Category",
    "Bank",
    "Investment",
    "Start Date",
    "End Date",
    "Start Amount",
    "End amount",
    "Currency",
    "Details",
    "Comment",
]
stock_columns = [
    "Broker",
    "Date",
    "Title",
    "Operation",
    "Total Value",
    "Units",
    "Currency",
    "Details",
    "Url",
    "Comment",
]
total_columns = ["Date", "Total"]
total_monthly_columns = ["Date", "Income", "Spending", "Profit"]

# SQLSTATE raised by the append_event function for an event dated before the latest one
EVENT_DATED_BEFORE_LATEST = "MK001"


def init_db():
    log.info("Initializing database with tables and functions...")
    execute("""
        CREATE TABLE IF NOT EXISTS streams
        (
            id              UUID                      NOT NULL    PRIMARY KEY,
            type            TEXT                      NOT NULL,
            subtype         TEXT                      NOT NULL,
            bank            TEXT,
            name            TEXT                      NOT NULL,
            active          BOOLEAN                   NOT NULL    default true,
            version         BIGINT                    NOT NULL,
            metadata        JSONB,
            labels          JSONB
        );

        CREATE TABLE IF NOT EXISTS events
        (
            id              UUID                      NOT NULL    PRIMARY KEY,
            stream_id       UUID                      NOT NULL,
            type            TEXT                      NOT NULL,
            data            JSONB                     NOT NULL,
            version         BIGINT                    NOT NULL,
            occured_at      timestamp with time zone  NOT NULL,
            added_at        timestamp with time zone  NOT NULL    default (now()),
            removed_at      timestamp with time zone,

            FOREIGN KEY(stream_id) REFERENCES streams(id)
        );

        -- databases created before events could be removed get the same shape as new ones
        ALTER TABLE events ADD COLUMN IF NOT EXISTS removed_at timestamp with time zone;
        ALTER TABLE events DROP CONSTRAINT IF EXISTS events_stream_and_version;

        -- a removed event keeps its version, so only live events must have unique ones
        CREATE UNIQUE INDEX IF NOT EXISTS events_live_stream_and_version
            ON events (stream_id, version) WHERE removed_at IS NULL;

        CREATE TABLE IF NOT EXISTS views
        (
            name            TEXT                      NOT NULL    PRIMARY KEY,
            content         JSONB,
            updated_at      timestamp with time zone  NOT NULL    default (now())
        );

        CREATE OR REPLACE FUNCTION append_event
        (
            id uuid,
            data jsonb,
            type text,
            stream_id uuid,
            stream_type text,
            occured_at timestamp with time zone,
            expected_stream_version bigint default null
        ) RETURNS boolean
            LANGUAGE plpgsql
            AS $$
            DECLARE
                stream_version int;
                error_message text;
                latest_occured_at timestamp with time zone;
            BEGIN

                -- get stream version
                SELECT
                    version INTO stream_version
                FROM streams as s
                WHERE
                    s.id = stream_id FOR UPDATE;

                -- if stream doesn't exist - create new one with version 0
                IF stream_version IS NULL THEN
                    stream_version := 0;

                    INSERT INTO streams
                        (id, type, subtype, name, bank, version)
                    VALUES
                        (stream_id, stream_type, 'Default stream subtype', 'Default Stream Name', 'Default Bank', stream_version);
                END IF;

                -- increment event_version
                stream_version := stream_version + 1;

                -- check optimistic concurrency
                IF expected_stream_version IS NOT NULL AND stream_version != expected_stream_version THEN
                    RAISE EXCEPTION 'Expecting "%', stream_version || '" as next stream version but "' || expected_stream_version || '" was provided';
                END IF;

                -- dates never go backwards within a stream (docs/adr/0002); the same date is allowed
                SELECT e.occured_at INTO latest_occured_at
                FROM events AS e
                WHERE e.stream_id = append_event.stream_id AND e.removed_at IS NULL
                ORDER BY e.version DESC
                LIMIT 1;

                IF latest_occured_at IS NOT NULL AND occured_at::date < latest_occured_at::date THEN
                    RAISE EXCEPTION 'Event dated % is older than the latest event of the stream, dated %', occured_at::date, latest_occured_at::date
                        USING ERRCODE = 'MK001', DETAIL = latest_occured_at::date::text;
                END IF;

                -- append event
                INSERT INTO events
                    (id, data, stream_id, type, version, occured_at)
                VALUES
                    (id, data::jsonb, stream_id, type, stream_version, occured_at);


                -- update stream version
                UPDATE streams as s
                    SET version = stream_version
                WHERE
                    s.id = stream_id;

                RETURN TRUE;
            END;
            $$;

        CREATE OR REPLACE FUNCTION notification_trigger() RETURNS TRIGGER AS
            $$
            DECLARE
                oldest_occured_date text;
            BEGIN

                SELECT min(occured_at)::date::text
                INTO oldest_occured_date
                FROM events WHERE added_at >= NOW() - interval '20 days';

                PERFORM pg_notify('events_added', oldest_occured_date);
                RETURN NULL;
            END;
            $$ LANGUAGE plpgsql;

        CREATE OR REPLACE TRIGGER capture_event_added_trigger AFTER INSERT ON events
        FOR EACH STATEMENT EXECUTE FUNCTION notification_trigger();
        """)

    log.info("Database initialized")


def execute(sql: str, params=None):
    with get_connection() as conn:
        with conn.cursor() as cur:
            if params is None:
                cur.execute(sql)
            else:
                cur.execute(sql, params)
            conn.commit()


def get_connection():
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "5432")
    database = os.getenv("DB_NAME", "postgres")
    username = os.getenv("DB_USERNAME", "postgres")
    password = os.getenv("DB_PASSWORD", "postgres")
    log.info(
        f"Getting connection to db: postgresql://{host}:{port}/{database}?user={username}..."
    )

    conn = psycopg2.connect(
        host=host, port=port, database=database, user=username, password=password
    )
    return conn
