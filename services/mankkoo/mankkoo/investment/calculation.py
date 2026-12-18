"""The rules for investment figures. No database access: callers pass events in version order.

Two operations: `history` gives an investment's figures after each of its events,
`record` turns a new action into the event to store, or the reason for refusing it.

The terms are those of GLOSSARY.md. Whether money and units go in or out comes from the
event type: signs stored in events are ignored, and so are the running figures saved
with them, except the total of a price update (docs/adr/0001).

Each figure reads stored fields only when asked for, so an unreadable field
affects only the figures that depend on it.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum, auto
from functools import cached_property
from itertools import islice
from typing import Any, Iterable, Protocol, Sequence


class _Kind(Enum):
    PURCHASE = auto()
    SALE = auto()
    PRICE_UPDATE = auto()


# every investment event type the app has offered or stored; any other is an error
_KINDS = {
    **dict.fromkeys(
        (
            "ETFBought",
            "StockBought",
            "TreasuryBondsBought",
            "GoldBought",
            "InvestmentFundBought",
            # a starting amount is money put in; "Deposite" is another spelling of it
            "TermDepositOpened",
            "TermDepositeOpened",
        ),
        _Kind.PURCHASE,
    ),
    **dict.fromkeys(
        (
            "ETFSold",
            "StockSold",
            "TreasuryBondsMatured",
            "GoldSold",
            "InvestmentFundSold",
            "TermDepositFinished",
            "TermDepositeFinished",
        ),
        _Kind.SALE,
    ),
    **dict.fromkeys(
        ("ETFPriced", "TreasuryBondsPriced", "GoldPriced"), _Kind.PRICE_UPDATE
    ),
}

_INVESTMENT_STREAM_TYPES = ("investment", "stocks")
_PRICE_KEYS = ("pricePerUnit", "unitPrice", "averagePrice")


@dataclass(frozen=True)
class _Recordable:
    """How the investment form records a subtype: event types and the names of the stored fields."""

    event_types: dict[str, str]
    quantity: str
    trade_price: str
    price_update_price: str
    # a sale is stored with negative units, except for gold
    sale_is_negative: bool = True
    # the units held, saved with a price update under this name
    held_on_price_update: str | None = None


# subtypes the investment form can record
_RECORDABLE = {
    "ETF": _Recordable(
        {"buy": "ETFBought", "sell": "ETFSold", "price_update": "ETFPriced"},
        quantity="units",
        trade_price="averagePrice",
        price_update_price="pricePerUnit",
    ),
    "treasury_bonds": _Recordable(
        {
            "buy": "TreasuryBondsBought",
            "sell": "TreasuryBondsMatured",
            "price_update": "TreasuryBondsPriced",
        },
        quantity="units",
        trade_price="pricePerUnit",
        price_update_price="pricePerUnit",
        held_on_price_update="units",
    ),
    "gold": _Recordable(
        {"buy": "GoldBought", "sell": "GoldSold", "price_update": "GoldPriced"},
        quantity="weight",
        trade_price="unitPrice",
        price_update_price="unitPrice",
        sale_is_negative=False,
        held_on_price_update="totalWeight",
    ),
}


class RecordedEvent(Protocol):
    @property
    def event_type(self) -> str: ...

    @property
    def data(self) -> dict: ...


@dataclass(frozen=True)
class Position:
    """An investment's figures after the event at `index`."""

    stream_type: str
    events: Sequence[RecordedEvent]
    index: int

    @property
    def event(self) -> RecordedEvent:
        return self.events[self.index]

    @property
    def units(self) -> Decimal:
        """Units (weight for gold) held."""
        units = Decimal(0)
        for event in self.__events_so_far():
            units = _units_after(units, event)
        return units

    @property
    def deposited(self) -> Decimal:
        deposited = Decimal(0)
        for event in self.__events_so_far():
            kind = _kind(event)
            if kind is _Kind.PURCHASE:
                deposited += _money(event)
            elif kind is _Kind.SALE:
                deposited -= _money(event)
        return deposited

    # cached: the day by day history asks for the same position again and again
    @cached_property
    def current_value(self) -> Decimal:
        """In whole grosze, so that totals add up the values that lists show."""
        return _to_grosze(_holding(self.__events_so_far())[1])

    @property
    def profit(self) -> Decimal:
        return self.current_value - self.deposited

    @property
    def saved_value(self) -> Decimal | None:
        """The value saved with the event, if it has one."""
        return _number(self.event.data.get("balance"))

    @property
    def listed_value(self) -> Decimal | None:
        """What a transaction list shows: Current value of an investment, else the saved balance."""
        if self.stream_type in _INVESTMENT_STREAM_TYPES:
            return self.current_value
        return self.saved_value

    @property
    def quantity(self) -> Decimal | None:
        """Units (weight for gold) named by this event."""
        return self.__first_of("units", "weight")

    @property
    def unit_price(self) -> Decimal | None:
        if self.stream_type == "account":
            return self.__first_of("amount")
        if (
            self.stream_type in _INVESTMENT_STREAM_TYPES
            and _kind(self.event) is _Kind.PRICE_UPDATE
        ):
            total, units = self.saved_value, self.units
            if total is not None and units:
                return abs(total) / units
            return self.__first_of(*_PRICE_KEYS)
        if self.stream_type == "investment":
            return self.__first_of("pricePerUnit", "unitPrice")
        return self.__first_of("averagePrice")

    @property
    def money(self) -> Decimal | None:
        """Money named by this event."""
        return self.__first_of(
            "amount" if self.stream_type == "account" else "totalValue"
        )

    def __first_of(self, *keys: str) -> Decimal | None:
        return _first_number(self.event, *keys)

    def __events_so_far(self) -> Iterable[RecordedEvent]:
        return islice(self.events, self.index + 1)


@dataclass(frozen=True)
class NewEvent:
    event_type: str
    data: dict


class UnknownEventType(ValueError):
    def __init__(self, event_type: str):
        super().__init__(f"Unknown investment event type: '{event_type}'")


@dataclass(frozen=True)
class Refusal:
    reason: str


def history(stream_type: str, events: Sequence[RecordedEvent]) -> list[Position]:
    return [Position(stream_type, events, index) for index in range(len(events))]


@dataclass(frozen=True)
class Profit:
    """Deposited, Current value and Profit of investments read together, to the grosz."""

    deposited: Decimal
    value: Decimal
    profit: Decimal
    # Profit as a share of Deposited; missing when Deposited is zero or negative
    percentage: Decimal | None


def profit_of(positions: Iterable[Position]) -> Profit:
    """The figures of the given positions added up, for one investment or a group of them."""
    positions = list(positions)
    deposited = sum((p.deposited for p in positions), Decimal(0))
    value = sum((p.current_value for p in positions), Decimal(0))
    percentage = None
    if deposited > 0:
        share = (value - deposited) / deposited
        percentage = share.quantize(Decimal("0.0001"), ROUND_HALF_UP)
    return Profit(
        deposited=_to_grosze(deposited),
        value=_to_grosze(value),
        profit=_to_grosze(value - deposited),
        percentage=percentage,
    )


def time_weighted_return(
    investments: Iterable[Sequence[tuple[date, Position]]],
) -> Decimal | None:
    """Time-weighted return of investments read together, over all of their history.

    Each investment is its positions in version order, each with the day it is dated.
    The history is cut at every purchase and sale, and the returns of the pieces are
    chained, so when money was added or taken out does not change the result. Within a
    piece the investments' Current values are added up as of the end of their latest
    event, and events of one day are taken in the order given.

    Missing when nothing was ever held, as there is no return to measure. A piece that
    starts without any value (the first purchase, or one after everything was sold) has
    no return and is skipped. Not annualised.
    """
    steps = sorted(
        (
            (day, key, position)
            for key, positions in enumerate(investments)
            for day, position in positions
        ),
        key=lambda step: step[0],
    )

    value_of: dict[int, Decimal] = {}
    total = start = Decimal(0)
    growth = Decimal(1)
    measured = False
    for _, key, position in steps:
        total += position.current_value - value_of.get(key, Decimal(0))
        value_of[key] = position.current_value
        kind = _kind(position.event)
        if kind is _Kind.PRICE_UPDATE:
            continue
        money = _money(position.event)
        # the value just before the money moved: what a purchase added is taken off,
        # what a sale paid out is put back
        before = total - money if kind is _Kind.PURCHASE else total + money
        if start > 0:
            growth *= before / start
            measured = True
        start = total
    if start > 0:
        growth *= total / start
        measured = True
    return (growth - 1).quantize(Decimal("0.0001"), ROUND_HALF_UP) if measured else None


def record(
    subtype: str,
    event_history: Sequence[RecordedEvent],
    action: str,
    units: float | None,
    total_value: float | None,
    comment: str = "",
    *,
    price_per_unit: float | None = None,
    counterparty: str = "",
    gold_source: str = "",
) -> NewEvent | Refusal:
    """`action` is 'buy', 'sell' or 'price_update'.

    A purchase or sale is entered with its units (weight for gold) and total value, a price
    update with the new price per unit: the value is worked out from the units held.
    The counterparty (seller or buyer) and the source of the gold are optional and only kept for gold.
    """
    recordable = _RECORDABLE.get(subtype)
    if recordable is None:
        return Refusal(f"Unsupported investment subtype: {subtype}")

    try:
        units_held, value = _holding(event_history)
    except UnknownEventType as error:
        return Refusal(str(error))

    event_type = recordable.event_types.get(action)
    if event_type is None:
        return Refusal(f"Invalid event type: {action}")

    data: dict[str, Any]
    if action in ("buy", "sell"):
        if units is None or total_value is None:
            return Refusal("Missing required fields for buy/sell event")
        if units <= 0:
            return Refusal("Units must be greater than zero")
        if total_value <= 0:
            return Refusal("Total value must be greater than zero")
        if action == "sell" and Decimal(str(units)) > units_held:
            return Refusal("Cannot sell more units than currently owned")

        negative = action == "sell" and recordable.sale_is_negative
        data = {
            "totalValue": total_value,
            recordable.quantity: -units if negative else units,
            recordable.trade_price: total_value / units,
        }
        value_after = _value_after(value, units_held, NewEvent(event_type, data))
        data["balance"] = float(_to_grosze(value_after))
        if subtype == "gold":
            weight_after = _units_after(units_held, NewEvent(event_type, data))
            data["totalWeight"] = float(weight_after)
            data["seller" if action == "buy" else "buyer"] = counterparty
            data["goldSource"] = gold_source
    else:
        if price_per_unit is None:
            return Refusal("Missing required fields for price update event")
        if price_per_unit <= 0:
            return Refusal("Price per unit must be greater than zero")
        if units_held <= 0:
            return Refusal("Cannot update price without owned units")

        data = {
            "balance": float(Decimal(str(price_per_unit)) * units_held),
            recordable.price_update_price: price_per_unit,
        }
        if recordable.held_on_price_update:
            data[recordable.held_on_price_update] = float(units_held)

    return NewEvent(event_type, {**data, "currency": "PLN", "comment": comment})


def _to_grosze(money: Decimal) -> Decimal:
    return money.quantize(Decimal("0.01"), ROUND_HALF_UP)


def _kind(event: RecordedEvent) -> _Kind:
    kind = _KINDS.get(event.event_type)
    if kind is None:
        raise UnknownEventType(event.event_type)
    return kind


def _holding(events: Iterable[RecordedEvent]) -> tuple[Decimal, Decimal]:
    """Units held and Current value after the events."""
    units = value = Decimal(0)
    for event in events:
        value = _value_after(value, units, event)
        units = _units_after(units, event)
    return units, value


def _units_after(units_before: Decimal, event: RecordedEvent) -> Decimal:
    kind = _kind(event)
    if kind is _Kind.PRICE_UPDATE:
        return units_before
    quantity = _first_number(event, "units", "weight")
    if kind is _Kind.PURCHASE:
        return units_before + abs(quantity or Decimal(0))
    # a sale that names no quantity sells everything
    if quantity is None:
        return Decimal(0)
    return max(units_before - abs(quantity), Decimal(0))


def _value_after(
    value_before: Decimal, units_before: Decimal, event: RecordedEvent
) -> Decimal:
    kind = _kind(event)
    if kind is _Kind.PURCHASE:
        return value_before + _money(event)
    if kind is _Kind.SALE:
        # reduced in proportion to the units sold; nothing is left without units to count
        if not units_before:
            return Decimal(0)
        return value_before * _units_after(units_before, event) / units_before

    # a total recorded with a price update wins over its price per unit
    total = _number(event.data.get("balance"))
    if total is not None:
        return abs(total)
    price = _first_number(event, *_PRICE_KEYS)
    return value_before if price is None else abs(price) * units_before


def _money(event: RecordedEvent) -> Decimal:
    """Money paid or received. Term deposits record it as `amount`."""
    return abs(_first_number(event, "totalValue", "amount") or Decimal(0))


def _first_number(event: RecordedEvent, *keys: str) -> Decimal | None:
    for key in keys:
        value = _number(event.data.get(key))
        if value is not None:
            return value
    return None


def _number(value: Any) -> Decimal | None:
    """Reads a stored number, including text such as '1 234,56' from old events."""
    if value is None or isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, str):
        cleaned = value.strip().replace(" ", "").replace(",", ".")
        if not cleaned:  # the Streams page stores a field left empty as ""
            return None
        float(cleaned)  # raises ValueError for text that is not a number
        return Decimal(cleaned)
    raise TypeError(f"Unsupported numeric value type: {type(value)}")
