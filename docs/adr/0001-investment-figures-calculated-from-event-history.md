# Investment figures are calculated from event history

Units, Deposited, Current value and Profit of an investment are calculated by one module from the history of its events, using each event's type, quantity, money and price. Signs stored in events and the running figures saved with them are not trusted, because different writers have recorded them differently and events are not rewritten when a rule changes. The exception is a Price update recorded with a total value: that total is authoritative and the unit price is derived from it.

## Considered Options

- Keep SQL queries reading the stored figures and correct old data with new events: rejected, because every rule would stay spread across the queries and the history would fill with corrections.
