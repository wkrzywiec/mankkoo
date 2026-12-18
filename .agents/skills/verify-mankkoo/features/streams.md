# Streams

Every account and investment is a stream. The owner creates streams, edits their metadata and labels, and adds events by hand.

## Sub-features

- `STR-1` List streams by tab and open one.
- `STR-2` Add a stream, optionally in a wallet picked from a dropdown.
- `STR-3` Edit metadata and labels, such as `include_in_wealth`, and pick the wallet from a dropdown.
- `STR-4` Add an event to an account or retirement stream. An investment or stocks stream shows where its events are recorded instead.
- `STR-5` An account event added here counts like an imported one.
- `STR-6` Remove an event: it and every later event of the stream go, after a confirmation.

## How to get to it (user POV)

- Menu: `Streams`, route `/streams`.
- Buttons: `Add stream` (top right), `Edit` on `Stream summary`, `Add event` on `Events`, `Remove` on each row of `Events`.

## Driving it with mankkoo_verify

Preconditions: seeded instance where these journeys have not run yet.

```bash
$V run .agents/skills/verify-mankkoo/journeys/streams.py                        # STR-1..4
$V run .agents/skills/verify-mankkoo/journeys/streams_event_without_balance.py  # STR-5
$V run .agents/skills/verify-mankkoo/journeys/streams_remove_events.py          # STR-6
```

- **Pick a tab:** `mv.page.get_by_role("tab", name="Accounts", exact=True).click()`; tabs: `Accounts`, `Investments`, `Stocks`, `Retirement`, `Real Estate`, `Inactive Streams`.
- **Open a stream:** `mv.tile("List of account streams").get_by_role("cell", name="…", exact=True).click()`.
- **Choose in a dropdown:** click `.Dropdown-control`, then `.Dropdown-option` by text. In `Add stream`, `nth(0)` is the type, `nth(1)` the subtype and `nth(2)` the wallet; the first two inputs are name and bank. In `Edit`, the only dropdown is the wallet.
- **Fill properties:** `mv.fill_property(modal.locator("table"), "alias", "…")`.
- **Wallet:** options are `(none)`, every wallet any stream has, then `+ New wallet…`, which reveals the `New wallet name` input. `(none)` removes the `wallet` label.
- **Labels:** `modal.locator("[class*='tableContainer']").nth(1)`, `Add Row`, then property and value inputs. The `wallet` label is not in this table; the dropdown owns it.
- **Save:** `Submit`, `mv.accept_alert("Success!", "…")`, then `Close`.
- **Second view:** `mv.api("GET", "api/streams/<id>")` and `…/events`.

## Gotchas

- Events of `investment` and `stocks` streams are recorded in the investment form on the Investments page; `Add event` there shows a notice and the endpoint answers 400.
- `STR-6`: `Remove` on a row removes that version and every later one; the confirmation lists them all. The rows are only marked `removed_at` in the database. Run it after `streams_event_without_balance.py` if both are needed: it adds and removes its own deposits on `Verify Checking`, then removes the seeded deposit as well and ends with one new deposit on the emptied stream.
- `STR-4`, `STR-5`: for `MoneyDeposited` and `MoneyWithdrawn` on account and retirement streams the backend works out `balance` and takes the sign from the event type. An amount that is not a number is refused, and the alert says why.
- The dialog stays open after `Submit` and the page behind it is stale: `Close`, reload, reopen the stream. A second event without reloading reuses the version and fails.
- The form's column headers read `Value | Property`, but the first column is the property.
- A changed label updates totals only after the next stored event, or `POST api/admin/views` with `{"fromDate": "…"}`.
- `bank` is not shown in `Stream summary`.
