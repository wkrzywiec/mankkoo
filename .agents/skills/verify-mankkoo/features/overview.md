# Overview

The landing page summarises savings, last month's income, the distribution of savings and their history.

## Sub-features

- `OVR-1` Indicators: Savings and Last Month Income.
- `OVR-2` Financial Savings tile: a table by type with a total, and a pie chart.
- `OVR-3` Charts: monthly income, savings history, invested against current value.
- `OVR-4` The page renders for an owner without a retirement stream (known bug).

## How to get to it (user POV)

- Open the app: route `/`.
- Menu: `Overview`, or the `Mankkoo` title.

## Driving it with mankkoo_verify

Preconditions: fresh `up` with seed; for `OVR-4`, `up --no-retirement`.

```bash
$V run .agents/skills/verify-mankkoo/journeys/overview.py                      # OVR-1..3
$V run .agents/skills/verify-mankkoo/journeys/overview_without_retirement.py  # OVR-4
```

- **Open the page:** `mv.goto("/")`. Savings shows `9500,00 zł`.
- **Read the distribution:** `mv.tile("Financial Savings").first.inner_text()`. Lists `Checking Accounts`, `Savings Accounts` and a `Total` of `9500,00 zł`.
- **Charts drawn:** `mv.page.locator("main canvas").count()` is at least 4. Charts are canvases: read their values through `mv.api`, their look from the screenshot.
- **Second view:** `mv.api("GET", "api/main/indicators")["savings"] == 9500`.

## Gotchas

- `OVR-4`: with nothing of one kind (retirement, investments or stocks), `/api/main/savings-distribution` returns `"total": null` for it and `app/page.tsx` calls `.toString()` on it. The page is replaced by `Unhandled Runtime Error`.
- Several tiles are named `Financial Savings` and `Total Net Worth`: use `.first` or `.nth()`.
- `Net Worth`, `Last Month Spendings` and several tiles always show `no data`: not built yet, not a failure.
- The `Retirement` history tile shows `no data`; the retirement balance is counted in `Savings`.
- Views exist only after an event was stored: with `up --no-seed` the figures are empty.
