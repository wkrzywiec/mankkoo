import logging
from datetime import datetime, timezone

import mankkoo.data_for_test as dt
import mankkoo.database as db
import mankkoo.event_store as es


def test_database_password_is_not_logged_when_a_connection_is_opened(
    monkeypatch, mocker, caplog
):
    # a value that cannot show up in a log by chance, unlike the testcontainer's "test"
    monkeypatch.setenv("DB_PASSWORD", "a-password-that-must-stay-secret")
    mocker.patch("psycopg2.connect")
    caplog.set_level(logging.DEBUG)

    db.get_connection()

    assert "a-password-that-must-stay-secret" not in caplog.text


def test_a_database_created_before_events_could_be_removed_is_migrated_and_keeps_its_events():
    # GIVEN a database with the old shape: no removed_at and a plain unique version
    # (the events are stored first, because append_event reads removed_at until init_db replaces it)
    account = dt.an_account_with_operations([{"date": "02-01-2021", "operation": 100}])
    es.create([account["stream"]])
    es.store(account["events"])
    db.execute("""
        DROP INDEX IF EXISTS events_live_stream_and_version;
        ALTER TABLE events DROP COLUMN IF EXISTS removed_at;
        ALTER TABLE events ADD CONSTRAINT events_stream_and_version UNIQUE (stream_id, version);
    """)

    # WHEN it is initialised again, which also happens on every restart
    db.init_db()
    db.init_db()

    # THEN the events are still there, and one can be removed and its version reused
    stream_id = account["stream"].id
    assert [event.version for event in es.load(stream_id)] == [1, 2]
    assert es.remove_events_from(stream_id, 2) == 1
    es.store(
        [
            dt.account_operation_event(
                stream_id, 5.0, 0.0, 2, datetime(2021, 2, 1, tzinfo=timezone.utc)
            )
        ]
    )
    assert [
        (event.version, event.data.get("amount")) for event in es.load(stream_id)
    ] == [
        (1, None),
        (2, 5.0),
    ]
