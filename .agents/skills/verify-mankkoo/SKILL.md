---
name: verify-mankkoo
description: Run Mankkoo (Flask backend + Next.js UI) from the working tree against a throwaway database and drive it in a browser. Use to prove that a change to the dashboard, accounts, investments or streams works in the real app, to reproduce a UI bug, or to capture screenshots as evidence.
---

# Verify Mankkoo

Run every command from the mankkoo repo root. One script does everything:

```bash
uv run --script .agents/skills/verify-mankkoo/scripts/mankkoo_verify.py <command>
```

Below it is written as `$V`. Shell variables may not outlive one tool call, so define it in the same call (`V="uv run --script …"`).

The instance is isolated: its own Postgres container, random ports, synthetic data. The owner's Mankkoo (ports 3000 and 5000, the `mankkoo` and `local-postgres` databases, `backup/`) holds private financial data: never drive it, query it or copy from it. The UI code calls `localhost:5000`; in the harness browser those calls are redirected to this instance, so **drive the UI only through `$V run`**. Opening the printed UI URL in any other browser talks to the owner's backend.

## Launch

Needs Docker running, `uv`, Node and Chrome (or Edge).

```bash
$V up                    # database, backend, UI, synthetic seed data
$V up --no-seed          # empty database
$V up --no-retirement    # seed without a retirement stream
```

Ready when it prints `READY run=<id>` with the UI port, API port, database container and evidence folder. The first run also downloads dependencies. If launch fails, it removes what it started and prints the log tail.

The seed: `Verify Checking` (1000, ING importer), `Verify Savings` (5000), `Verify ETF` (10 units, 1000), `Verify Bonds` (5 units, 500), `Verify Retirement` (2000). `Verify Wallet` holds the savings account, the ETF and the bonds. Deposits and purchases are dated two months back.

One instance per checkout: a second `up` is refused, and so is `up` while you run `npm run dev` or `task ui:dev` from this checkout (they share `.next/`). Another checkout or worktree can run its own instance.

After editing code: the UI reloads itself, the backend does not. Run `down` then `up` after any backend change.

## Doctor

```bash
$V doctor
```

Read-only. Run it first whenever something looks off. It exits non-zero unless the database, backend and UI are the processes `up` started, the backend writes only to the throwaway database, no backend source changed since start, and a browser launches.

## Drive

Pick the feature in [`features/README.md`](features/README.md). Run its journey, or write your own for the change under test:

```bash
$V run .agents/skills/verify-mankkoo/journeys/accounts_import.py
$V run <your_script.py> --name <evidence-folder>
```

A journey is a Python file with `def journey(mv):`. `mv.page` is a Playwright page (20 s timeout). On top of it:

| Call | Use |
|---|---|
| `mv.goto("/accounts")` | open a route and wait for the network to settle |
| `mv.tile("Transactions")` | the dashboard tile with that heading |
| `mv.modal()` | the open form dialog |
| `mv.fill_property(table, "amount", "300")` | value cell of a property/value row in the Streams forms |
| `mv.accept_alert("Success!", "name")` | screenshot a SweetAlert, confirm it |
| `mv.ing_csv([(date, title, amount)])` | an ING export to upload |
| `mv.seed["etf"]` | ids of seeded streams: `checking`, `savings`, `etf`, `bonds`, `retirement` |
| `mv.shot("name")` | full-page screenshot and accessibility snapshot |
| `mv.api("GET", "api/…")`, `mv.sql("select …")` | second view of the stored state |
| `mv.check(condition, "what")` | record a PASS or FAIL |
| `mv.eventually(condition, "what")` | the same for state that arrives late |

A journey passes only if it made at least one check, every check passed, nothing was thrown in the page, and the browser called no other local service.

Outside a journey, `$V api GET api/investments/wallets` and `$V sql "select name, type from streams"` inspect the instance. The API is documented at `/docs` on the API port.

Views (every total and chart) are rebuilt asynchronously after an event is stored. Wait with `mv.eventually` or `mv.wait_for` on the API, then reload the page.

## Evidence

Everything is written to `.verification/evidence/<run-id>/` (git-ignored): `backend.log`, `ui.log`, and one folder per journey with `result.json`, the screenshots and `*.aria.yaml`, `network.log`, `console.log`, `api.jsonl`, `sql.txt` and a copy of the script.

A proof is:

- the action done through the UI: `mv.api` and `mv.sql` only read; if a precondition needs a write, say so in the report;
- a shot before and after, not only the end screen;
- the stored result checked through `mv.api` or `mv.sql` as well as on screen;
- the evidence folder path and the revision in `result.json` reported with the verdict.

## Cleanup

```bash
$V down
```

Stops the two processes and removes the container and its volume, by the ids `up` recorded. Evidence stays. Never stop `node`, `python` or containers by name pattern: the owner's apps run alongside. If a run was interrupted, `down` still works; `.verification/state.json` lists what is left.

## Not covered

The published Docker images and `docker-compose*.yaml` (the harness runs the working tree), `backup`/`restore`, the mBank and Millennium importers in the browser, and the `Financial Fortress` and `Real Estate` pages, which are placeholders.
