"""Profit of each investment and of a wallet, as the wallet tabs of the Investments page read it (#116)."""

import uuid
from datetime import datetime

import pytest

import mankkoo.event_store as es


def _stream(type, subtype, name, wallet, active=True, include_in_wealth=True):
    labels = {"wallet": wallet}
    if not include_in_wealth:
        labels["include_in_wealth"] = "false"
    return es.Stream(uuid.uuid4(), type, subtype, name, "Bank", active, 0, {}, labels)


def _events(stream, *entries):
    return [
        es.Event(stream.type, stream.id, event_type, data, occured_at, version)
        for version, (occured_at, event_type, data) in enumerate(entries, start=1)
    ]


def _bought(total, units, day=10):
    return (
        datetime(2024, 1, day),
        "ETFBought",
        {"totalValue": total, "units": units},
    )


def _priced(total, day=20):
    return (datetime(2024, 2, day), "ETFPriced", {"balance": total})


def _sold(total, units, day=25):
    return (datetime(2024, 3, day), "ETFSold", {"totalValue": total, "units": -units})


@pytest.fixture
def wallet(test_client):
    """Wallet IKE with open, sold out, closed and excluded investments, a savings account, and a wallet next to it."""
    grown = _stream("stocks", "ETF", "Grown ETF", "IKE")
    sold_out = _stream("stocks", "ETF", "Sold out ETF", "IKE")
    closed_sold = _stream("stocks", "ETF", "Closed sold ETF", "IKE", active=False)
    closed_held = _stream("stocks", "ETF", "Closed held ETF", "IKE", active=False)
    excluded = _stream("stocks", "ETF", "Excluded ETF", "IKE", include_in_wealth=False)
    savings = _stream("account", "savings", "Savings", "IKE")
    other = _stream("stocks", "ETF", "Other wallet ETF", "Other")
    es.create([grown, sold_out, closed_sold, closed_held, excluded, savings, other])
    es.store(
        [
            *_events(grown, _bought(1000, 10), _priced(1500)),
            # sold for more than was paid in: Deposited is negative, Profit is what was taken
            *_events(sold_out, _bought(500, 5), _sold(700, 5)),
            *_events(closed_sold, _bought(300, 3), _sold(360, 3)),
            *_events(closed_held, _bought(200, 2), _priced(260)),
            *_events(excluded, _bought(100, 1)),
            *_events(
                savings,
                (datetime(2024, 1, 2), "AccountOpened", {"balance": 0}),
                (
                    datetime(2024, 1, 3),
                    "MoneyDeposited",
                    {"amount": 4000, "balance": 4000},
                ),
            ),
            *_events(other, _bought(50, 1)),
        ]
    )
    return test_client


def _figures(investment):
    return {
        key: investment[key]
        for key in ("balance", "deposited", "profit", "profitPercentage")
    }


def test_each_investment_in_the_list_has_deposited_current_value_and_profit(wallet):
    response = wallet.get("/api/investments?wallet=IKE&active=true")

    assert response.status_code == 200
    investments = {i["name"]: _figures(i) for i in response.get_json()}
    assert investments == {
        "Grown ETF": {
            "balance": 1500,
            "deposited": 1000,
            "profit": 500,
            "profitPercentage": 0.5,
        },
        # Profit % is a dash (no value) when Deposited is negative
        "Sold out ETF": {
            "balance": 0,
            "deposited": -200,
            "profit": 200,
            "profitPercentage": None,
        },
        "Excluded ETF": {
            "balance": 100,
            "deposited": 100,
            "profit": 0,
            "profitPercentage": 0,
        },
        # a savings account has no Profit
        "Savings": {
            "balance": 4000,
            "deposited": None,
            "profit": None,
            "profitPercentage": None,
        },
    }


def test_closed_investments_of_a_wallet_are_summed_in_one_row(wallet):
    response = wallet.get("/api/investments/profit?wallet=IKE")

    assert response.status_code == 200
    # Closed sold ETF: -60 deposited, nothing left; Closed held ETF: 200 deposited, worth 260
    assert response.get_json()["closed"] == {
        "deposited": 140,
        "value": 260,
        "profit": 120,
        "profitPercentage": 0.8571,
    }


def test_wallet_total_covers_every_investment_of_the_wallet_and_no_savings_account(
    wallet,
):
    response = wallet.get("/api/investments/profit?wallet=IKE")

    # grown 1000/1500, sold out -200/0, excluded from Wealth 100/100, and the closed ones 140/260;
    # the savings account and the other wallet are not in it
    assert response.get_json()["total"] == {
        "deposited": 1040,
        "value": 1860,
        "profit": 820,
        "profitPercentage": 0.7885,
    }


def test_a_wallet_without_closed_investments_has_no_closed_row(wallet):
    response = wallet.get("/api/investments/profit?wallet=Other")

    assert response.get_json() == {
        "closed": None,
        "total": {
            "deposited": 50,
            "value": 50,
            "profit": 0,
            "profitPercentage": 0,
        },
    }


def test_profit_percentage_of_the_wallet_is_missing_when_deposited_is_not_positive(
    test_client,
):
    stream = _stream("stocks", "ETF", "Sold out ETF", "Sold")
    es.create([stream])
    es.store(_events(stream, _bought(500, 5), _sold(700, 5)))

    total = test_client.get("/api/investments/profit?wallet=Sold").get_json()["total"]

    assert total == {
        "deposited": -200,
        "value": 0,
        "profit": 200,
        "profitPercentage": None,
    }


def test_figures_change_as_soon_as_an_investment_event_is_added(wallet):
    # no wait for the views: the figures are calculated from the events when asked for
    stream_id = next(
        i["id"]
        for i in wallet.get("/api/investments?wallet=IKE&active=true").get_json()
        if i["name"] == "Grown ETF"
    )

    response = wallet.post(
        "/api/investments/events",
        json={
            "streamId": stream_id,
            "eventType": "buy",
            "occuredAt": "2024-05-01",
            "units": 1,
            "totalValue": 150,
        },
    )
    assert response.status_code == 201

    investments = wallet.get("/api/investments?wallet=IKE&active=true").get_json()
    grown = next(i for i in investments if i["name"] == "Grown ETF")
    assert (grown["deposited"], grown["balance"], grown["profit"]) == (1150, 1650, 500)
    total = wallet.get("/api/investments/profit?wallet=IKE").get_json()["total"]
    assert (total["deposited"], total["value"], total["profit"]) == (1190, 2010, 820)
