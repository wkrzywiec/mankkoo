"""The one-off script that lists events dated before a lower version of their stream and corrects them.

The data is made up: no dates or names of a real stream are kept here. Events are inserted with plain SQL,
because the append_event function refuses what the script exists to find.
"""

import uuid
from datetime import date, datetime, timezone

from psycopg2.extras import Json

import mankkoo.database as db
import mankkoo.event_store as es
import mankkoo.views as views
from mankkoo.scripts import fix_event_dates


def test_it_lists_events_dated_before_a_lower_version_across_all_stream_types(capsys):
    account = __a_stream("Hand-kept account", "account")
    bonds = __a_stream("Bonds", "investment")
    shares = __a_stream("Shares", "stocks")
    __insert(account, 1, "2026-03-10")
    __insert(account, 2, "2026-03-05")
    __insert(bonds, 1, "2026-04-20")
    __insert(bonds, 2, "2026-04-25")
    __insert(bonds, 3, "2026-04-02")
    __insert(shares, 1, "2026-05-01")
    __insert(shares, 2, "2026-05-02")

    fix_event_dates.main([])

    output = capsys.readouterr().out
    assert "Hand-kept account" in output and str(account.id) in output
    assert "version 2 is dated 2026-03-05, before version 1 dated 2026-03-10" in output
    assert "Bonds" in output and str(bonds.id) in output
    assert "version 3 is dated 2026-04-02, before version 2 dated 2026-04-25" in output
    assert "Shares" not in output


def test_it_reports_nothing_when_dates_never_go_backwards_and_the_same_date_is_fine(
    capsys,
):
    account = __a_stream("Hand-kept account", "account")
    __insert(account, 1, "2026-03-10")
    __insert(account, 2, "2026-03-10")
    __insert(account, 3, "2026-03-11")

    fix_event_dates.main([])

    assert capsys.readouterr().out.strip() == "Nothing to fix."


def test_removed_events_are_ignored(capsys):
    account = __a_stream("Hand-kept account", "account")
    __insert(account, 1, "2026-03-10")
    __insert(account, 2, "2026-03-01", removed=True)
    __insert(account, 2, "2026-03-12")

    fix_event_dates.main([])

    assert capsys.readouterr().out.strip() == "Nothing to fix."


def test_without_confirmation_a_correction_is_shown_and_nothing_is_changed(capsys):
    account = __a_stream("Hand-kept account", "account")
    __insert(account, 1, "2026-03-10")
    __insert(account, 2, "2026-03-05")
    before = __dates(account)

    fix_event_dates.main(["--date", f"{account.id}:2=2026-03-11"])

    output = capsys.readouterr().out
    assert "version 2: 2026-03-05 -> 2026-03-11" in output
    assert "--confirm" in output
    assert __dates(account) == before


def test_with_confirmation_it_corrects_dates_without_renumbering_and_then_reports_nothing(
    capsys,
):
    account = __a_stream("Hand-kept account", "account")
    pension = __a_stream("Pension", "retirement")
    __insert(account, 1, "2026-03-10")
    __insert(account, 2, "2026-03-05")
    __insert(account, 3, "2026-03-12")
    __insert(pension, 1, "2026-04-20")
    __insert(pension, 2, "2026-04-02")
    __insert(pension, 3, "2026-04-03")

    fix_event_dates.main(
        [
            "--date",
            f"{account.id}:2=2026-03-11",
            "--date",
            f"{pension.id}:2=2026-04-21",
            "--date",
            f"{pension.id}:3=2026-04-22",
            "--confirm",
        ]
    )

    assert __dates(account) == [
        (1, "2026-03-10"),
        (2, "2026-03-11"),
        (3, "2026-03-12"),
    ]
    assert __dates(pension) == [(1, "2026-04-20"), (2, "2026-04-21"), (3, "2026-04-22")]
    capsys.readouterr()

    fix_event_dates.main([])

    assert capsys.readouterr().out.strip() == "Nothing to fix."


def test_a_corrected_date_keeps_the_time_of_day_and_the_data_of_the_event():
    account = __a_stream("Hand-kept account", "account")
    __insert(account, 1, "2026-03-10")
    __insert(account, 2, "2026-03-05", data={"amount": 5.0})
    db.execute(
        "UPDATE events SET occured_at = occured_at + interval '7 hours' WHERE stream_id = %s AND version = 2;",
        (str(account.id),),
    )

    fix_event_dates.main(["--date", f"{account.id}:2=2026-03-11", "--confirm"])

    event = es.load(account.id)[1]
    assert event.version == 2 and event.event_type == "MoneyDeposited"
    assert event.data == {"amount": 5.0}
    assert event.occured_at.astimezone(timezone.utc) == datetime(
        2026, 3, 11, 7, tzinfo=timezone.utc
    )


def test_a_correction_that_leaves_a_stream_out_of_order_changes_nothing(capsys):
    account = __a_stream("Hand-kept account", "account")
    bonds = __a_stream("Bonds", "investment")
    __insert(account, 1, "2026-03-10")
    __insert(account, 2, "2026-03-05")
    __insert(bonds, 1, "2026-04-20")
    __insert(bonds, 2, "2026-04-02")
    __insert(bonds, 3, "2026-04-03")
    account_before, bonds_before = __dates(account), __dates(bonds)

    code = __exit_code(
        [
            "--date",
            f"{account.id}:2=2026-03-11",
            "--date",
            f"{bonds.id}:2=2026-04-21",
            "--confirm",
        ]
    )

    output = capsys.readouterr().out
    assert code == 1
    assert "Bonds" in output and "version 3 is dated 2026-04-03" in output
    assert __dates(account) == account_before
    assert __dates(bonds) == bonds_before


def test_a_correction_for_an_event_that_does_not_exist_is_refused():
    account = __a_stream("Hand-kept account", "account")
    __insert(account, 1, "2026-03-10")
    __insert(account, 2, "2026-03-05")

    assert __exit_code(["--date", f"{account.id}:9=2026-03-11", "--confirm"]) == 1
    assert __exit_code(["--date", f"{uuid.uuid4()}:1=2026-03-11", "--confirm"]) == 1
    assert __dates(account) == [(1, "2026-03-10"), (2, "2026-03-05")]


def test_a_malformed_correction_is_refused():
    for argument in (
        "nonsense",
        f"{uuid.uuid4()}:2=11.03.2026",
        f"{uuid.uuid4()}:x=2026-03-11",
    ):
        assert __exit_code(["--date", argument]) == 2, argument


def test_views_are_rebuilt_after_the_correction_and_left_alone_without_confirmation():
    account = __a_stream("Hand-kept account", "account")
    __insert(account, 1, "2026-03-10", data={"amount": 100.0, "balance": 100.0})
    __insert(account, 2, "2026-03-05", data={"amount": 50.0, "balance": 150.0})
    views.update_views(date(2026, 3, 1))
    before = views.load_view(views.total_history_per_day_key)

    fix_event_dates.main(["--date", f"{account.id}:2=2026-03-11"])

    assert views.load_view(views.total_history_per_day_key) == before

    fix_event_dates.main(["--date", f"{account.id}:2=2026-03-11", "--confirm"])

    assert views.load_view(views.total_history_per_day_key) != before


def __exit_code(argv: list[str]) -> int | None:
    try:
        fix_event_dates.main(argv)
    except SystemExit as exit:
        return exit.code
    return None


def __a_stream(name: str, stream_type: str) -> es.Stream:
    stream = es.Stream(
        uuid.uuid4(),
        stream_type,
        "checking",
        name,
        "Bank A",
        True,
        0,
        {"accountNumber": f"iban-{name}"},
    )
    es.create([stream])
    return stream


def __insert(
    stream: es.Stream,
    version: int,
    day: str,
    removed: bool = False,
    data: dict | None = None,
):
    occured_at = datetime.combine(
        date.fromisoformat(day), datetime.min.time(), timezone.utc
    )
    db.execute(
        """
        INSERT INTO events (id, data, stream_id, type, version, occured_at, removed_at)
        VALUES (%s, %s, %s, 'MoneyDeposited', %s, %s, CASE WHEN %s THEN now() END);
        """,
        (
            str(uuid.uuid4()),
            Json(data or {}),
            str(stream.id),
            version,
            occured_at,
            removed,
        ),
    )


def __dates(stream: es.Stream) -> list[tuple[int, str]]:
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT version, occured_at::date::text FROM events WHERE stream_id = %s AND removed_at IS NULL ORDER BY version;",
                (str(stream.id),),
            )
            return cur.fetchall()
