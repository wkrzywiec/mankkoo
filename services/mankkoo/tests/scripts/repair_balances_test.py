"""The one-off script that repairs deposits and withdrawals stored without a balance.

The data is made up: no amounts or balances of a real account are kept here.
"""

import io
import uuid
from datetime import date, datetime, timezone

import mankkoo.event_store as es
import mankkoo.views as views
from mankkoo.scripts import repair_balances


def test_without_confirmation_it_lists_the_events_and_changes_nothing(capsys):
    account = __an_account("Hand-kept account")
    __store(
        account,
        1,
        "MoneyDeposited",
        {"amount": 1000.0, "balance": 1000.0, "currency": "PLN"},
    )
    __store(
        account,
        2,
        "MoneyDeposited",
        {"title": "Old", "amount": "300", "currency": "PLN"},
    )
    __store(
        account,
        3,
        "MoneyWithdrawn",
        {"title": "Old", "amount": "50", "currency": "PLN"},
    )
    before = __stored(account)

    repair_balances.main([])

    output = capsys.readouterr().out
    assert "Hand-kept account" in output
    assert "version 2" in output and "balance 1300.00" in output
    assert "version 3" in output and "balance 1250.00" in output
    assert "version 1" not in output
    assert "--confirm" in output
    assert __stored(account) == before


def test_with_confirmation_it_fills_balances_and_makes_amounts_numeric_without_renumbering(
    capsys,
):
    account = __an_account("Hand-kept account")
    __store(
        account,
        1,
        "MoneyDeposited",
        {"title": "Imported", "amount": 1000.0, "balance": 1000.0, "currency": "PLN"},
    )
    __store(
        account,
        2,
        "MoneyDeposited",
        {"title": "Old", "amount": "300", "currency": "PLN"},
    )
    __store(
        account,
        3,
        "MoneyWithdrawn",
        {"title": "Old", "amount": "50", "currency": "PLN"},
    )
    __store(
        account,
        4,
        "MoneyDeposited",
        {"title": "Imported", "amount": 10.0, "balance": 1260.0, "currency": "PLN"},
    )
    imported = __stored(account)[0], __stored(account)[3]

    repair_balances.main(["--confirm"])

    assert __stored(account) == [
        imported[0],
        (2, {"title": "Old", "amount": 300.0, "currency": "PLN", "balance": 1300.0}),
        (3, {"title": "Old", "amount": -50.0, "currency": "PLN", "balance": 1250.0}),
        imported[1],
    ]
    capsys.readouterr()

    repair_balances.main(["--confirm"])

    assert capsys.readouterr().out.strip() == "Nothing to repair."


def test_views_are_rebuilt_after_the_repair():
    account = __an_account("Hand-kept account")
    __store(
        account,
        1,
        "MoneyDeposited",
        {"amount": 1000.0, "balance": 1000.0, "currency": "PLN"},
    )
    __store(
        account,
        2,
        "MoneyDeposited",
        {"title": "Old", "amount": "300", "currency": "PLN"},
    )
    views.update_views(date(2026, 3, 1))
    assert views.load_view(views.main_indicators_key)["savings"] != 1300

    repair_balances.main(["--confirm"])

    assert views.load_view(views.main_indicators_key)["savings"] == 1300


def test_views_are_left_alone_without_confirmation():
    account = __an_account("Hand-kept account")
    __store(
        account,
        1,
        "MoneyDeposited",
        {"amount": 1000.0, "balance": 1000.0, "currency": "PLN"},
    )
    __store(
        account,
        2,
        "MoneyDeposited",
        {"title": "Old", "amount": "300", "currency": "PLN"},
    )
    views.update_views(date(2026, 3, 1))
    before = views.load_view(views.main_indicators_key)

    repair_balances.main([])

    assert views.load_view(views.main_indicators_key) == before


def test_csv_import_into_the_repaired_account_continues_from_the_repaired_balance(
    test_client,
):
    account = __an_account("Hand-kept account")
    __store(
        account,
        1,
        "MoneyDeposited",
        {"amount": 1000.0, "balance": 1000.0, "currency": "PLN"},
    )
    __store(
        account,
        2,
        "MoneyDeposited",
        {"title": "Old", "amount": "300", "currency": "PLN"},
    )
    repair_balances.main(["--confirm"])

    response = __import_ing_file(test_client, account, "2026-03-20", "10,00")

    assert response.status_code == 200
    assert __stored(account)[-1][1]["balance"] == 1310.0


def test_stored_balance_that_does_not_follow_is_reported_and_left_as_it_is(capsys):
    account = __an_account("Hand-kept account")
    __store(
        account,
        1,
        "MoneyDeposited",
        {"amount": 1000.0, "balance": 1000.0, "currency": "PLN"},
    )
    __store(
        account,
        2,
        "MoneyDeposited",
        {"title": "Old", "amount": "300", "currency": "PLN"},
    )
    __store(
        account,
        3,
        "MoneyDeposited",
        {"amount": 10.0, "balance": 1500.0, "currency": "PLN"},
    )

    repair_balances.main(["--confirm"])

    output = capsys.readouterr().out
    assert (
        "version 3" in output
        and "expected balance 1310.00" in output
        and "stored 1500.00" in output
    )
    assert __stored(account)[2][1]["balance"] == 1500.0
    assert __stored(account)[1][1]["balance"] == 1300.0


def test_amount_that_cannot_be_read_is_reported_and_left_as_it_is(capsys):
    account = __an_account("Hand-kept account")
    __store(
        account,
        1,
        "MoneyDeposited",
        {"amount": 1000.0, "balance": 1000.0, "currency": "PLN"},
    )
    __store(
        account,
        2,
        "MoneyDeposited",
        {"title": "Old", "amount": "abc", "currency": "PLN"},
    )
    before = __stored(account)

    repair_balances.main(["--confirm"])

    output = capsys.readouterr().out
    assert (
        "version 2" in output
        and "Amount must be a number, but 'abc' was provided" in output
    )
    assert __stored(account) == before


def test_retirement_streams_are_repaired_too():
    retirement = __an_account("Retirement", "retirement")
    __store(
        retirement,
        1,
        "MoneyDeposited",
        {"title": "Old", "amount": "2000", "currency": "PLN"},
    )

    repair_balances.main(["--confirm"])

    assert __stored(retirement)[0][1]["balance"] == 2000.0


def test_streams_that_are_not_accounts_are_not_listed(capsys):
    investment = __an_account("Bonds", "investment")
    __store(
        investment,
        1,
        "MoneyDeposited",
        {"title": "Not an account", "amount": "5", "currency": "PLN"},
    )

    repair_balances.main([])

    assert capsys.readouterr().out.strip() == "Nothing to repair."


def __an_account(name: str, stream_type: str = "account") -> es.Stream:
    stream = es.Stream(
        uuid.uuid4(),
        stream_type,
        "checking",
        name,
        "Bank A",
        True,
        0,
        {"accountNumber": f"iban-{name}", "importer": "PL_ING"},
    )
    es.create([stream])
    return stream


def __store(stream: es.Stream, version: int, event_type: str, data: dict):
    occured_at = datetime(2026, 3, version, tzinfo=timezone.utc)
    es.store([es.Event(stream.type, stream.id, event_type, data, occured_at, version)])


def __stored(stream: es.Stream) -> list[tuple[int, dict]]:
    return [(event.version, event.data) for event in es.load(stream.id)]


def __import_ing_file(test_client, stream: es.Stream, day: str, amount: str):
    lines = [
        "Lista transakcji;;;;;",
        "Data transakcji;Dane kontrahenta;Tytuł;Kwota transakcji (waluta rachunku);Waluta;Kwota blokady/zwolnienie blokady",
        f"{day};Shop;Imported;{amount};PLN;",
        "Footer;;;;;",
    ]
    content = "\r\n".join(lines).encode("windows-1250")
    return test_client.post(
        f"/api/accounts/{stream.id}/operations/import",
        data={"operations": (io.BytesIO(content), "import.csv")},
    )
