import json
import re
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from functools import cached_property, partial

import psycopg2.extras

import mankkoo.database as db
from mankkoo.base_logger import log
from mankkoo.investment import calculation


@dataclass(frozen=True)
class StoredEvent:
    event_type: str
    data: dict


@dataclass(frozen=True)
class DatedEvent(StoredEvent):
    month: date
    # the first date whose midnight is not before the event
    visible_from: date


@dataclass
class InvestmentStream:
    """A stream of type investment or stocks together with its events in version order."""

    id: str
    type: str
    subtype: str
    wallet: str | None
    active: bool
    in_wealth: bool
    events: list[DatedEvent] = field(default_factory=list)
    _past: dict[int, calculation.Position] = field(default_factory=dict)

    @cached_property
    def current(self) -> calculation.Position:
        """Figures after the last event. Only for a stream that has events."""
        return calculation.history(self.type, self.events)[-1]

    @cached_property
    def _visible_dates(self) -> list[date]:
        return sorted(e.visible_from for e in self.events)

    def position_on(self, day: date) -> calculation.Position | None:
        """Figures from the events that had occurred by the midnight starting `day`."""
        count = bisect_right(self._visible_dates, day)
        if count == 0:
            return None
        if count not in self._past:
            visible = [e for e in self.events if e.visible_from <= day]
            self._past[count] = calculation.history(self.type, visible)[-1]
        return self._past[count]


def load_investment_streams() -> list[InvestmentStream]:
    query = """
    SELECT
        s.id,
        s.type,
        s.subtype,
        s.labels->>'wallet',
        s.active,
        (s.labels->>'include_in_wealth' IS NULL OR s.labels->>'include_in_wealth' = 'true'),
        e.type,
        e.data,
        date_trunc('month', e.occured_at)::date,
        CASE WHEN e.occured_at <= e.occured_at::date THEN e.occured_at::date ELSE e.occured_at::date + 1 END
    FROM streams s
    LEFT JOIN events e ON e.stream_id = s.id
    WHERE s.type IN ('investment', 'stocks')
    ORDER BY s.id, e.version;
    """

    streams: dict[str, InvestmentStream] = {}
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            __read_json_numbers_exactly(cur)
            cur.execute(query)
            for row in cur.fetchall():
                stream = streams.setdefault(row[0], InvestmentStream(*row[:6]))
                if row[6] is not None:
                    stream.events.append(DatedEvent(*row[6:]))
    return list(streams.values())


def __read_json_numbers_exactly(cursor) -> None:
    psycopg2.extras.register_default_jsonb(
        cursor, loads=partial(json.loads, parse_float=Decimal)
    )


def load_wallets() -> list[str]:
    log.info("Loading wallets...")
    query = """
    SELECT DISTINCT labels->>'wallet' AS wallet
    FROM streams
    WHERE labels ? 'wallet' AND labels->>'wallet' IS NOT NULL AND labels->>'wallet' != ''
    ORDER BY wallet;
    """
    result = []
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()
            for row in rows:
                result.append(row[0])
    return result


def load_investments(active: bool, wallet: str) -> list[dict]:
    conditions = []
    # Only allow investment, stocks, or account (savings)
    conditions.append(
        "(s.type IN ('investment', 'stocks') OR (s.type = 'account' AND s.subtype = 'savings'))"
    )

    if active is not None:
        conditions.append(f"(active = {active})")
    if wallet:
        conditions.append(f"s.labels->>'wallet' = '{wallet}'")

    where_clause = ""
    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    # only account balances are read here; investment values come from their events
    query = f"""
    SELECT s.id,
        name,
        s.type AS investment_type,
        subtype,
        (e.data->>'balance')::numeric AS balance
    FROM streams s
    LEFT JOIN events e ON e.stream_id = s.id AND e.version = s.version AND s.type = 'account'
    {where_clause};
    """

    current_values = {
        stream.id: stream.current.current_value
        for stream in load_investment_streams()
        if stream.events
    }

    result = []
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            for row in cur.fetchall():
                balance = row[4] if row[2] == "account" else current_values.get(row[0])
                result.append(
                    {
                        "id": str(row[0]),
                        "name": row[1],
                        "investmentType": row[2],
                        "subtype": row[3],
                        "balance": float(balance or 0),
                    }
                )
    return sorted(result, key=lambda investment: investment["balance"], reverse=True)


def load_investment_transactions(investment_id: str) -> list[dict]:
    query = """
        SELECT
            e.occured_at::date,
            e.type,
            e.data,
            e.data->>'comment',
            s.type
        FROM events e
        JOIN streams s ON e.stream_id = s.id
        WHERE e.stream_id = %s
        ORDER BY e.version;
    """

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            __read_json_numbers_exactly(cur)
            cur.execute(query, (investment_id,))
            rows = cur.fetchall()

    if not rows:
        return []

    events = [StoredEvent(row[1], row[2]) for row in rows]
    positions = calculation.history(rows[0][4], events)

    result = [
        {
            "occuredAt": row[0],
            "eventType": __camel_to_words(row[1]) if row[1] else None,
            "unitsCount": __as_float(position.quantity),
            "pricePerUnit": __as_float(position.unit_price),
            "totalValue": __as_float(position.money),
            "balance": __as_float(position.current_value),
            "comment": row[3],
        }
        for row, position in zip(rows, positions)
    ]
    return result[::-1]


def __as_float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def __camel_to_words(name):
    # If there are multiple consecutive capitals, only split before the last capital
    # e.g. ETFBought -> ETF Bought, USDDeposit -> USD Deposit
    match = re.match(r"([A-Z]+)([A-Z][a-z].*)", name)
    if match:
        return f"{match.group(1)} {match.group(2)}"
    # Otherwise, split before each capital except the first
    return re.sub(r"(?<!^)(?=[A-Z])", " ", name)
