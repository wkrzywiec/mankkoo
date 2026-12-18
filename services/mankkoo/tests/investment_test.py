import uuid
from datetime import datetime

import mankkoo.event_store as es
from mankkoo.investment import investment


def test_create_etf_bought_event_updates_balance():
    stream = es.Stream(
        id=uuid.uuid4(),
        type="stocks",
        subtype="ETF",
        name="Test ETF",
        bank="Broker X",
        active=True,
        version=0,
        metadata={},
        labels={"wallet": "Personal"},
    )
    es.create([stream])

    payload, status = investment.create_investment_event_entry(
        {
            "streamId": str(stream.id),
            "eventType": "buy",
            "occuredAt": "2026-02-15",
            "units": 10.0,
            "totalValue": 1000.0,
            "comment": "initial",
        }
    )

    assert status == 201
    assert payload["result"] == "Success"
    events = es.load(stream.id)
    assert events[0].event_type == "ETFBought"
    assert events[0].data["balance"] == 1000.0
    assert events[0].data["averagePrice"] == 100.0
    assert events[0].data["comment"] == "initial"


def test_create_etf_sold_event_stores_negative_units():
    stream = es.Stream(
        id=uuid.uuid4(),
        type="stocks",
        subtype="ETF",
        name="Test ETF",
        bank="Broker X",
        active=True,
        version=0,
        metadata={},
        labels={"wallet": "Personal"},
    )
    es.create([stream])

    es.store(
        [
            es.Event(
                stream_type="stocks",
                stream_id=stream.id,
                event_type="ETFBought",
                data={
                    "totalValue": 1200.0,
                    "balance": 1200.0,
                    "units": 12.0,
                    "averagePrice": 100.0,
                    "currency": "PLN",
                    "comment": "initial",
                },
                occured_at=datetime(2026, 2, 1),
                version=1,
            )
        ]
    )

    payload, status = investment.create_investment_event_entry(
        {
            "streamId": str(stream.id),
            "eventType": "sell",
            "occuredAt": "2026-02-20",
            "units": 4.0,
            "totalValue": 400.0,
        }
    )

    assert status == 201
    assert payload["result"] == "Success"
    events = es.load(stream.id)
    assert events[1].event_type == "ETFSold"
    assert events[1].data["units"] == -4.0
    assert events[1].data["balance"] == 800.0


def test_create_etf_priced_event_sets_price_per_unit():
    stream = es.Stream(
        id=uuid.uuid4(),
        type="stocks",
        subtype="ETF",
        name="Test ETF",
        bank="Broker X",
        active=True,
        version=0,
        metadata={},
        labels={"wallet": "Personal"},
    )
    es.create([stream])

    es.store(
        [
            es.Event(
                stream_type="stocks",
                stream_id=stream.id,
                event_type="ETFBought",
                data={
                    "totalValue": 1000.0,
                    "balance": 1000.0,
                    "units": 10.0,
                    "averagePrice": 100.0,
                    "currency": "PLN",
                    "comment": "initial",
                },
                occured_at=datetime(2026, 2, 1),
                version=1,
            )
        ]
    )

    payload, status = investment.create_investment_event_entry(
        {
            "streamId": str(stream.id),
            "eventType": "price_update",
            "occuredAt": "2026-02-22",
            "totalValue": 1500.0,
        }
    )

    assert status == 201
    assert payload["result"] == "Success"
    events = es.load(stream.id)
    assert events[1].event_type == "ETFPriced"
    assert events[1].data["pricePerUnit"] == 150.0
    assert events[1].data["balance"] == 1500.0


def test_create_treasury_bonds_bought_event_updates_balance():
    stream = es.Stream(
        id=uuid.uuid4(),
        type="investment",
        subtype="treasury_bonds",
        name="10-year Bonds",
        bank="Bank 1",
        active=True,
        version=0,
        metadata={},
        labels={"wallet": "Personal"},
    )
    es.create([stream])

    payload, status = investment.create_investment_event_entry(
        {
            "streamId": str(stream.id),
            "eventType": "buy",
            "occuredAt": "2026-02-10",
            "units": 5.0,
            "totalValue": 500.0,
            "comment": "purchase",
        }
    )

    assert status == 201
    assert payload["result"] == "Success"
    events = es.load(stream.id)
    assert events[0].event_type == "TreasuryBondsBought"
    assert events[0].data["balance"] == 500.0
    assert events[0].data["pricePerUnit"] == 100.0


def test_create_treasury_bonds_matured_event_stores_negative_units():
    stream = es.Stream(
        id=uuid.uuid4(),
        type="investment",
        subtype="treasury_bonds",
        name="10-year Bonds",
        bank="Bank 1",
        active=True,
        version=0,
        metadata={},
        labels={"wallet": "Personal"},
    )
    es.create([stream])

    es.store(
        [
            es.Event(
                stream_type="investment",
                stream_id=stream.id,
                event_type="TreasuryBondsBought",
                data={
                    "totalValue": 1000.0,
                    "balance": 1000.0,
                    "units": 10.0,
                    "pricePerUnit": 100.0,
                    "currency": "PLN",
                    "comment": "initial",
                },
                occured_at=datetime(2026, 2, 1),
                version=1,
            )
        ]
    )

    payload, status = investment.create_investment_event_entry(
        {
            "streamId": str(stream.id),
            "eventType": "sell",
            "occuredAt": "2026-02-20",
            "units": 4.0,
            "totalValue": 400.0,
        }
    )

    assert status == 201
    assert payload["result"] == "Success"
    events = es.load(stream.id)
    assert events[1].event_type == "TreasuryBondsMatured"
    assert events[1].data["units"] == -4.0
    assert events[1].data["balance"] == 600.0


def test_create_treasury_bonds_priced_event_sets_price_per_unit():
    stream = es.Stream(
        id=uuid.uuid4(),
        type="investment",
        subtype="treasury_bonds",
        name="10-year Bonds",
        bank="Bank 1",
        active=True,
        version=0,
        metadata={},
        labels={"wallet": "Personal"},
    )
    es.create([stream])

    es.store(
        [
            es.Event(
                stream_type="investment",
                stream_id=stream.id,
                event_type="TreasuryBondsBought",
                data={
                    "totalValue": 1000.0,
                    "balance": 1000.0,
                    "units": 10.0,
                    "pricePerUnit": 100.0,
                    "currency": "PLN",
                    "comment": "initial",
                },
                occured_at=datetime(2026, 2, 1),
                version=1,
            )
        ]
    )

    payload, status = investment.create_investment_event_entry(
        {
            "streamId": str(stream.id),
            "eventType": "price_update",
            "occuredAt": "2026-02-25",
            "totalValue": 1500.0,
        }
    )

    assert status == 201
    assert payload["result"] == "Success"
    events = es.load(stream.id)
    assert events[1].event_type == "TreasuryBondsPriced"
    assert events[1].data["pricePerUnit"] == 150.0
    assert events[1].data["balance"] == 1500.0


def test_investment_event_dated_before_the_latest_event_is_refused_with_its_date():
    stream = es.Stream(
        id=uuid.uuid4(),
        type="stocks",
        subtype="ETF",
        name="Test ETF",
        bank="Broker X",
        active=True,
        version=0,
        metadata={},
        labels={"wallet": "Personal"},
    )
    es.create([stream])
    __buy(stream, "2026-02-15")

    payload, status = __buy(stream, "2026-02-14")

    assert status == 400
    assert payload["result"] == "Failure"
    assert "2026-02-15" in payload["details"]
    assert len(es.load(stream.id)) == 1


def test_investment_event_dated_the_same_as_the_latest_event_is_stored():
    stream = es.Stream(
        id=uuid.uuid4(),
        type="stocks",
        subtype="ETF",
        name="Test ETF",
        bank="Broker X",
        active=True,
        version=0,
        metadata={},
        labels={"wallet": "Personal"},
    )
    es.create([stream])
    __buy(stream, "2026-02-15")

    payload, status = __buy(stream, "2026-02-15")

    assert status == 201
    assert len(es.load(stream.id)) == 2


def __buy(stream: es.Stream, occured_at: str):
    return investment.create_investment_event_entry(
        {
            "streamId": str(stream.id),
            "eventType": "buy",
            "occuredAt": occured_at,
            "units": 10.0,
            "totalValue": 1000.0,
        }
    )
