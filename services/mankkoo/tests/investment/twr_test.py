"""Time-weighted return overall and per wallet, as the Investments page reads it (#120)."""

from datetime import datetime

import pytest

import mankkoo.data_for_test as td
import mankkoo.event_store as es


def _events(stream, *entries):
    return [
        es.Event(stream.type, stream.id, event_type, data, occured_at, version)
        for version, (occured_at, event_type, data) in enumerate(entries, start=1)
    ]


def _bought(month, day, total, units):
    return (
        datetime(2024, month, day),
        "ETFBought",
        {"totalValue": total, "units": units},
    )


def _priced(month, day, total):
    return (datetime(2024, month, day), "ETFPriced", {"balance": total})


def _sold(month, day, total, units):
    return (
        datetime(2024, month, day),
        "ETFSold",
        {"totalValue": total, "units": -units},
    )


@pytest.fixture
def wallets(test_client):
    """Wallet Mixed with an investment and one excluded from Wealth, and wallet Other with one."""
    grown = td.any_stream("stocks", "ETF", "Grown ETF", wallet="Mixed")
    excluded = td.any_stream(
        "stocks", "ETF", "Excluded ETF", wallet="Mixed", include_in_wealth=False
    )
    other = td.any_stream("stocks", "ETF", "Other ETF", wallet="Other")
    es.create([grown, excluded, other])
    es.store(
        [
            # 1000 -> 1100 (+10%), then 1210 (+10%)
            *_events(
                grown,
                _bought(1, 10, 1000, 10),
                _priced(2, 20, 1100),
                _priced(4, 10, 1210),
            ),
            # 100 bought while the first is worth 1100, then it doubles
            *_events(excluded, _bought(3, 1, 100, 1), _priced(4, 10, 200)),
            # 50 -> 55 (+10%)
            *_events(other, _bought(1, 10, 50, 5), _priced(2, 25, 55)),
        ]
    )
    return test_client


def test_a_wallet_return_covers_every_investment_in_it_including_ones_excluded_from_wealth(
    wallets,
):
    twr = wallets.get("/api/investments/twr").get_json()["wallets"]

    # 1000 -> 1100 (x1.1) alone; the excluded one joins, 1200 -> 1410 (x1.175)
    assert twr["Mixed"] == 0.2925
    assert twr["Other"] == 0.1


def test_the_overall_return_leaves_out_investments_excluded_from_wealth(wallets):
    overall = wallets.get("/api/investments/twr").get_json()["overall"]

    # grown and other only: 1000, then 50 joins at once, and the pair ends at 1265 from 1050
    assert overall == 0.2048


def test_the_return_of_a_closed_investment_still_counts(test_client):
    closed = td.any_stream("stocks", "ETF", "Closed ETF", wallet="Done", active=False)
    es.create([closed])
    es.store(
        _events(
            closed,
            _bought(1, 10, 1000, 10),
            _priced(2, 20, 1100),
            _sold(3, 5, 1100, 10),
        )
    )

    body = test_client.get("/api/investments/twr").get_json()

    assert body == {"overall": 0.1, "wallets": {"Done": 0.1}}


def test_the_return_is_missing_for_a_wallet_that_never_held_anything(test_client):
    empty = td.any_stream("stocks", "ETF", "Empty ETF", wallet="Nothing")
    es.create([empty])

    body = test_client.get("/api/investments/twr").get_json()

    assert body == {"overall": None, "wallets": {"Nothing": None}}
