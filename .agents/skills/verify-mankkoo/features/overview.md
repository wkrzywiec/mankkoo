# Overview

The landing page summarises savings, last month's income, the distribution of savings and their history.

## Sub-features

- `OVR-1` Indicators: Savings and Last Month Income.
- `OVR-2` `Financial Savings` tile: a table by kind with a total, and a pie chart.
- `OVR-3` Charts: monthly income, savings history, invested against current value.
- `OVR-4` The page renders for an owner without a retirement stream.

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
- **Read the distribution:** `mv.tile("Financial Savings").first.inner_text()`. On the seed the rows are `Checking Accounts` 1000,00 zł, `Savings Accounts` 5000,00 zł, `Investments` 500,00 zł (the bonds), `Stocks & ETFs` 1000,00 zł, `Retirement` 2000,00 zł, then `Total` 9500,00 zł. `Total` is the `Savings` indicator, not the sum of the rows.
- **Charts drawn:** `mv.page.locator("main canvas").count()` is at least 4: the pie, the income bars (under the sub-headline `Income per each month …`), the `Financial Savings` history line and `Investments`. Charts are canvases: read their values through `mv.api`, their look from the screenshot.
- **Second view:** `mv.api("GET", "api/main/indicators")["savings"] == 9500`.

## Gotchas

- `OVR-4`: a kind with nothing to sum (retirement, investments or stocks) is left out of the table and of `/api/main/savings-distribution`. A kind worth zero stays listed.
- Several tiles are named `Financial Savings` and `Total Net Worth`: use `.first` or `.nth()`.
- `Net Worth`, `Last Month Spendings` and several tiles always show `no data`: not built yet, not a failure.
- The `Retirement` history tile shows `no data`; the retirement balance is counted in `Savings`.
- Views exist only after an event was stored: with `up --no-seed` Savings and Last Month Income read `0,00 zł` and the tiles `no data`.
