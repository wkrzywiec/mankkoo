"""The rules for money going into and out of an account or retirement stream. No database access.

The event type decides whether money goes in or out, whatever sign the amount was typed with.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Iterable

_DIRECTIONS = {"MoneyDeposited": 1, "MoneyWithdrawn": -1}
_STREAM_TYPES = ("account", "retirement")


@dataclass(frozen=True)
class Refusal:
    reason: str


def is_operation(stream_type: str, event_type: str) -> bool:
    return stream_type in _STREAM_TYPES and event_type in _DIRECTIONS


def record(event_type: str, data: dict, previous_balance: float) -> dict | Refusal:
    """The data to store for a deposit or withdrawal typed by hand.

    A balance sent with it is replaced by the one that follows from the previous balance.
    """
    typed = data.get("amount")
    if typed is None or (isinstance(typed, str) and not typed.strip()):
        return Refusal("Amount is required")
    amount = __signed_amount(event_type, typed)
    if amount is None:
        return Refusal(f"Amount must be a number, but '{typed}' was provided")

    return {
        **data,
        "amount": float(amount),
        "currency": data.get("currency") or "PLN",
        "balance": float(Decimal(str(previous_balance)) + amount),
    }


@dataclass(frozen=True)
class StoredEvent:
    version: int
    event_type: str
    data: dict


@dataclass(frozen=True)
class Fix:
    version: int
    data: dict


@dataclass(frozen=True)
class Mismatch:
    """A stored balance that does not follow from the repaired one before it."""

    version: int
    expected: float
    stored: float


@dataclass(frozen=True)
class Unrepairable:
    """An event whose balance cannot be worked out, so the rest of its stream is left alone."""

    version: int
    reason: str


@dataclass(frozen=True)
class Repair:
    fixes: list[Fix]
    mismatches: list[Mismatch]
    unrepairable: list[Unrepairable]


def repair(events: Iterable[StoredEvent]) -> Repair:
    """What to store for deposits and withdrawals that have no balance, given a stream's events in version order.

    Balances already stored are never changed. The first one after a repair is compared with
    what the repaired balance leads to, and reported when they differ.
    """
    fixes: list[Fix] = []
    mismatches: list[Mismatch] = []
    balance = Decimal(0)
    repaired = False
    for event in events:
        stored = __money(event.data.get("balance"))
        if event.event_type in _DIRECTIONS and stored is None:
            data = record(event.event_type, event.data, float(balance))
            if isinstance(data, Refusal):
                return Repair(
                    fixes, mismatches, [Unrepairable(event.version, data.reason)]
                )
            fixes.append(Fix(event.version, data))
            balance = Decimal(str(data["balance"]))
            repaired = True
            continue
        if stored is not None:
            if repaired and event.event_type in _DIRECTIONS:
                moved = __signed_amount(
                    event.event_type, event.data.get("amount")
                ) or Decimal(0)
                if balance + moved != stored:
                    mismatches.append(
                        Mismatch(event.version, float(balance + moved), float(stored))
                    )
            balance = stored
            repaired = False
    return Repair(fixes, mismatches, [])


def balance_after(events: Iterable[tuple[str, Any, Any]]) -> Decimal:
    """Balance after (event type, amount, saved balance) rows given in version order.

    Deposits and withdrawals were once stored without a balance: those move it by their amount.
    """
    balance = Decimal(0)
    for event_type, amount, saved_balance in events:
        saved = __money(saved_balance)
        if saved is not None:
            balance = saved
        elif event_type in _DIRECTIONS:
            balance += __signed_amount(event_type, amount) or Decimal(0)
    return balance


def __signed_amount(event_type: str, amount: Any) -> Decimal | None:
    money = __money(amount)
    return None if money is None else _DIRECTIONS[event_type] * abs(money)


def __money(value: Any) -> Decimal | None:
    """Reads a number, or text such as '1 234,56', in whole grosze. None for anything else."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        return None
    text = "".join(str(value).split()).replace(",", ".")
    try:
        money = Decimal(text)
        if not money.is_finite():
            return None
        return money.quantize(Decimal("0.01"), ROUND_HALF_UP)
    except InvalidOperation:
        return None
