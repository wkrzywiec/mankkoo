"""The rules for investment figures. No database access: callers pass events in version order.

Two operations: `history` gives an investment's figures after each of its events,
`record` turns a new action into the event to store, or the reason for refusing it.

Each figure reads stored fields only when asked for, so an unreadable field
affects only the figures that depend on it.
Some rules here are known to be wrong and are kept on purpose until #112.
Money is added as Decimal, units as float, matching how each was always calculated.
"""

from dataclasses import dataclass
from decimal import Decimal
from itertools import islice
from typing import Any, Protocol, Sequence

# event types whose money counts towards Deposited, whatever the sign stored with it
_MONEY_MOVING_SUFFIXES = ("Bought", "Sold", "Matured")

# subtypes the investment form can record
_EVENT_TYPES = {
    "ETF": {"buy": "ETFBought", "sell": "ETFSold", "price_update": "ETFPriced"},
    "treasury_bonds": {
        "buy": "TreasuryBondsBought",
        "sell": "TreasuryBondsMatured",
        "price_update": "TreasuryBondsPriced",
    },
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
    def units(self) -> float:
        units = 0.0
        for event in islice(self.events, self.index + 1):
            units = _units_after(units, event)
        return units

    @property
    def deposited(self) -> Decimal:
        deposited = Decimal(0)
        for event in islice(self.events, self.index + 1):
            if event.event_type.endswith(_MONEY_MOVING_SUFFIXES):
                deposited += _number(event.data.get("totalValue")) or 0
        return deposited

    @property
    def current_value(self) -> Decimal | None:
        """The value saved with the event, if it has one."""
        return _number(self.event.data.get("balance"))

    @property
    def profit(self) -> Decimal | None:
        value = self.current_value
        return None if value is None else value - self.deposited

    @property
    def quantity(self) -> Decimal | None:
        """Units (weight for gold) named by this event."""
        return self.__first_of("units", "weight")

    @property
    def unit_price(self) -> Decimal | None:
        if self.stream_type == "account":
            return self.__first_of("amount")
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
        for key in keys:
            value = _number(self.event.data.get(key))
            if value is not None:
                return value
        return None


@dataclass(frozen=True)
class NewEvent:
    event_type: str
    data: dict


@dataclass(frozen=True)
class Refusal:
    reason: str


def history(stream_type: str, events: Sequence[RecordedEvent]) -> list[Position]:
    return [Position(stream_type, events, index) for index in range(len(events))]


def record(
    subtype: str,
    event_history: Sequence[RecordedEvent],
    action: str,
    units: float | None,
    total_value: float | None,
    comment: str = "",
) -> NewEvent | Refusal:
    """`action` is 'buy', 'sell' or 'price_update'."""
    event_types = _EVENT_TYPES.get(subtype)
    if event_types is None:
        return Refusal(f"Unsupported investment subtype: {subtype}")

    units_held = 0.0
    value = 0.0
    for event in event_history:
        units_held = _units_after(units_held, event)
        saved_value = _number(event.data.get("balance"))
        if saved_value is not None:
            value = float(saved_value)

    data: dict[str, Any]
    if action in ("buy", "sell"):
        if units is None or total_value is None:
            return Refusal("Missing required fields for buy/sell event")
        if units <= 0:
            return Refusal("Units must be greater than zero")
        if total_value <= 0:
            return Refusal("Total value must be greater than zero")
        if action == "sell" and units > units_held:
            return Refusal("Cannot sell more units than currently owned")

        direction = 1 if action == "buy" else -1
        price_key = "averagePrice" if subtype == "ETF" else "pricePerUnit"
        data = {
            "totalValue": total_value,
            "balance": value + direction * total_value,
            "units": direction * units,
            price_key: total_value / units,
        }
    elif action == "price_update":
        if total_value is None:
            return Refusal("Missing required fields for price update event")
        if total_value <= 0:
            return Refusal("Total value must be greater than zero")
        if units_held <= 0:
            return Refusal("Cannot update price without owned units")

        data = {"balance": total_value, "pricePerUnit": total_value / units_held}
        if subtype == "treasury_bonds":
            data["units"] = units_held
    else:
        return Refusal(f"Invalid event type: {action}")

    return NewEvent(
        event_types[action], {**data, "currency": "PLN", "comment": comment}
    )


def _units_after(units_before: float, event: RecordedEvent) -> float:
    # the stored sign is trusted; gold is recorded as weight, which is not counted
    units = _number(event.data.get("units"))
    return units_before if units is None else units_before + float(units)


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
        if not cleaned:
            raise ValueError("Numeric value cannot be empty")
        float(cleaned)  # raises ValueError for text that is not a number
        return Decimal(cleaned)
    raise TypeError(f"Unsupported numeric value type: {type(value)}")
