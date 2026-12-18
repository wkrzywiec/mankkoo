"""Removed events are gone for every reader: lists, balances, investments and views."""

import json
import time
from datetime import datetime

import mankkoo.app as app
import mankkoo.data_for_test as dt
import mankkoo.event_store as es
import mankkoo.views as views

JSON = {"Content-Type": "application/json", "Accept": "application/json"}


def test_removed_operations_are_not_listed_for_an_account(test_client):
    # GIVEN
    account = __stored_account([1000, -300])

    # WHEN
    es.remove_events_from(account.id, 3)

    # THEN
    operations = test_client.get(f"/api/accounts/{account.id}/operations").get_json()
    assert [operation["balance"] for operation in operations] == [1000, 0]


def test_a_new_operation_continues_from_the_balance_before_the_removed_ones(
    test_client,
):
    # GIVEN
    account = __stored_account([1000, -300])
    es.remove_events_from(account.id, 3)

    # WHEN
    response = test_client.post(
        f"/api/streams/{account.id}/events",
        data=json.dumps(
            {
                "type": "MoneyDeposited",
                "data": {"amount": 50.0},
                "occuredAt": "2021-02-01",
                "version": 3,
            }
        ),
        headers=JSON,
    )

    # THEN
    assert response.status_code == 201
    operations = test_client.get(f"/api/accounts/{account.id}/operations").get_json()
    assert sorted(operation["balance"] for operation in operations) == [0, 1000, 1050]


def test_the_opening_date_of_an_account_comes_from_its_live_first_event(test_client):
    # GIVEN
    account = __stored_account([1000])
    es.remove_events_from(account.id, 1)

    # WHEN
    test_client.post(
        f"/api/streams/{account.id}/events",
        data=json.dumps(
            {
                "type": "AccountOpened",
                "data": {"balance": 0.0},
                "occuredAt": "2022-03-04",
                "version": 1,
            }
        ),
        headers=JSON,
    )

    # THEN
    accounts = test_client.get("/api/accounts").get_json()
    assert [a["openedAt"] for a in accounts] == ["2022-03-04"]


def test_removed_transactions_are_not_listed_for_an_investment(test_client):
    # GIVEN
    stocks = dt.stock_events(
        [
            {"date": "02-01-2021", "operation": 100},
            {"date": "03-01-2021", "operation": 200},
        ]
    )
    es.create([stocks["stream"]])
    es.store(stocks["events"])

    # WHEN
    es.remove_events_from(stocks["stream"].id, 2)

    # THEN
    transactions = test_client.get(
        f"/api/investments/transactions/{stocks['stream'].id}"
    ).get_json()
    assert [transaction["totalValue"] for transaction in transactions] == [100]


def test_a_savings_account_is_listed_once_with_the_balance_of_its_live_events(
    test_client,
):
    # GIVEN
    savings = __stored_account([1000, -300], type="savings")
    es.remove_events_from(savings.id, 3)
    test_client.post(
        f"/api/streams/{savings.id}/events",
        data=json.dumps(
            {
                "type": "MoneyDeposited",
                "data": {"amount": 50.0},
                "occuredAt": "2021-02-01",
                "version": 3,
            }
        ),
        headers=JSON,
    )

    # WHEN
    investments = test_client.get("/api/investments").get_json()

    # THEN
    listed = [i for i in investments if i["id"] == str(savings.id)]
    assert [i["balance"] for i in listed] == [1050]


def test_views_are_refreshed_after_events_are_removed():
    # GIVEN
    app.start_listener_thread()
    account = __stored_account([1000, -300])
    __wait_for(lambda: __savings() == 700)

    # WHEN
    es.remove_events_from(account.id, 3)

    # THEN
    __wait_for(lambda: __savings() == 1000)
    __wait_for(
        lambda: views.load_view(views.total_history_per_day_key)
        == {"date": ["2021-01-02", "2021-01-01"], "total": [1000, 0]}
    )
    __wait_for(
        lambda: views.load_view(views.current_savings_distribution_key)
        == [{"type": "Checking Accounts", "total": 1000, "percentage": 1}]
    )


def test_views_count_a_reused_version_once():
    # GIVEN
    app.start_listener_thread()
    account = __stored_account([1000, -300])
    __wait_for(lambda: __savings() == 700)
    es.remove_events_from(account.id, 3)
    __wait_for(lambda: __savings() == 1000)

    # WHEN
    es.store(
        [dt.account_operation_event(account.id, 50.0, 1000.0, 3, datetime(2021, 2, 1))]
    )

    # THEN
    __wait_for(lambda: __savings() == 1050)


def test_views_are_empty_after_all_events_of_a_stream_are_removed():
    # GIVEN
    app.start_listener_thread()
    account = __stored_account([1000, -300])
    __wait_for(lambda: __savings() == 700)

    # WHEN
    es.remove_events_from(account.id, 1)

    # THEN
    __wait_for(lambda: __savings() == 0)
    __wait_for(
        lambda: views.load_view(views.total_history_per_day_key)
        == {"date": [], "total": []}
    )


def __stored_account(operations: list[float], type: str = "checking") -> es.Stream:
    account = dt.an_account_with_operations(
        [
            {"date": f"{index + 2:02d}-01-2021", "operation": operation}
            for index, operation in enumerate(operations)
        ],
        type=type,
    )
    es.create([account["stream"]])
    es.store(account["events"])
    return account["stream"]


def __savings():
    view = views.load_view(views.main_indicators_key)
    return None if view is None else view["savings"]


def __wait_for(condition, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return
        time.sleep(0.2)
    raise TimeoutError(f"Condition was not met within {timeout} seconds.")
