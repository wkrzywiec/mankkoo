# Mankkoo verification map

The maintained source for verifying the user-facing behaviour of Mankkoo. Read this index, then the file of the feature under test.

## Baseline preconditions

- `$V up` finished with `READY` and `$V doctor` passes. `$V` is defined in [`../SKILL.md`](../SKILL.md).
- Seed data as listed there. Each journey that changes data runs once per instance; run `$V down && $V up` to repeat it.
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

## Known bugs, found when this map was built (2026-12-14, 26e47a6)

| Journey | Fails because |
|---|---|
| `overview_without_retirement.py` | [#136](https://github.com/wkrzywiec/mankkoo/issues/136): the Overview page crashes when the owner has no retirement account, no investment or no stocks |
| `streams_event_without_balance.py` | [#137](https://github.com/wkrzywiec/mankkoo/issues/137): an account event added on the Streams page has no balance: the whole account drops out of the totals, the Overview page crashes if it was the only account of its type, and CSV imports into it fail |

A failure of these two is expected until the app is fixed. Once one passes, remove its row and the matching gotcha.
