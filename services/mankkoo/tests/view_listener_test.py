import threading
import time

import psycopg2
import pytest

import mankkoo.app as app
import mankkoo.data_for_test as dt
import mankkoo.database as db
import mankkoo.event_store as es
import mankkoo.views as views


@pytest.fixture(autouse=True)
def quick_reconnect(monkeypatch):
    monkeypatch.setattr(app, "RECONNECT_DELAY_SECONDS", 0.1)


def test_views_are_updated_after_the_listener_connection_is_terminated():
    app.start_listener_thread()
    lost_connection = _listener_connections()

    _terminate(lost_connection)
    _wait_for(lambda: _listener_connections() - lost_connection)
    _store_an_account_with(1000)

    _wait_for(lambda: _savings() == 1000)


def test_events_stored_while_disconnected_are_shown_after_reconnecting(outage):
    app.start_listener_thread()
    outage.begin()
    _store_an_account_with(1000)
    assert _savings() is None

    outage.end()

    _wait_for(lambda: _savings() == 1000)


def test_the_listener_retries_with_a_pause_and_logs_why(outage, monkeypatch, caplog):
    monkeypatch.setattr(app, "RECONNECT_DELAY_SECONDS", 0.2)
    listener = app.start_listener_thread()

    outage.begin()
    _wait_for(lambda: len(outage.attempts) >= 4)

    first, fourth = outage.attempts[0], outage.attempts[3]
    assert fourth - first >= 0.5  # three pauses, with a margin for the clock
    assert listener.is_alive()
    assert "retrying in 0.2s: the database system is starting up" in caplog.text


def test_a_listener_stopped_while_disconnected_does_not_reconnect(
    outage, monkeypatch, caplog
):
    monkeypatch.setattr(app, "RECONNECT_DELAY_SECONDS", 60)
    listener = app.start_listener_thread()
    outage.begin()
    _wait_for(lambda: "retrying in 60s" in caplog.text)

    outage.end()
    listener.stop()

    assert not listener.is_alive()
    assert not _listener_connections()


def test_a_stopped_listener_ends_and_gives_up_its_connection():
    listener = app.start_listener_thread()

    listener.stop()

    assert not listener.is_alive()
    _wait_for(lambda: not _listener_connections())


class Outage:
    """The database is unavailable to the listener only, so a test can still store events."""

    def __init__(self, monkeypatch):
        self.ongoing = False
        self.attempts: list[float] = []  # when the listener tried to connect
        self._connect = db.get_connection
        monkeypatch.setattr(db, "get_connection", self._get_connection)

    def begin(self):
        self.ongoing = True
        _terminate(_listener_connections())
        _wait_for(lambda: not _listener_connections())

    def end(self):
        self.ongoing = False

    def _get_connection(self):
        if self.ongoing and isinstance(threading.current_thread(), app.ViewsListener):
            self.attempts.append(time.monotonic())
            raise psycopg2.OperationalError("the database system is starting up")
        return self._connect()


@pytest.fixture
def outage(monkeypatch):
    return Outage(monkeypatch)


def _store_an_account_with(amount: float):
    account = dt.an_account_with_operations(
        [{"date": "02-01-2021", "operation": amount}]
    )
    es.create([account["stream"]])
    es.store(account["events"])


def _savings():
    view = views.load_view(views.main_indicators_key)
    return None if view is None else view["savings"]


def _listener_connections() -> set[int]:
    """Process ids of the database connections that listen for new events."""
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT pid FROM pg_stat_activity WHERE query = 'LISTEN events_added;'"
            )
            return {pid for (pid,) in cur.fetchall()}


def _terminate(pids: set[int]):
    for pid in pids:
        db.execute("SELECT pg_terminate_backend(%s);", (pid,))


def _wait_for(condition, timeout=10):
    deadline = time.time() + timeout
    while not condition():
        assert time.time() < deadline, "Condition not met"
        time.sleep(0.05)
