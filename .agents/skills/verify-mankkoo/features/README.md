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

## Known bugs (2026-12-14, 0dea5c4)

| Issue | Shows up when |
|---|---|
| [#143](https://github.com/wkrzywiec/mankkoo/issues/143) | a CSV file is imported into a `PL_MBANK` account: the upload answers 500 |
| [#144](https://github.com/wkrzywiec/mankkoo/issues/144) | the tab of a wallet whose investments are all sold out is opened on `/investments`: the page crashes |
| [#145](https://github.com/wkrzywiec/mankkoo/issues/145) | savings and investments without a `wallet` label add up to more than any wallet: `/investments` crashes |

No journey covers these, and the seed triggers none of them. Keep test data clear of them unless the change under test is the fix. Once one is fixed, remove its row and the matching gotcha.
