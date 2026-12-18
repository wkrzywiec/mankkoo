# Scripts API

<!-- ::: app.scripts.main -->

## Repair events stored without a balance

Deposits and withdrawals added by hand on the Streams page used to be stored with no `balance` and the amount as text. Every figure reads the balance of an account's latest event, so such an account was missing from the totals. New events get their balance when they are added; this script repairs the ones already stored. Like the correction of dates in [ADR 0002](adr/0002-event-dates-never-go-backwards.md), it is a deliberate exception to leaving stored events unchanged.

For every `account` and `retirement` stream the script walks the events in version order and, for each `MoneyDeposited` or `MoneyWithdrawn` without a balance, stores the previous balance plus or minus the amount, with a numeric amount (a withdrawal as a negative one), by the same rule as new events. It changes only the data of those events: versions, dates and types stay, and balances already stored are never changed. When a stored balance right after a repaired event does not follow from it, the script reports that balance and leaves it. An amount that is not a number is reported and the events after it in that stream are left alone.

1. **Back up the database first.** `task backup db=<name>` from the repository root dumps the database of the `mankkoo-postgres` container; a database elsewhere needs its own backup. A repair cannot be undone from the application.
2. Point the script at the database with `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USERNAME` and `DB_PASSWORD`, then list what would change. Nothing is changed:

    ```bash
    cd services/mankkoo
    uv run python -m mankkoo.scripts.repair_balances
    ```

3. Read the list: each event with the balance it would get, and anything that needs a look by hand.
4. Repair, which also rebuilds the views:

    ```bash
    uv run python -m mankkoo.scripts.repair_balances --confirm
    ```

5. Run it once more without `--confirm`: it should print `Nothing to repair.`

The output holds real amounts, so do not paste it into issues or pull requests of this public repository.

## Correct events that break the date order

[ADR 0002](adr/0002-event-dates-never-go-backwards.md) refuses an event dated before the latest event of its stream, but it cannot change events stored earlier. This script lists every event, in any stream type, that is dated earlier than a lower version of the same stream, and corrects their dates when you ask it to. Like the repair above, it is a deliberate exception to leaving stored events unchanged.

The corrected dates are not kept in the repository: you give them when you run the script, as `--date <stream id>:<version>=<YYYY-MM-DD>`, once for every event to correct. Only the date of an event changes: its version, time of day, type and data stay, and versions are never renumbered. The script refuses all corrections, and changes nothing, when one names an event that does not exist or leaves its stream out of order, so correct every listed event of a stream in one run. Removed events are ignored. A same-day event is not out of order.

1. **Back up the database first.** `task backup db=<name>` from the repository root dumps the database of the `mankkoo-postgres` container; a database elsewhere needs its own backup. A correction cannot be undone from the application.
2. Point the script at the database with `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USERNAME` and `DB_PASSWORD`, then list the events. Nothing is changed:

    ```bash
    cd services/mankkoo
    uv run python -m mankkoo.scripts.fix_event_dates
    ```

3. Decide the right date of each listed event, then run again with the dates. Without `--confirm` it only shows what would change:

    ```bash
    uv run python -m mankkoo.scripts.fix_event_dates --date <stream id>:<version>=<YYYY-MM-DD> --date ...
    ```

4. Correct, which also rebuilds the views, by adding `--confirm` to the same command.
5. Run it once more without arguments: it should print `Nothing to fix.`

The output holds real dates and stream names, so do not paste it into issues or pull requests of this public repository.
