"""The investment calculation module, tested without a database."""

from dataclasses import dataclass
from datetime import date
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
        # the saved balance of the sale is not trusted
        (6, 400, 900, 500),
    ]


@pytest.mark.parametrize("sign", [1, -1])
def test_the_event_type_decides_the_direction_and_stored_signs_are_ignored(sign):
    events = [
        Recorded("TreasuryBondsBought", {"totalValue": sign * 500, "units": sign * 5}),
        Recorded("TreasuryBondsMatured", {"totalValue": sign * 200, "units": sign * 2}),
    ]

    last = calculation.history("investment", events)[-1]

    assert (last.units, last.deposited, last.current_value) == (3, 300, 300)


def test_money_is_added_exactly():
    events = [bought(0.1, 0.1, 1), bought(0.2, 0.3, 1)]

    assert calculation.history("stocks", events)[-1].deposited == Decimal("0.3")


def test_figures_do_not_depend_on_saved_balances():
    events = [
        Recorded("ETFBought", {"totalValue": 100, "units": 1, "balance": 999}),
        Recorded("ETFSold", {"totalValue": 10, "units": 1}),
    ]

    last = calculation.history("stocks", events)[-1]

    assert (last.current_value, last.profit, last.saved_value) == (0, -90, None)


def test_numbers_stored_as_text_are_read():
    events = [bought("1 234,56", "1 234,56", "12,3456")]

    assert figures(calculation.history("stocks", events)) == [
        (Decimal("12.3456"), Decimal("1234.56"), Decimal("1234.56"), 0)
    ]


@pytest.mark.parametrize(
    "stream_type, event_type, data, quantity, unit_price, money",
    [
        (
            "investment",
            "TreasuryBondsBought",
            {"units": 5, "pricePerUnit": 100, "totalValue": 500},
            5,
            100,
            500,
        ),
        (
            "investment",
            "GoldBought",
            {"weight": 31.1, "unitPrice": 300, "totalValue": 9330},
            Decimal("31.1"),
            300,
            9330,
        ),
        (
            "stocks",
            "ETFBought",
            {"units": 5, "averagePrice": 100, "pricePerUnit": 7, "totalValue": 500},
            5,
            100,
            500,
        ),
        ("stocks", "ETFBought", {"pricePerUnit": 150}, None, None, None),
        ("account", "MoneyDeposited", {"amount": 40, "totalValue": 1}, None, 40, 40),
    ],
)
def test_an_event_shows_its_own_quantity_price_and_money(
    stream_type, event_type, data, quantity, unit_price, money
):
    [position] = calculation.history(stream_type, [Recorded(event_type, data)])

    assert (position.quantity, position.unit_price, position.money) == (
        quantity,
        unit_price,
        money,
    )


def record(
    action,
    units=None,
    total_value=None,
    events=(),
    subtype="ETF",
    comment="",
    **details,
):
    return calculation.record(
        subtype, list(events), action, units, total_value, comment, **details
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
                "ETFSold", totalValue=480, balance=600, units=-4, averagePrice=120
            ),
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
                balance=600,
                units=-4,
                pricePerUnit=120,
            ),
        ),
    ],
)
def test_record_returns_the_event_to_store(
    subtype, action, units, total_value, expected
):
    assert record(action, units, total_value, HELD, subtype) == expected


@pytest.mark.parametrize(
    "subtype, expected",
    [
        ("ETF", new_event("ETFPriced", balance=1200, pricePerUnit=120)),
        # the units held are saved with a bond price update and not counted again
        (
            "treasury_bonds",
            new_event("TreasuryBondsPriced", balance=1200, units=10, pricePerUnit=120),
        ),
    ],
)
def test_a_price_update_is_a_price_per_unit_and_the_value_is_worked_out(
    subtype, expected
):
    outcome = record("price_update", events=HELD, subtype=subtype, price_per_unit=120)

    assert outcome == expected


GOLD_HELD = [Recorded("GoldBought", {"totalValue": 3000, "weight": 10})]


def test_a_gold_purchase_saves_the_weight_held_afterwards_and_who_it_came_from():
    outcome = record(
        "buy",
        5,
        1750,
        GOLD_HELD,
        "gold",
        counterparty="Mint",
        gold_source="1oz coin",
    )

    assert outcome == new_event(
        "GoldBought",
        totalValue=1750,
        balance=4750,
        weight=5,
        totalWeight=15,
        unitPrice=350,
        seller="Mint",
        goldSource="1oz coin",
    )


def test_a_gold_sale_saves_the_weight_left_and_who_bought_it():
    outcome = record("sell", 4, 1400, GOLD_HELD, "gold", counterparty="Dealer")

    assert outcome == new_event(
        "GoldSold",
        totalValue=1400,
        balance=1800,
        weight=4,
        totalWeight=6,
        unitPrice=350,
        buyer="Dealer",
        goldSource="",
    )


def test_a_gold_price_update_is_a_price_per_unit_of_weight():
    outcome = record(
        "price_update", events=GOLD_HELD, subtype="gold", price_per_unit=320
    )

    assert outcome == new_event(
        "GoldPriced", balance=3200, totalWeight=10, unitPrice=320
    )


def test_the_seller_and_the_source_of_gold_are_optional():
    data = record("buy", 5, 1750, GOLD_HELD, "gold").data

    assert (data["seller"], data["goldSource"]) == ("", "")


def test_gold_cannot_be_sold_beyond_the_weight_held():
    assert record("sell", 11, 1, GOLD_HELD, "gold") == Refusal(
        "Cannot sell more units than currently owned"
    )


def test_gold_bought_and_priced_is_valued_by_weight():
    events = [
        *GOLD_HELD,
        Recorded(
            "GoldPriced",
            record(
                "price_update", events=GOLD_HELD, subtype="gold", price_per_unit=320
            ).data,
        ),
    ]

    last = calculation.history("investment", events)[-1]

    assert (last.units, last.deposited, last.current_value, last.profit) == (
        10,
        3000,
        3200,
        200,
    )


def test_record_keeps_the_comment():
    assert record("buy", 1, 10, comment="monthly").data["comment"] == "monthly"


def test_record_saves_the_current_value_calculated_from_the_history():
    # the saved balance of the earlier sale is wrong
    events = [
        bought(1000, 1000, 10),
        Recorded("ETFSold", {"totalValue": 600, "balance": 400, "units": 5}),
    ]

    assert record("buy", 1, 100, events).data["balance"] == 600


def test_record_rounds_the_value_it_saves_to_grosze():
    events = [bought(100, 100, 3)]

    assert record("sell", 1, 50, events).data["balance"] == 66.67


def test_units_bought_in_fractions_can_all_be_sold():
    events = [bought(10, 10, 0.1), bought(20, 30, 0.2)]

    assert record("sell", 0.3, 30, events).data["balance"] == 0


@pytest.mark.parametrize(
    "subtype, action, units, total_value, reason",
    [
        # term deposits and investment funds are no longer recorded
        ("deposit", "buy", 1, 1, "Unsupported investment subtype: deposit"),
        ("ETF", "gift", 1, 1, "Invalid event type: gift"),
        ("ETF", "buy", None, 1, "Missing required fields for buy/sell event"),
        ("ETF", "sell", 1, None, "Missing required fields for buy/sell event"),
        ("ETF", "buy", 0, 1, "Units must be greater than zero"),
        ("ETF", "sell", 1, 0, "Total value must be greater than zero"),
        ("ETF", "sell", 11, 1, "Cannot sell more units than currently owned"),
    ],
)
def test_record_gives_the_reason_for_refusing(
    subtype, action, units, total_value, reason
):
    assert record(action, units, total_value, HELD, subtype) == Refusal(reason)


@pytest.mark.parametrize(
    "price_per_unit, reason",
    [
        (None, "Missing required fields for price update event"),
        (0, "Price per unit must be greater than zero"),
        (-1, "Price per unit must be greater than zero"),
    ],
)
def test_price_update_is_refused_without_a_positive_price_per_unit(
    price_per_unit, reason
):
    outcome = record("price_update", events=HELD, price_per_unit=price_per_unit)

    assert outcome == Refusal(reason)


def test_price_update_is_refused_when_nothing_is_held():
    assert record("price_update", price_per_unit=10) == Refusal(
        "Cannot update price without owned units"
    )


def test_a_figure_reads_only_the_stored_fields_it_needs():
    events = [Recorded("ETFBought", {"totalValue": "?", "units": "?", "balance": 5})]

    [position] = calculation.history("stocks", events)

    assert position.saved_value == 5


def test_a_field_left_empty_counts_as_not_recorded():
    events = [
        purchase(1000, 10),
        Recorded("ETFPriced", {"balance": "", "pricePerUnit": "150", "units": ""}),
    ]

    last = calculation.history("stocks", events)[-1]

    assert (last.units, last.current_value) == (10, 1500)


def purchase(money, units, event_type="ETFBought"):
    return Recorded(event_type, {"totalValue": money, "units": units})


def sale(money, units, event_type="ETFSold"):
    return Recorded(event_type, {"totalValue": money, "units": units})


def price_per_unit(price):
    return Recorded("ETFPriced", {"pricePerUnit": price})


def last_figures(*events):
    last = calculation.history("stocks", list(events))[-1]
    return (last.deposited, last.current_value, last.profit)


def test_selling_half_after_a_price_rise_returns_the_money_put_in():
    figures_after = last_figures(
        purchase(10_000, 10), price_per_unit(2_000), sale(10_000, 5)
    )

    assert figures_after == (0, 10_000, 10_000)


def test_selling_everything_leaves_a_negative_deposited_and_keeps_the_profit():
    figures_after = last_figures(
        purchase(10_000, 10), price_per_unit(2_000), sale(20_000, 10)
    )

    assert figures_after == (-10_000, 0, 10_000)


def test_a_sale_does_not_change_the_price_of_the_units_that_remain():
    # the money received differs from what the sold half was worth
    _, current_value, _ = last_figures(purchase(10_000, 10), sale(7_500, 5))

    assert current_value == 5_000


def test_a_purchase_adds_the_money_paid_and_leaves_profit_unchanged():
    before = [purchase(10_000, 10), price_per_unit(1_200)]

    _, value_before, profit_before = last_figures(*before)
    _, value_after, profit_after = last_figures(*before, purchase(7_000, 5))

    assert (value_before, value_after) == (12_000, 19_000)
    assert profit_after == profit_before


@pytest.mark.parametrize(
    "stream_type, bought_type, priced_type, quantity_key",
    [
        ("stocks", "ETFBought", "ETFPriced", "units"),
        ("investment", "TreasuryBondsBought", "TreasuryBondsPriced", "units"),
        ("investment", "GoldBought", "GoldPriced", "weight"),
    ],
)
def test_price_updates_never_change_the_units_held(
    stream_type, bought_type, priced_type, quantity_key
):
    # the Streams page and the form save the units held with a price update
    update = Recorded(
        priced_type, {"balance": 1200, quantity_key: 10, "totalWeight": 10}
    )
    events = [
        Recorded(bought_type, {"totalValue": 1000, quantity_key: 10}),
        update,
        update,
    ]

    assert [p.units for p in calculation.history(stream_type, events)] == [10, 10, 10]


def test_a_price_update_recorded_with_a_total_keeps_it_and_derives_the_unit_price():
    events = [
        purchase(1000, 10),
        Recorded("ETFPriced", {"balance": 1500, "averagePrice": 100}),
    ]

    last = calculation.history("stocks", events)[-1]

    assert (last.current_value, last.unit_price) == (1500, 150)


@pytest.mark.parametrize("price_key", ["pricePerUnit", "unitPrice", "averagePrice"])
def test_a_price_update_without_a_total_is_a_price_per_unit(price_key):
    events = [purchase(1000, 10), Recorded("ETFPriced", {price_key: 150})]

    last = calculation.history("stocks", events)[-1]

    assert (last.current_value, last.unit_price) == (1500, 150)


@pytest.mark.parametrize("spelling", ["TermDeposit", "TermDeposite"])
def test_a_term_deposit_counts_its_starting_amount_and_ends_with_nothing(spelling):
    events = [
        Recorded(f"{spelling}Opened", {"amount": 5000, "balance": 5000}),
        Recorded(f"{spelling}Finished", {"amount": 5200, "balance": 0}),
    ]

    assert [
        (p.deposited, p.current_value, p.profit)
        for p in calculation.history("investment", events)
    ] == [(5000, 5000, 0), (-200, 0, 200)]


def test_an_investment_fund_sale_without_units_sells_everything():
    events = [
        Recorded("InvestmentFundBought", {"totalValue": 1000}),
        Recorded("InvestmentFundSold", {"totalValue": 900}),
    ]

    last = calculation.history("investment", events)[-1]

    assert (last.deposited, last.current_value, last.profit) == (100, 0, -100)


@pytest.mark.parametrize(
    "event_type",
    [
        "ETFBought",
        "ETFSold",
        "ETFPriced",
        "StockBought",
        "StockSold",
        "TreasuryBondsBought",
        "TreasuryBondsMatured",
        "TreasuryBondsPriced",
        "GoldBought",
        "GoldSold",
        "GoldPriced",
        "InvestmentFundBought",
        "InvestmentFundSold",
        "TermDepositOpened",
        "TermDepositFinished",
        "TermDepositeOpened",
        "TermDepositeFinished",
    ],
)
def test_every_event_type_the_app_has_offered_is_recognised(event_type):
    [position] = calculation.history("investment", [Recorded(event_type, {})])

    assert position.profit == 0


@pytest.mark.parametrize(
    "figure", ["units", "deposited", "current_value", "profit", "unit_price"]
)
def test_an_unknown_event_type_is_an_error_naming_it(figure):
    [position] = calculation.history("stocks", [Recorded("ETFSplit", {"units": 10})])

    with pytest.raises(calculation.UnknownEventType, match="'ETFSplit'"):
        getattr(position, figure)


def test_record_refuses_when_the_history_has_an_unknown_event_type():
    events = [Recorded("ETFSplit", {"units": 10})]

    assert record("buy", 1, 100, events) == Refusal(
        "Unknown investment event type: 'ETFSplit'"
    )


def test_a_sale_of_more_units_than_held_is_refused_after_repeated_price_updates():
    update = Recorded("TreasuryBondsPriced", {"balance": 1100, "units": 10})
    events = [Recorded("TreasuryBondsBought", {"totalValue": 1000, "units": 10})]

    outcome = record(
        "sell", 11, 1100, events + [update, update], subtype="treasury_bonds"
    )

    assert outcome == Refusal("Cannot sell more units than currently owned")


def _profit_of(*histories):
    last_positions = [calculation.history("stocks", events)[-1] for events in histories]
    return calculation.profit_of(last_positions)


def test_profit_of_sums_deposited_value_and_profit_of_investments():
    result = _profit_of(
        [bought(1000, 1000, 10), priced(1500)],
        [bought(500, 500, 5), priced(400)],
    )

    assert (result.deposited, result.value, result.profit) == (1500, 1900, 400)
    assert result.percentage == Decimal("0.2667")


@pytest.mark.parametrize("money_received", [1000, 1200])
def test_profit_percentage_is_missing_when_deposited_is_zero_or_negative(
    money_received,
):
    sale = Recorded("ETFSold", {"totalValue": money_received, "units": -10})

    result = _profit_of([bought(1000, 1000, 10), sale])

    assert result.deposited == 1000 - money_received
    assert result.profit == money_received - 1000
    assert result.percentage is None


def test_profit_of_nothing_is_zero_without_a_percentage():
    result = calculation.profit_of([])

    assert (result.deposited, result.value, result.profit) == (0, 0, 0)
    assert result.percentage is None


def test_profit_of_rounds_to_grosze():
    result = _profit_of([bought("100.005", 0, 1)])

    assert result.deposited == Decimal("100.01")


def _twr(*investments):
    """Each investment is a list of (day, event); the TWR is read the way the app reads it."""
    return calculation.time_weighted_return(
        [
            [
                (date(2024, 1, day), position)
                for (day, _), position in zip(
                    events, calculation.history("stocks", [e for _, e in events])
                )
            ]
            for events in investments
        ]
    )


def _sold(total, units):
    return Recorded("ETFSold", {"totalValue": total, "units": -units})


def test_twr_is_the_growth_of_one_zloty_whatever_the_money_added_between_price_updates():
    # +20%, then 1200 more is added at the new price, then +10% on the whole 2400:
    # 1.2 * 1.1 - 1 = 32%, where Profit / Deposited would give 20%
    twr = _twr(
        [
            (1, bought(1000, 1000, 10)),
            (2, priced(1200)),
            (3, bought(1200, 2400, 10)),
            (4, priced(2640)),
        ]
    )

    assert twr == Decimal("0.32")


def test_twr_ignores_money_taken_out_between_price_updates():
    # +20%, half is sold for exactly its value, then +10% on what is left
    twr = _twr(
        [
            (1, bought(1000, 1000, 10)),
            (2, priced(1200)),
            (3, _sold(600, 5)),
            (4, priced(660)),
        ]
    )

    assert twr == Decimal("0.32")


def test_twr_counts_the_gain_of_a_sale_made_above_the_last_price():
    # the half worth 600 is sold for 700: 1000 -> 1300 over that period, then +10%
    twr = _twr(
        [
            (1, bought(1000, 1000, 10)),
            (2, priced(1200)),
            (3, _sold(700, 5)),
            (4, priced(660)),
        ]
    )

    assert twr == Decimal("0.43")


def test_twr_of_investments_read_together_weighs_each_by_what_it_held_at_the_time():
    # A grows 20% alone; B (1000) joins when A is worth 1200; A is then worth 1320
    twr = _twr(
        [(1, bought(1000, 1000, 10)), (2, priced(1200)), (4, priced(1320))],
        [(3, bought(1000, 1000, 10))],
    )

    # two pieces: 1000 -> 1200 (x1.2), then 2200 -> 2320 (x1.0545)
    assert twr == Decimal("0.2655")


def test_twr_skips_the_time_nothing_was_held():
    # +10%, everything sold, a gap, then bought again for 500 and +20%
    twr = _twr(
        [
            (1, bought(1000, 1000, 10)),
            (2, priced(1100)),
            (3, _sold(1100, 10)),
            (4, bought(500, 500, 5)),
            (5, priced(600)),
        ]
    )

    assert twr == Decimal("0.32")


def test_twr_is_missing_when_nothing_was_ever_held():
    assert _twr() is None
    assert _twr([(1, priced(100))]) is None
