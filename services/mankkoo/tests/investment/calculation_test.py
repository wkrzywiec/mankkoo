"""The investment calculation module, tested without a database."""

from dataclasses import dataclass
from decimal import Decimal

import pytest

from mankkoo.investment import calculation
from mankkoo.investment.calculation import NewEvent, Refusal


@pytest.fixture(autouse=True)
def setup_data():
    """Replaces the database cleaning of conftest.py."""


@pytest.fixture(scope="session", autouse=True)
def setup():
    """Replaces the PostgreSQL container of conftest.py, so that this file runs alone without Docker."""


@dataclass
class Recorded:
    event_type: str
    data: dict


def bought(total, balance, units, **other):
    return Recorded(
        "ETFBought", {"totalValue": total, "balance": balance, "units": units, **other}
    )


def priced(balance, **other):
    return Recorded("ETFPriced", {"balance": balance, **other})


def figures(positions):
    return [(p.units, p.deposited, p.current_value, p.profit) for p in positions]


def test_history_gives_figures_after_each_event():
    events = [
        bought(1000, 1000, 10),
        priced(1500),
        Recorded("ETFSold", {"totalValue": 600, "balance": 900, "units": -4}),
    ]

    assert figures(calculation.history("stocks", events)) == [
        (10, 1000, 1000, 0),
        (10, 1000, 1500, 500),
        # today a sale stored with a positive total adds to Deposited
        (6, 1600, 900, -700),
    ]


def test_deposited_takes_the_stored_sign_of_purchases_sales_and_maturities_only():
    events = [
        Recorded("TreasuryBondsBought", {"totalValue": 500}),
        Recorded("TreasuryBondsMatured", {"totalValue": -200}),
        Recorded("GoldSold", {"totalValue": 50}),
        Recorded("GoldPriced", {"totalValue": 999}),
        Recorded("SomethingElse", {"totalValue": 999}),
    ]

    assert [p.deposited for p in calculation.history("investment", events)] == [
        500,
        300,
        350,
        350,
        350,
    ]


def test_money_is_added_exactly():
    events = [bought(0.1, 0.1, 1), bought(0.2, 0.3, 1)]

    assert calculation.history("stocks", events)[-1].deposited == Decimal("0.3")


def test_event_without_a_saved_balance_has_no_current_value_and_no_profit():
    events = [bought(100, 100, 1), Recorded("ETFSold", {"totalValue": 10})]

    last = calculation.history("stocks", events)[-1]

    assert (last.current_value, last.profit) == (None, None)


def test_numbers_stored_as_text_are_read():
    events = [bought("1 234,56", "1 234,56", "12,3456")]

    assert figures(calculation.history("stocks", events)) == [
        (12.3456, Decimal("1234.56"), Decimal("1234.56"), 0)
    ]


@pytest.mark.parametrize(
    "stream_type, data, quantity, unit_price, money",
    [
        (
            "investment",
            {"units": 5, "pricePerUnit": 100, "totalValue": 500},
            5,
            100,
            500,
        ),
        (
            "investment",
            {"weight": 31.1, "unitPrice": 300, "totalValue": 9330},
            Decimal("31.1"),
            300,
            9330,
        ),
        (
            "stocks",
            {"units": 5, "averagePrice": 100, "pricePerUnit": 7, "totalValue": 500},
            5,
            100,
            500,
        ),
        ("stocks", {"pricePerUnit": 150}, None, None, None),
        ("account", {"amount": 40, "totalValue": 1}, None, 40, 40),
    ],
)
def test_an_event_shows_its_own_quantity_price_and_money(
    stream_type, data, quantity, unit_price, money
):
    [position] = calculation.history(stream_type, [Recorded("Anything", data)])

    assert (position.quantity, position.unit_price, position.money) == (
        quantity,
        unit_price,
        money,
    )


def record(action, units=None, total_value=None, events=(), subtype="ETF", comment=""):
    return calculation.record(
        subtype, list(events), action, units, total_value, comment
    )


def new_event(event_type, **data):
    return NewEvent(event_type, {**data, "currency": "PLN", "comment": ""})


HELD = [bought(1000, 1000, 10)]


@pytest.mark.parametrize(
    "subtype, action, units, total_value, expected",
    [
        (
            "ETF",
            "buy",
            5,
            600,
            new_event(
                "ETFBought", totalValue=600, balance=1600, units=5, averagePrice=120
            ),
        ),
        (
            "ETF",
            "sell",
            4,
            480,
            new_event(
                "ETFSold", totalValue=480, balance=520, units=-4, averagePrice=120
            ),
        ),
        (
            "ETF",
            "price_update",
            None,
            1200,
            new_event("ETFPriced", balance=1200, pricePerUnit=120),
        ),
        (
            "treasury_bonds",
            "buy",
            5,
            600,
            new_event(
                "TreasuryBondsBought",
                totalValue=600,
                balance=1600,
                units=5,
                pricePerUnit=120,
            ),
        ),
        (
            "treasury_bonds",
            "sell",
            4,
            480,
            new_event(
                "TreasuryBondsMatured",
                totalValue=480,
                balance=520,
                units=-4,
                pricePerUnit=120,
            ),
        ),
        # today a bond price update stores the units held, which are then counted again
        (
            "treasury_bonds",
            "price_update",
            None,
            1200,
            new_event("TreasuryBondsPriced", balance=1200, units=10, pricePerUnit=120),
        ),
    ],
)
def test_record_returns_the_event_to_store(
    subtype, action, units, total_value, expected
):
    assert record(action, units, total_value, HELD, subtype) == expected


def test_record_keeps_the_comment():
    assert record("buy", 1, 10, comment="monthly").data["comment"] == "monthly"


def test_record_carries_the_last_saved_balance_over_events_without_one():
    events = [bought(1000, 1000, 10), Recorded("ETFSplit", {"units": 10})]

    assert record("sell", 20, 300, events).data["balance"] == 700


@pytest.mark.parametrize(
    "subtype, action, units, total_value, reason",
    [
        ("gold", "buy", 1, 1, "Unsupported investment subtype: gold"),
        ("ETF", "gift", 1, 1, "Invalid event type: gift"),
        ("ETF", "buy", None, 1, "Missing required fields for buy/sell event"),
        ("ETF", "sell", 1, None, "Missing required fields for buy/sell event"),
        ("ETF", "buy", 0, 1, "Units must be greater than zero"),
        ("ETF", "sell", 1, 0, "Total value must be greater than zero"),
        ("ETF", "sell", 11, 1, "Cannot sell more units than currently owned"),
        (
            "ETF",
            "price_update",
            None,
            None,
            "Missing required fields for price update event",
        ),
        ("ETF", "price_update", None, -1, "Total value must be greater than zero"),
    ],
)
def test_record_gives_the_reason_for_refusing(
    subtype, action, units, total_value, reason
):
    assert record(action, units, total_value, HELD, subtype) == Refusal(reason)


def test_price_update_is_refused_when_nothing_is_held():
    assert record("price_update", total_value=100) == Refusal(
        "Cannot update price without owned units"
    )


def test_a_figure_reads_only_the_stored_fields_it_needs():
    events = [Recorded("ETFBought", {"totalValue": "", "units": "", "balance": 5})]

    [position] = calculation.history("stocks", events)

    assert position.current_value == 5
