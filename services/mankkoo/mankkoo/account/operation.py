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
