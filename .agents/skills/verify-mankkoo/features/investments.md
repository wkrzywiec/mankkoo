# Investments

The owner sees what the portfolio is worth against what was paid in, by type and by wallet, and records purchases, sales and new prices. Terms are defined in `GLOSSARY.md`.

## Sub-features

- `INV-1` Indicators, diversification and history across all investments.
- `INV-2` Results by type and by wallet: deposited, current value, gain.
- `INV-3` Wallet tab: investments, composition, history, transactions of the selected one.
- `INV-4` Add Transaction: price update, entered as a price per unit with the resulting value shown.
- `INV-5` Add Transaction: a sale of more units than held is refused.
- `INV-6` Add Transaction: buy, and an accepted sale.
- `INV-7` Add Transaction for gold: weight, optional seller or buyer and gold source, price per gram.

## How to get to it (user POV)

- Menu: `Investments`, route `/investments`.
- Transactions: a wallet tab, a row in its `Investments` table, then `Add Transaction`.

## Driving it with mankkoo_verify

Preconditions: seeded instance where this journey has not run yet.

```bash
$V run .agents/skills/verify-mankkoo/journeys/investments.py   # INV-2..5
```

- **Open a wallet:** `mv.page.get_by_role("tab", name="Verify Wallet").click()`.
- **Pick an investment:** `mv.tile("Investments").get_by_role("cell", name="Verify ETF").click()`. `mv.tile("Transactions")` shows `ETF Bought`.
- **Open the form:** `mv.page.get_by_role("button", name="Add Transaction").click()`, then `mv.modal().locator("#eventType").select_option("buy" | "sell" | "price_update")`.
- **Fill:** `#occuredAt` (today by default); buy and sale use `#units` and `#totalValue`, a price update uses `#pricePerUnit` and shows `Resulting value:` (price times units held). For gold the form says `Weight (g)` and offers `#counterparty` and `#goldSource` on a buy or sale.
- **Refused sale:** 11 units, `Submit`. The form shows `Cannot sell more units than currently owned` and `api/investments/transactions/<id>` still has one entry.
- **Price update:** price per unit `120` (10 units held, so `1 200,00 PLN`), `Submit`, expect `POST /api/investments/events` with 201.
- **See the result:** wait until the wallet's last value in `api/investments/deposited-vs-value/history/by-type-per-wallet` grew by 200, then open the page again. `ETF Priced` is listed; the `Etf` row of `Results by Type` reads `1000,00 zł`, `1200,00 zł`, `200,00 zł`, `20%`.
- **Second view:** `mv.sql` shows `ETFPriced` as the stream's second event.

`INV-6` and `INV-7` have no journey yet. On a fresh instance, buy 2 units for `300`, then sell 3 for `400`, waiting after each as above (wallet value 1800, then 1475). `api/investments/transactions/<id>` lists the newest first, with balances 1300 and 975, and the `Etf` row ends at `900,00 zł`, `975,00 zł`, `75,00 zł`. After a buy `ETF Bought` is listed twice: use `.first`.

## Gotchas

- On success the page reloads immediately, so the success alert is gone before it can be shot and the reloaded figures may be the old ones. Wait on the API, then `mv.goto` again.
- `Add Transaction` appears only for subtypes `ETF`, `treasury_bonds` and `gold`.
- The UI shows `ETF Bought`; the stored event type is `ETFBought`.
- `Investments vs inflation` is always `no data`.
- `Total Investments` includes savings accounts; `Results by Type` does not.
- The views are rebuilt one after another and `indicators` is among the first: waiting on it can show old `Results` tables.
