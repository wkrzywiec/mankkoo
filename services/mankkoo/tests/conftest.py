import os
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import psycopg2
import pytest
from testcontainers.postgres import PostgresContainer

import mankkoo.app as mankkoo_app
import mankkoo.database as db
import mankkoo.event_store as es
from mankkoo.config import TestConfig

initPostgresContainer = True


@pytest.fixture(scope="session", autouse=True)
def setup(request):
    os.environ["FLASK_ENV"] = "test"

    if initPostgresContainer:
        print("Starting PostgreSQL testcontainer...")
        # created here, so that tests replacing this fixture run without Docker
        postgres = PostgresContainer("postgres:16-alpine")
        postgres.start()

        def remove_container():
            postgres.stop()

        request.addfinalizer(remove_container)
        os.environ["DB_CONN"] = postgres.get_connection_url()
        os.environ["DB_HOST"] = postgres.get_container_host_ip()
        os.environ["DB_PORT"] = str(postgres.get_exposed_port(5432))
        os.environ["DB_USERNAME"] = postgres.username
        os.environ["DB_PASSWORD"] = postgres.password
        os.environ["DB_NAME"] = postgres.dbname

        print(f"Testcontainers postgres connection: {postgres.get_connection_url()}")
    else:
        print("Using local PostgreSQL instance for tests...")
        os.environ["DB_NAME"] = "test"
    db.init_db()


@pytest.fixture(scope="function", autouse=True)
def setup_data():
    max_retries = 3
    for attempt in range(max_retries):
        try:
            print("Cleaning database...")
            db.execute("TRUNCATE events, streams, views;")
            break
        except psycopg2.errors.DeadlockDetected:
            if attempt < max_retries - 1:
                print(
                    f"Deadlock detected. Retrying in 5 seconds... (Attempt {attempt + 1}/{max_retries})"
                )
                time.sleep(5)
            else:
                raise


LISTENERS = "FROM pg_stat_activity WHERE query = 'LISTEN events_added;'"


@pytest.fixture(autouse=True)
def view_listeners(monkeypatch):
    """A listener started by a test lives only for that test.

    Listeners never stop on their own: they would pile up and write views into later tests.
    """
    threads = []
    start_listener_thread = mankkoo_app.start_listener_thread

    def start_and_wait_until_listening():
        listening = __count_listeners()
        before = set(threading.enumerate())
        start_listener_thread()
        threads.extend(set(threading.enumerate()) - before)

        deadline = time.time() + 10
        while __count_listeners() == listening:
            assert time.time() < deadline, "The listener did not start"
            time.sleep(0.05)

    monkeypatch.setattr(
        mankkoo_app, "start_listener_thread", start_and_wait_until_listening
    )
    yield

    if threads:
        # losing its connection is what ends a listener
        db.execute(f"SELECT pg_terminate_backend(pid) {LISTENERS};")
        for thread in threads:
            thread.join(timeout=10)


def __count_listeners() -> int:
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(f"SELECT count(*) {LISTENERS};")
            return cur.fetchone()[0]


@pytest.fixture
def test_client(app):
    return app.test_client()


@pytest.fixture(scope="session")
def app():
    # tests that need views updated in the background start a listener themselves
    with patch.object(mankkoo_app, "start_listener_thread"):
        return mankkoo_app.create_app(TestConfig)


@pytest.fixture
def account_with_two_operations():

    stream_type = "account"
    stream_id = uuid.uuid4()
    occured_at = datetime.now(timezone.utc) - timedelta(days=10)

    accountOpenedData = {
        "balance": 0.00,
        "number": "PL1234567890",
        "isActive": True,
        "openedAt": "2017-08-15 21:05:15.723336-07",
    }

    moneyDepositedData = {"amount": 100.00, "balance": 100.00}

    moneyWithdrawnData = {"amount": 50.50, "balance": 49.50}

    initEvent = es.Event(
        stream_type, stream_id, "AccountOpened", accountOpenedData, occured_at
    )

    return [
        initEvent,
        es.Event(
            stream_type,
            stream_id,
            "MoneyDeposited",
            moneyDepositedData,
            occured_at + timedelta(days=1),
            2,
        ),
        es.Event(
            stream_type,
            stream_id,
            "MoneyWithdrawn",
            moneyWithdrawnData,
            occured_at + timedelta(days=2),
            3,
        ),
    ]
