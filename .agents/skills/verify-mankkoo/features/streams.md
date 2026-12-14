# Streams

Every account and investment is a stream. The owner creates streams, edits their metadata and labels, and adds events by hand.

## Sub-features

- `STR-1` List streams by tab and open one.
- `STR-2` Add a stream.
- `STR-3` Edit metadata and labels, such as `wallet` and `include_in_wealth`.
- `STR-4` Add an event.
- `STR-5` An account event added here counts like an imported one (known bug).

## How to get to it (user POV)

- Menu: `Streams`, route `/streams`.
- Buttons: `Add stream` (top right), `Edit` on `Stream summary`, `Add event` on `Events`.

## Driving it with mankkoo_verify

Preconditions: seeded instance where these journeys have not run yet.

```bash
$V run .agents/skills/verify-mankkoo/journeys/streams.py                        # STR-1..4
$V run .agents/skills/verify-mankkoo/journeys/streams_event_without_balance.py  # STR-5
```

- **Pick a tab:** `mv.page.get_by_role("tab", name="Accounts", exact=True).click()`; tabs: `Accounts`, `Investments`, `Stocks`, `Retirement`, `Real Estate`, `Inactive Streams`.
- **Open a stream:** `mv.tile("List of account streams").get_by_role("cell", name="…", exact=True).click()`.
- **Choose in a dropdown:** click `.Dropdown-control`, then `.Dropdown-option` by text. In `Add stream`, `nth(0)` is the type and `nth(1)` the subtype; the first two inputs are name and bank.
- **Fill properties:** `mv.fill_property(modal.locator("table"), "alias", "…")`.
- **Labels:** `modal.locator("[class*='tableContainer']").nth(1)`, `Add Row`, then property and value inputs.
- **Save:** `Submit`, `mv.accept_alert("Success!", "…")`, then `Close`.
- **Second view:** `mv.api("GET", "api/streams/<id>")` and `…/events`.

## Gotchas

- `STR-5`: the form offers `amount`, `currency` and `title` for account events, but figures read `data.balance` of the latest event. The whole account drops out of the totals, and the next CSV import into the account answers 500 (`float() argument must be … not 'NoneType'`). `streams.py` adds a `balance` row by hand to stay clear of it.
- The dialog stays open after `Submit` and the page behind it is stale: `Close`, reload, reopen the stream. A second event without reloading reuses the version and fails.
- The form's column headers read `Value | Property`, but the first column is the property.
- A changed label updates totals only after the next stored event, or `POST api/admin/views` with `{"fromDate": "…"}`.
- `bank` is not shown in `Stream summary`.
