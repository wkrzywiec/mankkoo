# Accounts

The owner picks a bank account, reads its transactions and balance history, and imports a bank's CSV export.

## Sub-features

- `ACC-1` Select an account and see its details and transactions.
- `ACC-2` Import transactions from a CSV; balances continue from the last one.
- `ACC-3` Balance history chart of the selected account.

## How to get to it (user POV)

- Menu: `Accounts`, route `/accounts`.
- Import: the `+Import Transactions` button on the `Transactions` tile.

## Driving it with mankkoo_verify

Preconditions: seeded instance where this journey has not run yet.

```bash
$V run .agents/skills/verify-mankkoo/journeys/accounts_import.py
```

- **Select:** `mv.page.get_by_role("button", name="Verify Bank - Verify Checking").click()`. `mv.tile("Transactions")` shows `Seed deposit`.
- **Make a file:** `csv = mv.ing_csv([("<yyyy-mm-dd>", "Salary", 250.00), …])`. Titles appear as `Verify Shop - <title>`.
- **Upload:** `mv.page.locator("#upload-transactions").set_input_files(csv)`, then `mv.accept_alert("Success!", "upload-success")`.
- **Reload and reselect:** `mv.goto("/accounts")`, click the account. New rows and the new balance `1209,50 zł` are in the table.
- **Second view:** `mv.sql("select type, data->>'amount', data->>'balance' from events where stream_id = '…' order by version")` returns three rows.
- **Totals follow:** `mv.api("GET", "api/main/indicators")["savings"]` grows by 209.5.
- **Details and chart (`ACC-1`, `ACC-3`, no journey):** select `Verify Bank - Verify Savings`. The tile of that name shows `Number: PL00 VERI FY00 02` and `Type: savings`; `mv.tile("Account History").locator("canvas")` is the chart.

## Gotchas

- The page does not refresh after an upload.
- The importer comes from the account's `importer` metadata (`PL_ING`, `PL_MBANK`, `PL_MILLENIUM`). Empty or unknown: the upload answers 500. So does `PL_MBANK`: its importer cannot read an uploaded file ([#143](https://github.com/wkrzywiec/mankkoo/issues/143)).
- ING files are read as windows-1250. `tests/account/data/test_pl_ing.csv` is UTF-8 and fails on upload: use `mv.ing_csv`.
- Importing the same file twice stores the rows twice; there is no de-duplication to rely on.
- Deposits and withdrawals added on the [Streams](./streams.md) page show up here, and the next import continues from their balance.
- The first account in the list is selected on load.
