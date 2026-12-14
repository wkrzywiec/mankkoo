import json
from datetime import date

import mankkoo.data_for_test as td
import mankkoo.database as db
import mankkoo.event_store as es
import mankkoo.views as views


def test_main_indicators(test_client):
    # GIVEN
    view = {
        "lastMonthIncome": None,
        "lastMonthSpending": None,
        "netWorth": None,
        "savings": 1235.78,
    }
    insert_view(views.main_indicators_key, view)

    # WHEN
    response = test_client.get("/api/main/indicators")

    # THEN
    assert response.status_code == 200
    res_body = response.get_json()

    assert res_body == view


def test_savings_distribution(test_client):
    # GIVEN
    view = [
        {"type": "checking", "total": 3467.07, "percentage": 0.3467},
        {"type": "savings", "total": 9740.01, "percentage": 0.2974},
        {"type": "cash", "total": 0, "percentage": 0},
        {"type": "stocks", "total": 2590.3, "percentage": 0.259},
        {"type": "retirement", "total": 969, "percentage": 0.0969},
    ]
    insert_view(views.current_savings_distribution_key, view)

    # WHEN
    response = test_client.get("/api/main/savings-distribution")

    # THEN
    assert response.status_code == 200
    res_body = response.get_json()
    assert view == res_body


def test_savings_distribution_of_an_owner_with_only_a_checking_account(test_client):
    # GIVEN
    __store(td.an_account_with_operations([{"date": "01-01-2021", "operation": 1000}]))

    # WHEN
    response = test_client.get("/api/main/savings-distribution")

    # THEN
    assert response.get_json() == [
        {"type": "Checking Accounts", "total": 1000, "percentage": 1}
    ]


def test_savings_distribution_lists_holdings_worth_zero(test_client):
    # GIVEN an emptied checking account and a retirement account, nothing else
    __store(
        td.an_account_with_operations(
            [
                {"date": "01-01-2021", "operation": 1000},
                {"date": "02-01-2021", "operation": -1000},
            ]
        ),
        td.retirement_events([{"date": "01-01-2021", "operation": 0}]),
    )

    # WHEN
    response = test_client.get("/api/main/savings-distribution")

    # THEN
    assert response.get_json() == [
        {"type": "Checking Accounts", "total": 0, "percentage": 0},
        {"type": "Retirement", "total": 0, "percentage": 0},
    ]


def test_savings_distribution_lists_sold_out_investments_as_zero(test_client):
    # GIVEN
    sold_out = [
        {"date": "01-01-2021", "operation": 100},
        {"date": "02-01-2021", "operation": -100},
    ]
    __store(
        td.an_account_with_operations([{"date": "01-01-2021", "operation": 1000}]),
        td.investment_events(sold_out),
        td.stock_events(sold_out),
    )

    # WHEN
    response = test_client.get("/api/main/savings-distribution")

    # THEN
    assert response.get_json() == [
        {"type": "Checking Accounts", "total": 1000, "percentage": 1},
        {"type": "Investments", "total": 0, "percentage": 0},
        {"type": "Stocks & ETFs", "total": 0, "percentage": 0},
    ]


def test_savings_distribution_of_an_empty_database(test_client):
    # GIVEN
    views.update_views(date(2021, 1, 1))

    # WHEN
    response = test_client.get("/api/main/savings-distribution")

    # THEN
    assert response.status_code == 200
    assert response.get_json() == []


def test_savings_distribution_before_any_view_is_built(test_client):
    response = test_client.get("/api/main/savings-distribution")

    assert response.status_code == 200
    assert response.get_json() == []


def __store(*holdings: dict):
    es.create([holding["stream"] for holding in holdings])
    es.store([event for holding in holdings for event in holding["events"]])
    views.update_views(date(2021, 1, 1))


def test_total_history(test_client):
    # GIVEN
    view = {
        "date": ["2021-01-01", "2021-01-02", "2021-01-03"],
        "total": [1123.34, 1123.34, 789.87],
    }
    insert_view(views.total_history_per_day_key, view)

    # WHEN
    response = test_client.get("/api/main/total-history")

    # THEN
    assert response.status_code == 200
    res_body = response.get_json()
    assert view == res_body


def insert_view(name: str, content: dict | list):
    # not sure why this is needed since before each test db is cleaned up
    db.execute("TRUNCATE views;")
    db.execute(
        f"INSERT INTO views (name, content) VALUES ('{name}', '{json.dumps(content)}'::jsonb);"
    )
