"""Every view and list shows an investment's Current value (#113).

The saved figures of the events below disagree with the history on purpose.
"""

import uuid
from datetime import date, datetime

import pytest

import mankkoo.event_store as es
import mankkoo.views as views


def _stream(type, subtype, name, wallet="IKE"):
    labels = {"wallet": wallet}
    return es.Stream(uuid.uuid4(), type, subtype, name, "Bank", True, 0, {}, labels)


def _events(stream, *entries):
    return [
        es.Event(stream.type, stream.id, event_type, data, occured_at, version)
        for version, (occured_at, event_type, data) in enumerate(entries, start=1)
    ]


@pytest.fixture
def etf():
    """10 units bought for 1000, 4 of them sold: 600 is still held."""
    stream = _stream("stocks", "ETF", "ETF")
    es.create([stream])
    es.store(
        _events(
            stream,
            (
                datetime(2024, 1, 10),
                "ETFBought",
                {"totalValue": 1000, "units": 10, "balance": 7777},
            ),
            (
                datetime(2024, 2, 10),
                "ETFSold",
                {"totalValue": 500, "units": 4, "balance": 8888},
            ),
        )
    )
    return stream


def test_investment_list_shows_the_current_value(etf, test_client):
    investments = test_client.get("/api/investments").get_json()

    assert [(i["name"], i["balance"]) for i in investments] == [("ETF", 600)]


def test_transaction_list_shows_the_current_value_after_each_event(etf, test_client):
    transactions = test_client.get(f"/api/investments/transactions/{etf.id}").get_json()

    assert [t["balance"] for t in transactions] == [600, 1000]


@pytest.fixture
def bonds():
    """3 bonds priced at 150 each: worth 450. The price update saves no value."""
    stream = _stream("investment", "treasury_bonds", "Bonds", wallet="Personal")
    es.create([stream])
    es.store(
        _events(
            stream,
            (
                datetime(2024, 1, 10),
                "TreasuryBondsBought",
                {"totalValue": 300, "units": 3, "balance": 1},
            ),
            (datetime(2024, 2, 10), "TreasuryBondsPriced", {"pricePerUnit": 150}),
        )
    )
    return stream


def _updated_views():
    views.update_views(date(2024, 1, 1))
    return views.load_view


def test_totals_and_distributions_use_the_current_value(etf, bonds):
    view = _updated_views()

    assert view(views.main_indicators_key)["savings"] == 1050
    assert view(views.investment_indicators_key)["totalInvestments"] == 1050
    assert view(views.current_savings_distribution_key) == [
        {"type": "Investments", "total": 450, "percentage": 0.4286},
        {"type": "Stocks & ETFs", "total": 600, "percentage": 0.5714},
        {"type": "Retirement", "total": None, "percentage": None},
    ]
    assert view(views.investment_types_distribution_key) == [
        {"type": "Etf", "total": 600, "percentage": 0.5714},
        {"type": "Treasury Bonds", "total": 450, "percentage": 0.4286},
    ]
    assert view(views.investment_wallets_distribution_key) == [
        {"wallet": "IKE", "total": 600, "percentage": 0.5714},
        {"wallet": "Personal", "total": 450, "percentage": 0.4286},
    ]
    assert view(views.investment_types_distribution_per_wallet_key) == [
        {"wallet": "IKE", "type": "Etf", "total": 600, "percentage": 1},
        {"wallet": "Personal", "type": "Treasury Bonds", "total": 450, "percentage": 1},
    ]


def test_histories_use_the_current_value(etf, bonds):
    view = _updated_views()

    history = view(views.total_history_per_day_key)
    totals = dict(zip(history["date"], history["total"]))
    assert (totals["2024-01-10"], totals["2024-02-10"]) == (1300, 1050)

    income = view(views.monthly_income_key)
    assert income["total"][:2] == [1300, -250]


def test_a_fraction_of_a_grosz_reads_the_same_everywhere(test_client):
    # 2 of 3 units bought for 100 are still held: 66.666..., so 66.67 each
    streams = [_stream("stocks", "ETF", name) for name in ("First", "Second")]
    es.create(streams)
    for stream in streams:
        es.store(
            _events(
                stream,
                (datetime(2024, 1, 10), "ETFBought", {"totalValue": 100, "units": 3}),
                (datetime(2024, 1, 20), "ETFSold", {"totalValue": 40, "units": 1}),
            )
        )
    view = _updated_views()

    investments = test_client.get("/api/investments").get_json()
    assert [i["balance"] for i in investments] == [66.67, 66.67]
    transactions = test_client.get(
        f"/api/investments/transactions/{streams[0].id}"
    ).get_json()
    assert transactions[0]["balance"] == 66.67

    # totals add up what the list shows
    assert view(views.main_indicators_key)["savings"] == 133.34
    assert view(views.investment_types_distribution_key)[0]["total"] == 133.34
    assert view(views.investment_deposited_vs_value_key)[0]["value"] == 133.34
    assert view(views.investment_deposited_vs_value_history_key)["types"]["total"][
        "value"
    ] == [133.34]
    assert view(views.total_history_per_day_key)["total"][0] == 133.34


def test_investments_of_the_same_subtype_and_value_are_each_counted():
    twins = [
        _stream("investment", "treasury_bonds", name) for name in ("First", "Second")
    ]
    savings = _stream("account", "savings", "Savings")
    es.create([*twins, savings])
    for stream in twins:
        es.store(
            _events(
                stream,
                (
                    datetime(2024, 1, 10),
                    "TreasuryBondsBought",
                    {"totalValue": 500, "units": 5},
                ),
            )
        )
    es.store(
        _events(savings, (datetime(2024, 1, 10), "MoneyDeposited", {"balance": 100}))
    )

    view = _updated_views()

    assert view(views.main_indicators_key)["savings"] == 1100
    assert view(views.investment_indicators_key)["totalInvestments"] == 1100


def test_equal_account_and_retirement_balances_are_each_counted():
    streams = [
        _stream("account", "savings", "Savings"),
        _stream("retirement", "savings", "Retirement"),
    ]
    es.create(streams)
    for stream in streams:
        es.store(
            _events(stream, (datetime(2024, 1, 10), "MoneyDeposited", {"balance": 100}))
        )

    view = _updated_views()

    assert view(views.main_indicators_key)["savings"] == 200


def test_investment_list_names_an_unknown_event_type(test_client):
    stream = _stream("stocks", "ETF", "ETF")
    es.create([stream])
    es.store(_events(stream, (datetime(2024, 1, 10), "ETFSplit", {"units": 10})))

    response = test_client.get("/api/investments")

    assert response.status_code == 422
    assert response.get_json()["message"] == "Unknown investment event type: 'ETFSplit'"
