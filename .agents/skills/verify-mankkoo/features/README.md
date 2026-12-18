# Mankkoo verification map

The maintained source for verifying the user-facing behaviour of Mankkoo. Read this index, then the file of the feature under test.

## Baseline preconditions

- `$V up` finished with `READY` and `$V doctor` passes. `$V` is defined in [`../SKILL.md`](../SKILL.md).
- Seed data as listed there. Each journey that changes data runs once per instance; run `$V down && $V up` to repeat it.
- Order on one instance: `overview`, `accounts_import`, `investments`, `streams`, `streams_event_without_balance`, `streams_remove_events`. An event cannot be dated before the latest event of its stream, so `streams_event_without_balance` (a deposit dated today on `Verify Checking`) must come after `accounts_import` (rows dated last month).
- `overview.py` checks the seeded totals: run it before any journey that changes data.

## Driving conventions

- Prefer roles and visible text; `mv.tile("<heading>")` scopes a tile. Class names are generated, match them with `[class*='…']` only where nothing else exists.
- Money renders as `1209,50 zł` with a non-breaking space: replace `\xa0` with a space before comparing. Four-digit amounts have no thousands separator.
- A proof lists the feature ID (for example `ACC-2`) and the entry point used. An entry point you did not drive is not verified.

## Features

- [Overview](./overview.md): totals, savings distribution and charts on `/`.
- [Accounts](./accounts.md): account list, transactions and bank CSV import on `/accounts`.
- [Investments](./investments.md): portfolio figures, wallets and recording transactions on `/investments`.
- [Streams](./streams.md): creating, labelling and adding events to accounts and investments on `/streams`.

## Known bugs (2026-12-18, 4b15130)

None. Once one turns up, list it here with the issue and when it shows up, and add the matching gotcha to its feature file; remove both when it is fixed.
