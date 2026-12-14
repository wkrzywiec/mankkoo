"""Deposits and withdrawals added by hand, as the Streams page sends them: text values and no balance."""

import io
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

import mankkoo.event_store as es
import mankkoo.views as views


def test_deposit_is_stored_with_a_numeric_amount_and_the_new_balance(test_client):
    account = __an_account()
    __add_operation(test_client, account, "MoneyDeposited", "1000")

    response = __add_operation(test_client, account, "MoneyDeposited", "300")

    assert response.status_code == 201
    assert __latest_data(test_client, account) == {
        "title": "By hand",
        "amount": 300.0,
        "currency": "PLN",
        "balance": 1300.0,
    }


@pytest.mark.parametrize("typed", ["300", "-300", -300])
def test_withdrawal_lowers_the_balance_with_or_without_a_minus_sign(test_client, typed):
    account = __an_account()
    __add_operation(test_client, account, "MoneyDeposited", "1000")

    response = __add_operation(test_client, account, "MoneyWithdrawn", typed)

    assert response.status_code == 201
    assert __latest_data(test_client, account)["amount"] == -300.0
    assert __latest_data(test_client, account)["balance"] == 700.0


def test_deposit_typed_with_a_minus_sign_still_raises_the_balance(test_client):
    account = __an_account()

    __add_operation(test_client, account, "MoneyDeposited", "-300")

    assert __latest_data(test_client, account)["amount"] == 300.0
    assert __latest_data(test_client, account)["balance"] == 300.0


@pytest.mark.parametrize(
    "typed, amount",
    [("10,50", 10.5), (" 1 234,56 ", 1234.56), ("0,005", 0.01), (10, 10.0)],
)
def test_amount_is_read_as_a_number_of_grosze(test_client, typed, amount):
    account = __an_account()

    __add_operation(test_client, account, "MoneyDeposited", typed)

    assert __latest_data(test_client, account)["amount"] == amount
    assert __latest_data(test_client, account)["balance"] == amount


def test_first_event_of_a_stream_starts_from_zero(test_client):
    account = __an_account()

    __add_operation(test_client, account, "MoneyWithdrawn", "40")

    assert __latest_data(test_client, account)["balance"] == -40.0


def test_retirement_stream_keeps_a_balance_too(test_client):
    retirement = __an_account("retirement", "retirement")
    __add_operation(test_client, retirement, "MoneyDeposited", "2000")

    __add_operation(test_client, retirement, "MoneyDeposited", "0,10")

    assert __latest_data(test_client, retirement)["balance"] == 2000.1


def test_balance_sent_with_the_event_is_replaced(test_client):
    account = __an_account()

    __add_operation(test_client, account, "MoneyDeposited", "300", balance="999")

    assert __latest_data(test_client, account)["balance"] == 300.0


def test_blank_currency_is_stored_as_pln(test_client):
    account = __an_account()

    __add_operation(test_client, account, "MoneyDeposited", "300", currency="")

    assert __latest_data(test_client, account)["currency"] == "PLN"


@pytest.mark.parametrize(
    "typed, message",
    [
        (None, "Amount is required"),
        ("", "Amount is required"),
        ("  ", "Amount is required"),
        ("abc", "Amount must be a number, but 'abc' was provided"),
        ("1,234.50", "Amount must be a number, but '1,234.50' was provided"),
        ("NaN", "Amount must be a number, but 'NaN' was provided"),
        ("inf", "Amount must be a number, but 'inf' was provided"),
        ("1e400", "Amount must be a number, but '1e400' was provided"),
        (True, "Amount must be a number, but 'True' was provided"),
    ],
)
def test_missing_or_non_numeric_amount_is_refused_and_nothing_is_stored(
    test_client, typed, message
):
    account = __an_account()

    response = __add_operation(test_client, account, "MoneyDeposited", typed)

    assert response.status_code == 400
    assert response.get_json()["message"] == f"Failed to add an event. {message}"
    assert __events(test_client, account) == []


def test_import_after_a_manual_event_continues_from_its_balance(test_client):
    account = __an_account()
    __add_operation(test_client, account, "MoneyDeposited", "1000", "2026-03-01")
    __add_operation(test_client, account, "MoneyWithdrawn", "300", "2026-03-02")

    response = __import_ing_file(test_client, account, ("2026-03-03", "10,00"))

    assert response.status_code == 200
    assert __latest_data(test_client, account)["balance"] == 710.0


def test_events_stored_without_a_balance_count_in_the_next_ones(test_client):
    # what the Streams page stored before: text amounts and no balance
    account = __an_account()
    __add_operation(test_client, account, "MoneyDeposited", "1000", "2026-03-01")
    __store_without_balance(account, 2, "MoneyDeposited", "300")
    __store_without_balance(account, 3, "MoneyWithdrawn", "50")

    response = __import_ing_file(test_client, account, ("2026-03-04", "10,00"))
    __add_operation(test_client, account, "MoneyDeposited", "1", "2026-03-05")

    assert response.status_code == 200
    assert __latest_data(test_client, account)["balance"] == 1261.0
    assert __events(test_client, account)[1]["data"]["balance"] == 1260.0


def test_manual_deposit_counts_in_every_figure(test_client):
    this_month = date.today().replace(day=1)
    last_month = (this_month - timedelta(days=1)).replace(day=1)
    month_before = (last_month - timedelta(days=1)).replace(day=1)
    checking = __an_account()
    savings = __an_account(subtype="savings")
    opened = month_before.replace(day=10).isoformat()
    deposited = last_month.replace(day=15)
    __add_operation(test_client, checking, "MoneyDeposited", "1000", opened)
    __add_operation(test_client, savings, "MoneyDeposited", "8500", opened)

    __add_operation(
        test_client, checking, "MoneyDeposited", "300", deposited.isoformat()
    )
    views.update_views(month_before)

    indicators = views.load_view(views.main_indicators_key)
    assert indicators["savings"] == 9800
    assert indicators["lastMonthIncome"] == 300

    distribution = views.load_view(views.current_savings_distribution_key)
    totals = {row["type"]: row["total"] for row in distribution}
    assert totals["Checking Accounts"] == 1300

    history = views.load_view(views.total_history_per_day_key)
    per_day = dict(zip(history["date"], history["total"]))
    assert per_day[(deposited - timedelta(days=1)).isoformat()] == 9500
    assert per_day[deposited.isoformat()] == 9800

    income = views.load_view(views.monthly_income_key)
    per_month = dict(zip(income["date"], income["total"]))
    assert per_month[last_month.strftime("%Y-%m")] == 300

    operations = test_client.get(f"/api/accounts/{checking.id}/operations")
    newest = operations.get_json()[0]
    assert (newest["operation"], newest["balance"]) == (300.0, 1300.0)


def __an_account(stream_type: str = "account", subtype: str = "checking") -> es.Stream:
    stream = es.Stream(
        uuid.uuid4(),
        stream_type,
        subtype,
        "Hand-kept account",
        "Bank A",
        True,
        0,
        {"accountNumber": "iban-hand", "importer": "PL_ING"},
    )
    es.create([stream])
    return stream


def __add_operation(
    test_client, stream, event_type, amount, occured_at="2026-03-10", **data
):
    payload = {"currency": "PLN", "title": "By hand", **data}
    if amount is not None:
        payload["amount"] = amount
    version = test_client.get(f"/api/streams/{stream.id}").get_json()["version"]
    return test_client.post(
        f"/api/streams/{stream.id}/events",
        json={
            "type": event_type,
            "data": payload,
            "occuredAt": occured_at,
            "version": version + 1,
        },
    )


def __events(test_client, stream) -> list[dict]:
    """Latest first."""
    return test_client.get(f"/api/streams/{stream.id}/events").get_json()


def __latest_data(test_client, stream) -> dict:
    return __events(test_client, stream)[0]["data"]


def __store_without_balance(stream, version, event_type, amount):
    data = {"title": "Old", "amount": amount, "currency": "PLN"}
    occured_at = datetime(2026, 3, version, tzinfo=timezone.utc)
    es.store([es.Event(stream.type, stream.id, event_type, data, occured_at, version)])


def __import_ing_file(test_client, stream, operation: tuple[str, str]):
    day, amount = operation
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
