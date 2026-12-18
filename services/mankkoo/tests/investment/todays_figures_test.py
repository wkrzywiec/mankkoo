"""Investment figures as the views, endpoints and the form show them.

Written to pin them before the calculations moved into one module (#111).
"""

import uuid
from datetime import date, datetime
from types import SimpleNamespace

import pytest

import mankkoo.database as db
import mankkoo.event_store as es
import mankkoo.views as views
from mankkoo.app import handle_notification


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


@pytest.fixture
def portfolio():
    etf = _stream("stocks", "ETF", "ETF", "IKE")
    bonds = _stream("investment", "treasury_bonds", "Bonds", "IKE")
    # same subtype and value as `bonds` once both are worth 550
    twin_bonds = _stream("investment", "treasury_bonds", "Twin bonds", "Personal")
    gold = _stream("investment", "gold", "Gold", "Personal")
    excluded = _stream("stocks", "ETF", "Excluded ETF", "IKE", include_in_wealth=False)
    inactive = _stream("stocks", "ETF", "Inactive ETF", "Old", active=False)
    empty = _stream("investment", "real_estate", "No events yet", "Empty")
    savings = _stream("account", "savings", "Savings", "Personal")
    checking = _stream("account", "checking", "Checking", "Personal")
    streams = [
        etf,
        bonds,
        twin_bonds,
        gold,
        excluded,
        inactive,
        empty,
        savings,
        checking,
    ]

    events = [
        *_events(
            etf,
            (
                datetime(2024, 1, 10),
                "ETFBought",
                {"totalValue": 1000, "balance": 1000, "units": 10, "averagePrice": 100},
            ),
            (
                datetime(2024, 2, 15),
                "ETFPriced",
                {"balance": 1500, "pricePerUnit": 150},
            ),
            # a sale stores a positive total, as the form does; noon on the last day of a month
            (
                datetime(2024, 2, 29, 12),
                "ETFSold",
                {"totalValue": 600, "balance": 900, "units": -4, "averagePrice": 150},
            ),
        ),
        *_events(
            bonds,
            (
                datetime(2024, 1, 20),
                "TreasuryBondsBought",
                {"totalValue": 500, "balance": 500, "units": 5, "pricePerUnit": 100},
            ),
            (
                datetime(2024, 3, 5),
                "TreasuryBondsPriced",
                {
                    "balance": 550,
                    "units": 5,
                    "pricePerUnit": 110,
                    "comment": "new price",
                },
            ),
        ),
        *_events(
            twin_bonds,
            (
                datetime(2024, 1, 20),
                "TreasuryBondsBought",
                {"totalValue": 550, "balance": 550, "units": 5},
            ),
        ),
        *_events(
            gold,
            (
                datetime(2024, 1, 5),
                "GoldBought",
                {"totalValue": 2000, "balance": 2000, "weight": 10, "unitPrice": 200},
            ),
            (
                datetime(2024, 3, 1),
                "GoldSold",
                {"totalValue": 1200, "balance": 1200, "weight": 5, "unitPrice": 240},
            ),
        ),
        *_events(
            excluded,
            (
                datetime(2024, 1, 10),
                "ETFBought",
                {"totalValue": 300, "balance": 300, "units": 3},
            ),
        ),
        *_events(
            inactive,
            (
                datetime(2024, 1, 10),
                "ETFBought",
                {"totalValue": 70, "balance": 70, "units": 1},
            ),
        ),
        *_events(
            savings,
            (datetime(2024, 1, 2), "AccountOpened", {"balance": 0}),
            (datetime(2024, 1, 3), "MoneyDeposited", {"amount": 4000, "balance": 4000}),
        ),
        *_events(
            checking,
            (datetime(2024, 1, 2), "MoneyDeposited", {"amount": 100, "balance": 100}),
        ),
    ]
    es.create(streams)
    es.store(events)
    return {"etf": etf, "bonds": bonds, "savings": savings}


def _updated_view(key):
    views.update_views(date(2024, 1, 1))
    return views.load_view(key)


def test_total_savings_and_distribution(portfolio):
    views.update_views(date(2024, 1, 1))

    assert views.load_view(views.main_indicators_key) == {
        "savings": 7170,
        "netWorth": None,
        "lastMonthIncome": 0,
        "lastMonthSpending": None,
    }
    assert views.load_view(views.current_savings_distribution_key) == [
        {"type": "Checking Accounts", "total": 100, "percentage": 0.0139},
        {"type": "Savings Accounts", "total": 4000, "percentage": 0.5579},
        {"type": "Investments", "total": 2100, "percentage": 0.2929},
        {"type": "Stocks & ETFs", "total": 970, "percentage": 0.1353},
    ]


def test_total_history_and_monthly_income(portfolio):
    views.update_views(date(2024, 1, 1))

    history = views.load_view(views.total_history_per_day_key)
    totals = dict(zip(history["date"], history["total"]))
    assert history["date"][0] == "2024-03-05"
    assert history["date"][-1] == "2024-01-02"
    assert len(history["date"]) == 64
    assert {
        day: totals[day]
        for day in [
            "2024-01-02",
            "2024-01-03",
            "2024-01-05",
            "2024-01-10",
            "2024-01-20",
            "2024-02-15",
            "2024-02-29",
            "2024-03-01",
            "2024-03-05",
        ]
    } == {
        "2024-01-02": 100,
        "2024-01-03": 4100,
        "2024-01-05": 6100,
        "2024-01-10": 7170,
        "2024-01-20": 8220,
        "2024-02-15": 8720,
        "2024-02-29": 8720,
        "2024-03-01": 7120,
        "2024-03-05": 7170,
    }

    income = views.load_view(views.monthly_income_key)
    assert income["date"][:4] == ["2024-01", "2024-02", "2024-03", "2024-04"]
    assert income["total"][:3] == [8220, 500, 50]
    assert set(income["total"][3:]) == {0}


def test_investment_indicators_and_distributions(portfolio):
    views.update_views(date(2024, 1, 1))

    assert views.load_view(views.investment_indicators_key)["totalInvestments"] == 7000
    assert views.load_view(views.investment_types_distribution_key) == [
        {"type": "Savings Accounts", "total": 4000, "percentage": 0.5714},
        {"type": "Treasury Bonds", "total": 1100, "percentage": 0.1571},
        {"type": "Gold", "total": 1000, "percentage": 0.1429},
        {"type": "Etf", "total": 900, "percentage": 0.1286},
    ]
    assert views.load_view(views.investment_wallets_distribution_key) == [
        {"wallet": "Personal", "total": 5550, "percentage": 0.7603},
        {"wallet": "IKE", "total": 1750, "percentage": 0.2397},
    ]
    assert views.load_view(views.investment_types_distribution_per_wallet_key) == [
        {"wallet": "IKE", "type": "Etf", "total": 1200, "percentage": 0.6857},
        {"wallet": "IKE", "type": "Treasury Bonds", "total": 550, "percentage": 0.3143},
        {
            "wallet": "Personal",
            "type": "Savings Accounts",
            "total": 4000,
            "percentage": 0.7207,
        },
        {"wallet": "Personal", "type": "Gold", "total": 1000, "percentage": 0.1802},
        {
            "wallet": "Personal",
            "type": "Treasury Bonds",
            "total": 550,
            "percentage": 0.0991,
        },
    ]


def test_deposited_vs_value(portfolio):
    views.update_views(date(2024, 1, 1))

    assert views.load_view(views.investment_deposited_vs_value_key) == [
        {"type": "Treasury Bonds", "deposited": 1050, "value": 1100},
        # half the gold is sold; its saved balance says 1200
        {"type": "Gold", "deposited": 800, "value": 1000},
        # the inactive ETF (70) counts, the one excluded from Wealth (300) does not
        {"type": "Etf", "deposited": 470, "value": 970},
    ]
    # a wallet covers every investment in it, inactive and excluded ones too
    assert views.load_view(views.investment_deposited_vs_value_per_wallet_key) == [
        {"wallet": "IKE", "deposited": 1200, "value": 1750},
        {"wallet": "Personal", "deposited": 1350, "value": 1550},
        {"wallet": "Old", "deposited": 70, "value": 70},
    ]


def _series(deposited, value):
    return {"deposited": deposited, "value": value}


MONTHS = ["2024-01", "2024-02", "2024-03"]
NOTHING = _series([0, 0, 0], [0, 0, 0])
# every investment in Wealth, the inactive ETF (70) included
IN_WEALTH = _series([4120, 4120, 2320], [4120, 4620, 3070])
# ... and the ETF excluded from Wealth (300)
EVERYTHING = _series([4420, 4420, 2620], [4420, 4920, 3370])


def test_deposited_vs_value_history(portfolio):
    assert _updated_view(views.investment_deposited_vs_value_history_key) == {
        "dates": MONTHS,
        "types": {
            "Etf": _series([1070, 1070, 470], [1070, 1570, 970]),
            "Gold": _series([2000, 2000, 800], [2000, 2000, 1000]),
            "Real Estate": NOTHING,
            "Treasury Bonds": _series([1050, 1050, 1050], [1050, 1050, 1100]),
            "total": IN_WEALTH,
        },
    }
    assert views.load_view(
        views.investment_deposited_vs_value_history_per_wallet_key
    ) == {
        "dates": MONTHS,
        "wallets": {
            "Empty": NOTHING,
            "IKE": _series([1800, 1800, 1200], [1800, 2300, 1750]),
            "Old": _series([70, 70, 70], [70, 70, 70]),
            "Personal": _series([2550, 2550, 1350], [2550, 2550, 1550]),
            "total": EVERYTHING,
        },
    }
    assert views.load_view(
        views.investment_deposited_vs_value_history_by_type_per_wallet_key
    ) == {
        "dates": MONTHS,
        "wallets": {
            "Empty": {"Real Estate": NOTHING, "total": NOTHING},
            "IKE": {
                "Etf": _series([1300, 1300, 700], [1300, 1800, 1200]),
                "Treasury Bonds": _series([500, 500, 500], [500, 500, 550]),
                "total": _series([1800, 1800, 1200], [1800, 2300, 1750]),
            },
            "Old": {
                "Etf": _series([70, 70, 70], [70, 70, 70]),
                "total": _series([70, 70, 70], [70, 70, 70]),
            },
            "Personal": {
                "Gold": _series([2000, 2000, 800], [2000, 2000, 1000]),
                "Treasury Bonds": _series([550, 550, 550], [550, 550, 550]),
                "total": _series([2550, 2550, 1350], [2550, 2550, 1550]),
            },
        },
    }


def test_investment_list(portfolio, test_client):
    investments = test_client.get("/api/investments").get_json()

    assert [i["balance"] for i in investments] == [
        4000,
        1000,
        900,
        550,
        550,
        300,
        70,
        0,
    ]
    assert {i["name"]: i["balance"] for i in investments} == {
        "Savings": 4000,
        "Gold": 1000,
        "ETF": 900,
        "Bonds": 550,
        "Twin bonds": 550,
        "Excluded ETF": 300,
        "Inactive ETF": 70,
        "No events yet": 0,
    }


def _transaction(occured_at, event_type, units, price, total, balance, comment=None):
    return {
        "occuredAt": occured_at,
        "eventType": event_type,
        "unitsCount": units,
        "pricePerUnit": price,
        "totalValue": total,
        "balance": balance,
        "comment": comment,
    }


@pytest.mark.parametrize(
    "name, expected",
    [
        (
            "etf",
            [
                _transaction("2024-02-29", "ETF Sold", -4, 150, 600, 900),
                # the unit price is derived from the total and the units held
                _transaction("2024-02-15", "ETF Priced", None, 150, None, 1500),
                _transaction("2024-01-10", "ETF Bought", 10, 100, 1000, 1000),
            ],
        ),
        (
            "bonds",
            [
                _transaction(
                    "2024-03-05",
                    "Treasury Bonds Priced",
                    5,
                    110,
                    None,
                    550,
                    "new price",
                ),
                _transaction("2024-01-20", "Treasury Bonds Bought", 5, 100, 500, 500),
            ],
        ),
        (
            "savings",
            [
                _transaction("2024-01-03", "Money Deposited", None, 4000, 4000, 4000),
                _transaction("2024-01-02", "Account Opened", None, None, None, 0),
            ],
        ),
    ],
)
def test_transaction_list(portfolio, test_client, name, expected):
    response = test_client.get(f"/api/investments/transactions/{portfolio[name].id}")

    assert response.get_json() == expected


def _submit(
    test_client, stream, event_type, total_value=None, units=None, price_per_unit=None
):
    body = {
        "streamId": str(stream.id),
        "eventType": event_type,
        "occuredAt": "2024-05-01",
    }
    for name, value in (
        ("totalValue", total_value),
        ("units", units),
        ("pricePerUnit", price_per_unit),
    ):
        if value is not None:
            body[name] = value
    response = test_client.post("/api/investments/events", json=body)
    return response.status_code, response.get_json()


def _stored(stream):
    return [(e.event_type, e.data) for e in es.load(stream.id)]


def _data(**fields):
    return {**fields, "currency": "PLN", "comment": ""}


def test_form_for_treasury_bonds(test_client):
    stream = _stream("investment", "treasury_bonds", "Bonds", "IKE")
    es.create([stream])

    assert _submit(test_client, stream, "buy", 1000, units=10)[0] == 201
    assert _submit(test_client, stream, "price_update", price_per_unit=110)[0] == 201
    assert _submit(test_client, stream, "price_update", price_per_unit=120)[0] == 201
    # price updates leave the 10 bonds bought as they are
    status, body = _submit(test_client, stream, "sell", 500, units=11)
    assert (status, body["details"]) == (
        400,
        "Cannot sell more units than currently owned",
    )
    assert _submit(test_client, stream, "sell", 500, units=5)[0] == 201

    assert _stored(stream) == [
        (
            "TreasuryBondsBought",
            _data(totalValue=1000, balance=1000, units=10, pricePerUnit=100),
        ),
        ("TreasuryBondsPriced", _data(balance=1100, units=10, pricePerUnit=110)),
        ("TreasuryBondsPriced", _data(balance=1200, units=10, pricePerUnit=120)),
        (
            "TreasuryBondsMatured",
            _data(totalValue=500, balance=600, units=-5, pricePerUnit=100),
        ),
    ]


def test_form_for_etf(test_client):
    stream = _stream("stocks", "ETF", "ETF", "IKE")
    es.create([stream])

    assert _submit(test_client, stream, "buy", 1000, units=10)[0] == 201
    assert _submit(test_client, stream, "price_update", price_per_unit=120)[0] == 201
    assert _submit(test_client, stream, "sell", 480, units=4)[0] == 201

    status, body = _submit(test_client, stream, "sell", 100, units=7)
    assert (status, body["details"]) == (
        400,
        "Cannot sell more units than currently owned",
    )

    assert _stored(stream) == [
        ("ETFBought", _data(totalValue=1000, balance=1000, units=10, averagePrice=100)),
        ("ETFPriced", _data(balance=1200, pricePerUnit=120)),
        ("ETFSold", _data(totalValue=480, balance=720, units=-4, averagePrice=120)),
    ]


@pytest.mark.parametrize(
    "type, subtype, event_type, total_value, units, details",
    [
        (
            "stocks",
            "ETF",
            "buy",
            100,
            None,
            "Missing required fields for buy/sell event",
        ),
        (
            "stocks",
            "ETF",
            "sell",
            100,
            None,
            "Missing required fields for buy/sell event",
        ),
        ("stocks", "ETF", "buy", 100, 0, "Units must be greater than zero"),
        ("stocks", "ETF", "sell", 0, 1, "Total value must be greater than zero"),
        (
            "stocks",
            "ETF",
            "sell",
            100,
            1,
            "Cannot sell more units than currently owned",
        ),
        ("stocks", "ETF", "gift", 100, 1, "Invalid event type: gift"),
        (
            "investment",
            "deposit",
            "buy",
            100,
            1,
            "Unsupported investment subtype: deposit",
        ),
        (
            "account",
            "savings",
            "buy",
            100,
            1,
            "Invalid stream type: account. Must be investments or stocks",
        ),
    ],
)
def test_form_refusals(
    test_client, type, subtype, event_type, total_value, units, details
):
    stream = _stream(type, subtype, "Refusing", "IKE")
    es.create([stream])

    status, body = _submit(test_client, stream, event_type, total_value, units)

    assert (status, body["result"], body["details"]) == (400, "Failure", details)
    assert _stored(stream) == []


@pytest.mark.parametrize(
    "price_per_unit, details",
    [
        (None, "Missing required fields for price update event"),
        (0, "Price per unit must be greater than zero"),
        (10, "Cannot update price without owned units"),
    ],
)
def test_form_price_update_refusals(test_client, price_per_unit, details):
    stream = _stream("stocks", "ETF", "Refusing", "IKE")
    es.create([stream])

    status, body = _submit(
        test_client, stream, "price_update", price_per_unit=price_per_unit
    )

    assert (status, body["result"], body["details"]) == (400, "Failure", details)
    assert _stored(stream) == []


def test_blank_numbers_that_no_view_reads_do_not_stop_the_views():
    # the Streams page stores a field left empty as ""
    etf = _stream("stocks", "ETF", "ETF", "IKE")
    closed = _stream("stocks", "ETF", "Closed", "IKE", active=False)
    es.create([etf, closed])
    es.store(
        [
            *_events(
                etf,
                (
                    datetime(2024, 1, 10),
                    "ETFBought",
                    {"totalValue": "1000", "balance": "1000", "units": "10"},
                ),
                (
                    datetime(2024, 2, 10),
                    "ETFPriced",
                    {"balance": "1500", "units": "", "averagePrice": ""},
                ),
            ),
            *_events(
                closed,
                (
                    datetime(2024, 1, 10),
                    "ETFBought",
                    {"totalValue": "", "balance": "70", "units": ""},
                ),
            ),
        ]
    )

    assert _updated_view(views.investment_deposited_vs_value_key) == [
        {"type": "Etf", "deposited": 1000, "value": 1500}
    ]


def test_a_form_sale_after_a_price_rise_shows_in_deposited_vs_value(test_client):
    stream = _stream("stocks", "ETF", "ETF", "IKE")
    es.create([stream])

    assert _submit(test_client, stream, "buy", 10_000, units=10)[0] == 201
    assert _submit(test_client, stream, "price_update", price_per_unit=2000)[0] == 201
    assert _submit(test_client, stream, "sell", 10_000, units=5)[0] == 201

    assert _updated_view(views.investment_deposited_vs_value_key) == [
        {"type": "Etf", "deposited": 0, "value": 10_000}
    ]


def test_history_follows_event_versions():
    etf = _stream("stocks", "ETF", "ETF", "IKE")
    es.create([etf])
    es.store(
        _events(
            etf,
            (
                datetime(2024, 2, 10),
                "ETFBought",
                {"totalValue": 1000, "balance": 1000, "units": 10},
            ),
            (
                datetime(2024, 2, 10),
                "ETFSold",
                {"totalValue": 600, "balance": 500, "units": 5},
            ),
        )
    )
    # a stream stored before dates were checked (docs/adr/0002): the sale is dated before the purchase it follows
    db.execute(
        "UPDATE events SET occured_at = %s WHERE stream_id = %s AND version = 2;",
        (datetime(2024, 1, 10), str(etf.id)),
    )

    history = _updated_view(views.investment_deposited_vs_value_history_key)

    assert history["dates"] == ["2024-01", "2024-02"]
    assert history["types"]["Etf"] == _series([400, 400], [500, 500])


def test_transaction_list_names_an_unknown_event_type(test_client):
    etf = _stream("stocks", "ETF", "ETF", "IKE")
    es.create([etf])
    es.store(_events(etf, (datetime(2024, 1, 10), "ETFSplit", {"units": 10})))

    response = test_client.get(f"/api/investments/transactions/{etf.id}")

    assert response.status_code == 422
    assert response.get_json()["message"] == "Unknown investment event type: 'ETFSplit'"


def test_a_failed_view_update_does_not_stop_the_listener(mocker):
    update_views = mocker.patch.object(
        views, "update_views", side_effect=[ValueError("broken event"), None]
    )
    notification = SimpleNamespace(channel="events_added", payload="2024-01-01")

    handle_notification(notification)
    handle_notification(notification)

    assert update_views.call_count == 2
