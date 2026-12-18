"""The rule that repairs deposits and withdrawals stored without a balance. No database."""

from mankkoo.account.operation import (Mismatch, StoredEvent, Unrepairable,
                                       repair)


def test_deposit_without_a_balance_gets_the_previous_balance_plus_its_amount():
    events = [
        StoredEvent(1, "MoneyDeposited", {"amount": 1000.0, "balance": 1000.0}),
        StoredEvent(
            2, "MoneyDeposited", {"title": "Old", "amount": "300", "currency": "PLN"}
        ),
    ]

    result = repair(events)

    assert [(fix.version, fix.data) for fix in result.fixes] == [
        (2, {"title": "Old", "amount": 300.0, "currency": "PLN", "balance": 1300.0}),
    ]
    assert result.mismatches == []
    assert result.unrepairable == []


def test_stored_balance_that_does_not_follow_from_the_repaired_one_is_reported_and_kept():
    events = [
        StoredEvent(1, "MoneyDeposited", {"amount": 1000.0, "balance": 1000.0}),
        StoredEvent(2, "MoneyWithdrawn", {"amount": "50", "currency": "PLN"}),
        StoredEvent(3, "MoneyDeposited", {"amount": 100.0, "balance": 1500.0}),
        StoredEvent(4, "MoneyDeposited", {"amount": "10", "currency": "PLN"}),
    ]

    result = repair(events)

    assert result.mismatches == [Mismatch(version=3, expected=1050.0, stored=1500.0)]
    assert [(fix.version, fix.data["balance"]) for fix in result.fixes] == [
        (2, 950.0),
        (4, 1510.0),
    ]


def test_stored_balance_that_follows_from_the_repaired_one_is_not_reported():
    events = [
        StoredEvent(1, "MoneyDeposited", {"amount": 1000.0, "balance": 1000.0}),
        StoredEvent(2, "MoneyWithdrawn", {"amount": "50", "currency": "PLN"}),
        StoredEvent(3, "MoneyDeposited", {"amount": 100.0, "balance": 1050.0}),
    ]

    result = repair(events)

    assert result.mismatches == []
    assert [fix.version for fix in result.fixes] == [2]


def test_amount_that_is_not_a_number_is_reported_and_nothing_after_it_is_guessed():
    events = [
        StoredEvent(1, "MoneyDeposited", {"amount": 1000.0, "balance": 1000.0}),
        StoredEvent(2, "MoneyDeposited", {"amount": "20", "currency": "PLN"}),
        StoredEvent(3, "MoneyWithdrawn", {"amount": "abc", "currency": "PLN"}),
        StoredEvent(4, "MoneyDeposited", {"amount": "10", "currency": "PLN"}),
    ]

    result = repair(events)

    assert [fix.version for fix in result.fixes] == [2]
    assert result.unrepairable == [
        Unrepairable(
            version=3, reason="Amount must be a number, but 'abc' was provided"
        )
    ]
