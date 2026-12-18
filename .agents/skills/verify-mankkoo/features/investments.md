# Investments

The owner sees what the portfolio is worth against what was paid in, by type and by wallet, and records purchases, sales and new prices. Terms are defined in `GLOSSARY.md`.

## Sub-features

- `INV-1` Indicators, diversification and history across all investments: `Total Investments`, `Total Profit (all time)`, `Total Profit (year-to-year)`, `Investments vs inflation` and `Time-weighted return (all time)`.
- `INV-2` `Profit by Type` and `Profit by Wallet`: deposited, current value, profit, profit %.
- `INV-3` Wallet tab: its time-weighted return, `Investments` table with a `Total` row, composition, history, transactions of the selected one.
- `INV-4` Add Transaction: price update, entered as a price per unit with the resulting value shown.
- `INV-5` Add Transaction: a sale of more units than held is refused, and so is an event dated before the stream's latest event.
- `INV-6` Add Transaction: buy, and an accepted sale.
- `INV-7` Add Transaction for gold: weight, optional seller or buyer and gold source, price per gram.

## How to get to it (user POV)

- Menu: `Investments`, route `/investments`.
- Transactions: a wallet tab, a row in its `Investments` table, then `Add Transaction`.

## Driving it with mankkoo_verify

Preconditions: seeded instance where this journey has not run yet.

```bash
$V run .agents/skills/verify-mankkoo/journeys/investments.py   # INV-1..5
```

- **Open a wallet:** `mv.page.get_by_role("tab", name="Verify Wallet").click()`.
- **Pick an investment:** `mv.tile("Investments").get_by_role("cell", name="Verify ETF").click()`. `mv.tile("Transactions")` shows `ETF Bought`.
- **Open the form:** `mv.page.get_by_role("button", name="Add Transaction").click()`, then `mv.modal().locator("#eventType").select_option("buy" | "sell" | "price_update")`.
- **Fill:** `#occuredAt` (today by default); buy and sale use `#units` and `#totalValue`, a price update uses `#pricePerUnit` and shows `Resulting value:` (price times units held). For gold the form says `Weight (g)` and offers `#counterparty` and `#goldSource` on a buy or sale.
- **Refused sale:** 11 units, `Submit`. The form shows `Cannot sell more units than currently owned` and `api/investments/transactions/<id>` still has one entry.
- **Dated too early:** a price update with `#occuredAt` 150 days back (the seeded purchase is two months back), `Submit`. The form shows `The latest event of this stream is dated <date>. An event cannot be dated before it.`, and `api/investments/transactions/<id>` still has one entry. The same date as the latest event is accepted.
- **Price update:** price per unit `120` (10 units held, so `1200,00 zł`), `Submit`, expect `POST /api/investments/events` with 201.
- **See the result:** wait until the wallet's last value in `api/investments/deposited-vs-value/history/by-type-per-wallet` grew by 200, then open the page again. `ETF Priced` is listed; the `Etf` row of `Profit by Type` reads `1000,00 zł`, `1200,00 zł`, `200,00 zł`, `20%`, the `Verify Wallet` row of `Profit by Wallet` `1500,00 zł`, `1700,00 zł`, `200,00 zł`, `13,33%`, and both `Time-weighted return (all time)` indicators (top and wallet tab) `13,33%`. `Total Profit (all time)` reads `200,00 zł (13.3%)`.
- **Second view:** `mv.sql` shows `ETFPriced` as the stream's second event.

`INV-6` and `INV-7` have no journey yet. On a fresh instance, buy 2 units for `300`, then sell 3 for `400`, waiting after each as above (wallet value 1800, then 1475). `api/investments/transactions/<id>` lists the newest first, with balances 1300 and 975, and the `Etf` row of `Profit by Type` ends at `900,00 zł`, `975,00 zł`, `75,00 zł`. After a buy `ETF Bought` is listed twice: use `.first`.

## Gotchas

- On success the page reloads immediately, so the success alert is gone before it can be shot and the reloaded figures may be the old ones. Wait on the API, then `mv.goto` again.
- `Add Transaction` appears only for subtypes `ETF`, `treasury_bonds` and `gold`.
- The UI shows `ETF Bought`; the stored event type is `ETFBought`.
- `Investments vs inflation` is always `no data`. `Total Profit (year-to-year)` reads `no data` until the history reaches back twelve months, so it does on the seed. The time-weighted return is the share over the whole history, not a yearly rate, and reads `—` when nothing was held.
- `Total Investments` includes savings accounts; `Profit by Type` does not, `Profit by Wallet` and the top `Diversification` and `Wallets` tables do. The wallet's `Investments` table lists its savings accounts (`—` for deposited and profit) but its `Total` row does not count them. Clicking a `Total` or `Closed investments` row selects nothing.
- An event cannot be dated before the latest event of its stream. `#occuredAt` defaults to the UTC date, which can be a day behind local time: only matters near midnight.
- `mv.tile("Wallets")` and `mv.tile("Diversification")` each match two tiles (page and wallet tab): use `.first` or `.nth()`.
- The form checks before sending: price per unit, units or weight and total value must be above 0, and a price update with nothing held is refused.
- The views are rebuilt one after another and `indicators` is among the first: waiting on it can show old `Profit` tables.
