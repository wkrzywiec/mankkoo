# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright>=1.49", "psutil>=5.9"]
# ///
"""Run a throwaway Mankkoo (database, backend, UI) and drive it in a browser.

    uv run --script .agents/skills/verify-mankkoo/scripts/mankkoo_verify.py <command>

Commands: up, doctor, run, api, sql, down. See SKILL.md next to this folder.
"""

import argparse
import datetime as dt
import json
import os
import re
import runpy
import shutil
import socket
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import psutil

ROOT = Path(__file__).resolve().parents[4]
BACKEND_DIR = ROOT / "services" / "mankkoo"
UI_DIR = ROOT / "services" / "mankkoo-ui"
WORK_DIR = ROOT / ".verification"
STATE_FILE = WORK_DIR / "state.json"
EVIDENCE_DIR = WORK_DIR / "evidence"
DB_IMAGE = "postgres:16"
DB_NAME = "dev"  # what the backend's DevConfig connects to
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
WINDOWS = os.name == "nt"


def die(message):
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------- state, processes


def load_state(required=True):
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    if required:
        die("no verification instance in this checkout. Start one with `up`.")
    return None


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def command(args, cwd=None, check=True):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and result.returncode != 0:
        die(f"`{' '.join(map(str, args))}` failed:\n{result.stdout}\n{result.stderr}")
    return result


def spawn(args, cwd, env, log_path):
    """Starts a process that outlives this script and returns what is needed to stop it."""
    flags = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if WINDOWS else {"start_new_session": True}
    with open(log_path, "ab") as log_file:
        process = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=log_file, stderr=subprocess.STDOUT, **flags)
    return {"pid": process.pid, "created": psutil.Process(process.pid).create_time()}


def owned_process(record):
    """The process we started, or None. The creation time guards against a reused pid."""
    try:
        process = psutil.Process(record["pid"])
        return process if abs(process.create_time() - record["created"]) < 1 else None
    except psutil.NoSuchProcess:
        return None


def process_tree(record):
    process = owned_process(record)
    return [] if process is None else [process, *process.children(recursive=True)]


def listeners(port):
    return {c.pid for c in psutil.net_connections("tcp") if c.status == psutil.CONN_LISTEN and c.laddr.port == port}


def owns_port(record, port):
    return bool(listeners(port) & {p.pid for p in process_tree(record)})


def stop_tree(record):
    processes = process_tree(record)
    for process in reversed(processes):
        try:
            process.kill()
        except psutil.NoSuchProcess:
            pass
    psutil.wait_procs(processes, timeout=10)


def free_port():
    while True:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        if port not in (3000, 5000):
            return port


def http(method, url, body=None, timeout=60):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status, text = response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        status, text = error.code, error.read().decode()
    try:
        return status, json.loads(text)
    except json.JSONDecodeError:
        return status, text


def wait_until(condition, what, timeout=120, log_path=None):
    deadline = time.time() + timeout
    last_error = None
    while time.time() < deadline:
        try:
            result = condition()
            if result:
                return result
        except Exception as error:  # not ready yet
            last_error = error
        time.sleep(1)
    tail = ""
    if log_path and Path(log_path).exists():
        tail = "\n--- last log lines ---\n" + "\n".join(Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines()[-30:])
    raise TimeoutError(f"timed out after {timeout}s waiting for {what}. Last error: {last_error}{tail}")


def run_sql(state, query):
    result = command(
        ["docker", "exec", state["container"], "psql", "-U", "postgres", "-d", DB_NAME, "-v", "ON_ERROR_STOP=1", "-P", "pager=off", "-c", query]
    )
    return result.stdout.strip()


def api_url(state, path):
    return f"http://127.0.0.1:{state['backend_port']}/{path.lstrip('/')}"


def api_call(state, method, path, body=None, expect=(200, 201)):
    status, response = http(method, api_url(state, path), body)
    if status not in expect:
        raise RuntimeError(f"{method} {path} returned {status}: {response}")
    return response


def revision():
    head = command(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT).stdout.strip()
    dirty = command(["git", "status", "--porcelain", "--", "services"], cwd=ROOT).stdout.strip()
    return head + (" + uncommitted changes in services/" if dirty else "")


# ---------------------------------------------------------------- up / seed


def foreign_ui_dev_server():
    """A `next` process of this checkout. Two of them would share and corrupt .next/."""
    ui = os.path.normcase(str(UI_DIR))
    for process in psutil.process_iter(["name"]):
        try:
            if not (process.info["name"] or "").lower().startswith("node"):
                continue
            line = os.path.normcase(" ".join(process.cmdline()))
            if "next" in line and (ui in line or os.path.normcase(process.cwd()) == ui):
                return process.pid
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return None


def install_dependencies(env):
    print("Installing dependencies from the lockfiles...")
    command([shutil.which("uv"), "sync", "--frozen"], cwd=BACKEND_DIR)
    installed = UI_DIR / "node_modules" / ".package-lock.json"
    if not installed.exists() or installed.stat().st_mtime < (UI_DIR / "package-lock.json").stat().st_mtime:
        command([shutil.which("npm"), "ci", "--no-audit", "--no-fund"], cwd=UI_DIR)


def cmd_up(args):
    for tool in ("docker", "uv", "node", "npm", "git"):
        if shutil.which(tool) is None:
            die(f"`{tool}` is not on PATH")
    if load_state(required=False):
        die("an instance is already recorded for this checkout. Run `doctor` to check it or `down` to remove it.")
    if command(["docker", "info"], check=False).returncode != 0:
        die("Docker is not running. Start Docker Desktop and retry.")
    pid = foreign_ui_dev_server()
    if pid:
        die(f"a Next.js server of this checkout is already running (pid {pid}). It shares .next/ with ours; not starting.")

    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
    evidence = EVIDENCE_DIR / run_id
    evidence.mkdir(parents=True)
    (WORK_DIR / ".gitignore").write_text("*\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "PYTHONPATH")}
    install_dependencies(env)

    state = {"run_id": run_id, "evidence": str(evidence), "revision": revision(), "container": f"mankkoo-verify-{run_id}"}
    save_state(state)
    try:
        start_database(state)
        start_backend(state, env)
        start_ui(state, env)
        if not args.no_seed:
            seed(state, retirement=not args.no_retirement)
    except BaseException:
        print("Launch failed, removing what it started...", file=sys.stderr)
        cmd_down(None)
        raise
    print(f"READY run={run_id}")
    print(f"  UI       http://localhost:{state['ui_port']}")
    print(f"  API      http://127.0.0.1:{state['backend_port']}/api  (docs at /docs)")
    print(f"  database container {state['container']}")
    print(f"  evidence {evidence}")


def start_database(state):
    print("Starting a throwaway Postgres...")
    command(
        ["docker", "run", "-d", "--name", state["container"], "--label", f"mankkoo.verify={state['run_id']}",
         "-e", "POSTGRES_PASSWORD=postgres", "-e", f"POSTGRES_DB={DB_NAME}", "-p", "127.0.0.1::5432", DB_IMAGE]
    )
    state["db_port"] = int(command(["docker", "port", state["container"], "5432/tcp"]).stdout.strip().splitlines()[0].rsplit(":", 1)[1])
    save_state(state)
    # over TCP: the temporary server that runs during initialisation only listens on a socket
    wait_until(
        lambda: command(["docker", "exec", state["container"], "psql", "-h", "127.0.0.1", "-U", "postgres", "-d", DB_NAME, "-c", "select 1"], check=False).returncode == 0,
        "the database",
    )


def start_backend(state, env):
    print("Starting the backend...")
    state["backend_port"] = free_port()
    log_path = Path(state["evidence"]) / "backend.log"
    backend_env = env | {
        "FLASK_APP": "mankkoo/app.py", "FLASK_ENV": "dev", "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1",
        "DB_HOST": "127.0.0.1", "DB_PORT": str(state["db_port"]), "DB_USERNAME": "postgres", "DB_PASSWORD": "postgres",
    }
    state["backend_started"] = time.time()
    state["backend"] = spawn(
        [shutil.which("uv"), "run", "--frozen", "flask", "run", "--port", str(state["backend_port"])], BACKEND_DIR, backend_env, log_path
    )
    save_state(state)

    def ready():
        if owned_process(state["backend"]) is None:
            raise RuntimeError("the backend process exited")
        listening = "Starting listening to database notifications" in log_path.read_text(encoding="utf-8", errors="replace")
        return listening and owns_port(state["backend"], state["backend_port"]) and http("GET", api_url(state, "api/admin/views"))[0] == 200

    wait_until(ready, "the backend", log_path=log_path)


def start_ui(state, env):
    print("Starting the UI (the first compile of each page takes a while)...")
    state["ui_port"] = free_port()
    log_path = Path(state["evidence"]) / "ui.log"
    next_bin = UI_DIR / "node_modules" / "next" / "dist" / "bin" / "next"
    state["ui"] = spawn(
        [shutil.which("node"), str(next_bin), "dev", "-p", str(state["ui_port"]), "-H", "127.0.0.1"],
        UI_DIR, env | {"NEXT_TELEMETRY_DISABLED": "1"}, log_path,
    )
    save_state(state)
    base = f"http://127.0.0.1:{state['ui_port']}"
    wait_until(lambda: owns_port(state["ui"], state["ui_port"]), "the UI port", log_path=log_path)
    for page in ("/", "/accounts", "/investments", "/streams"):
        wait_until(lambda: http("GET", base + page, timeout=180)[0] == 200, f"the UI page {page}", timeout=240, log_path=log_path)


def months_ago(months, day):
    today = dt.date.today()
    index = today.year * 12 + today.month - 1 - months
    return dt.date(index // 12, index % 12 + 1, day).isoformat()


def seed(state, retirement=True):
    """Synthetic data, created through the public API the same way the UI creates it."""
    print("Seeding synthetic data...")

    def stream(type_, subtype, name, metadata, wallet=None):
        body = {"type": type_, "subtype": subtype, "name": name, "bank": "Verify Bank", "metadata": metadata}
        stream_id = api_call(state, "POST", "api/streams", body)["id"]
        if wallet:  # labels first: changing them alone does not refresh the views
            api_call(state, "PATCH", f"api/streams/{stream_id}", {"labels": {"wallet": wallet}})
        return stream_id

    def deposit(stream_id, amount):
        api_call(state, "POST", f"api/streams/{stream_id}/events", {
            "type": "MoneyDeposited", "occuredAt": months_ago(2, 5), "version": 1,
            "data": {"amount": amount, "balance": amount, "currency": "PLN", "title": "Seed deposit"},
        })

    def buy(stream_id, units, total):
        api_call(state, "POST", "api/investments/events", {
            "streamId": stream_id, "eventType": "buy", "occuredAt": months_ago(2, 10), "units": units, "totalValue": total,
        })

    account = {"accountNumber": "PL00VERIFY0001", "alias": "Verify Checking", "importer": "PL_ING", "bankUrl": ""}
    ids = {
        "checking": stream("account", "checking", "Verify Checking", account),
        "savings": stream("account", "savings", "Verify Savings", {"accountNumber": "PL00VERIFY0002", "alias": "Verify Savings", "importer": "PL_ING", "bankUrl": ""}, "Verify Wallet"),
        "etf": stream("stocks", "ETF", "Verify ETF", {"etfUrl": "", "ike": "false", "ikze": "false"}, "Verify Wallet"),
        "bonds": stream("investment", "treasury_bonds", "Verify Bonds", {"details": "seed"}, "Verify Wallet"),
    }
    deposit(ids["checking"], 1000)
    deposit(ids["savings"], 5000)
    buy(ids["etf"], 10, 1000)
    buy(ids["bonds"], 5, 500)
    if retirement:  # the Overview page crashes without one, see features/overview.md
        ids["retirement"] = stream("retirement", "retirement", "Verify Retirement", {"alias": "Verify Retirement"})
        deposit(ids["retirement"], 2000)
    state["seed"] = ids
    save_state(state)
    total = 9500 if retirement else 7500
    wait_until(
        lambda: http("GET", api_url(state, "api/main/indicators"))[1].get("savings") == total,
        f"the views to include the seed data (savings {total})", timeout=60, log_path=Path(state["evidence"]) / "backend.log",
    )


# ---------------------------------------------------------------- doctor / down


def cmd_doctor(_args):
    state = load_state()
    failed = []

    def check(name, probe):
        try:
            ok, detail = probe()
        except Exception as error:
            ok, detail = False, str(error)
        print(f"{'ok  ' if ok else 'FAIL'} {name}: {detail}")
        if not ok:
            failed.append(name)

    def database():
        return run_sql(state, "select count(*) from streams").splitlines()[2].strip() is not None, f"{state['container']} on port {state['db_port']}"

    def server(key, port_key, path):
        def probe():
            if not owns_port(state[key], state[port_key]):
                return False, f"port {state[port_key]} is not held by the process this run started"
            status, _ = http("GET", f"http://127.0.0.1:{state[port_key]}/{path}", timeout=180)
            return status == 200, f"port {state[port_key]}, GET /{path} -> {status}"

        return probe

    def backend_database():
        log_text = (Path(state["evidence"]) / "backend.log").read_text(encoding="utf-8", errors="replace")
        used = re.findall(r"postgresql://([^?\s]+)\?", log_text)
        expected = f"127.0.0.1:{state['db_port']}/{DB_NAME}"
        return bool(used) and set(used) == {expected}, f"connections go to {sorted(set(used))}, expected only {expected}"

    def backend_current():
        newer = [p for p in (BACKEND_DIR / "mankkoo").rglob("*.py") if p.stat().st_mtime > state["backend_started"]]
        detail = "started after the last backend edit" if not newer else f"{newer[0].name} changed since start; run `down` then `up`"
        return not newer, detail

    def browser():
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            launched = launch_browser(playwright)
            version = launched.version
            launched.close()
        return True, f"headless Chromium {version}"

    check("database", database)
    check("backend", server("backend", "backend_port", "api/admin/views"))
    check("backend database", backend_database)
    check("backend code", backend_current)
    check("ui", server("ui", "ui_port", ""))
    check("browser", browser)
    print(f"info revision: started at {state['revision']}, now {revision()}")
    for port in (3000, 5000):
        if listeners(port):
            print(f"info port {port} is used by something this run did not start; it is never driven")
    sys.exit(1 if failed else 0)


def cmd_down(_args):
    state = load_state(required=False)
    if not state:
        print("Nothing to remove.")
        return
    for key in ("ui", "backend"):
        if key in state:
            stop_tree(state[key])
    command(["docker", "rm", "-f", "-v", state["container"]], check=False)
    left = command(["docker", "ps", "-aq", "--filter", f"name={state['container']}"], check=False).stdout.strip()
    if left:
        die(f"container {state['container']} is still there; remove it by name, then delete {STATE_FILE}")
    STATE_FILE.unlink()
    print(f"Removed instance {state['run_id']}. Evidence kept in {state['evidence']}")


# ---------------------------------------------------------------- driving


def launch_browser(playwright):
    for channel in ("chrome", "msedge", None):
        try:
            return playwright.chromium.launch(channel=channel, headless=True)
        except Exception:
            if channel is None:
                raise


class Journey:
    """What a journey script gets as `mv`."""

    def __init__(self, state, page, directory):
        self.state = state
        self.page = page
        self.dir = directory
        self.seed = state.get("seed", {})
        self.base = f"http://localhost:{state['ui_port']}"
        self.results = []
        self._step = 0

    def goto(self, path):
        self.page.goto(self.base + path)
        self.page.wait_for_load_state("networkidle")

    def tile(self, headline):
        """The dashboard tile with exactly this heading."""
        return self.page.locator(f".gridItem:has(> div > h3:text-is('{headline}'))")

    def modal(self):
        return self.page.locator("[class*='modalContent']")

    def fill_property(self, table, name, value):
        """Fills the value cell of the row whose property cell reads `name` in an editable table."""
        rows = table.locator("tbody tr")
        for index in range(rows.count()):
            cells = rows.nth(index).locator("input")
            if cells.nth(0).input_value() == name:
                cells.nth(1).fill(value)
                return
        raise AssertionError(f"no property row '{name}'")

    def accept_alert(self, title, shot):
        """Screenshots the SweetAlert with this title and confirms it."""
        popup = self.page.locator(".swal2-popup")
        popup.locator(".swal2-title", has_text=title).wait_for(timeout=15000)
        self.shot(shot)
        popup.locator(".swal2-confirm").click()
        popup.wait_for(state="hidden")

    def shot(self, name):
        self._step += 1
        stem = f"{self._step:02d}-{name}"
        self.page.screenshot(path=self.dir / f"{stem}.png", full_page=True)
        (self.dir / f"{stem}.aria.yaml").write_text(self.page.locator("body").aria_snapshot(), encoding="utf-8")

    def api(self, method, path, body=None):
        """A direct backend call: a read-only second view of what the UI did."""
        status, response = http(method, api_url(self.state, path), body)
        self._append("api.jsonl", json.dumps({"method": method, "path": path, "body": body, "status": status, "response": response}, ensure_ascii=False))
        return response

    def sql(self, query):
        output = run_sql(self.state, query)
        self._append("sql.txt", f"> {query}\n{output}\n")
        return output

    def check(self, condition, message):
        self.results.append({"ok": bool(condition), "check": message})
        print(f"{'PASS' if condition else 'FAIL'} {message}")

    def wait_for(self, condition, what, timeout=30):
        return wait_until(condition, what, timeout=timeout)

    def eventually(self, condition, message, timeout=20):
        """A check that may take a while to become true, such as a view being rebuilt."""
        try:
            self.wait_for(condition, message, timeout)
            self.check(True, message)
        except TimeoutError:
            self.check(False, message)

    def ing_csv(self, operations):
        """An ING export as the bank writes it (windows-1250). operations: [(date, title, amount), ...]"""
        width = 8
        row = lambda *cells: ";".join([*cells, *[""] * (width - len(cells))])
        header = ("Data transakcji", "Dane kontrahenta", "Tytuł", "Kwota transakcji (waluta rachunku)", "Waluta", "Kwota blokady/zwolnienie blokady")
        lines = [row("Lista transakcji"), row(*header)]
        lines += [row(date, "Verify Shop", title, f"{amount:.2f}".replace(".", ","), "PLN") for date, title, amount in operations]
        lines.append(row("Verify footer"))
        path = self.dir / "import.csv"
        path.write_bytes(("\r\n".join(lines) + "\r\n").encode("windows-1250"))
        return path

    def _append(self, file_name, line):
        with open(self.dir / file_name, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def ui_api_port():
    text = (UI_DIR / "api" / "ApiUrl.ts").read_text(encoding="utf-8")
    match = re.search(r"https?://[^/'\"]+?:(\d+)", text)
    if not match:
        die("cannot read the API port from services/mankkoo-ui/api/ApiUrl.ts; update the harness")
    return int(match.group(1))


def cmd_run(args):
    from playwright.sync_api import sync_playwright

    state = load_state()
    if not (owns_port(state["backend"], state["backend_port"]) and owns_port(state["ui"], state["ui_port"])):
        die("the recorded instance is not running. Run `doctor`.")
    script = Path(args.journey).resolve()
    journey = runpy.run_path(str(script)).get("journey")
    if journey is None:
        die(f"{script} has no `def journey(mv):`")

    name = args.name or script.stem
    directory = Path(state["evidence"]) / name
    attempt = 1
    while directory.exists():
        attempt += 1
        directory = Path(state["evidence"]) / f"{name}-{attempt}"
    directory.mkdir(parents=True)
    shutil.copy(script, directory / "journey.py")
    hardcoded_port = ui_api_port()
    blocked, console, network = [], [], []

    def route(handler_route):
        url = handler_route.request.url
        parts = urlsplit(url)
        if parts.hostname not in LOCAL_HOSTS or parts.port == state["ui_port"]:
            handler_route.continue_()
        elif parts.port == hardcoded_port:
            handler_route.continue_(url=url.replace(parts.netloc, f"127.0.0.1:{state['backend_port']}", 1))
        else:  # never let the browser reach an instance this run did not start
            blocked.append(url)
            handler_route.abort()

    def on_response(response):
        if "/api/" in response.url:
            request = response.request
            network.append(f"{request.method} {response.url} -> {response.status}" + (f"  body={request.post_data[:500]}" if request.method in ("POST", "PATCH") and "multipart" not in request.headers.get("content-type", "") else ""))

    error = None
    with sync_playwright() as playwright:
        browser = launch_browser(playwright)
        context = browser.new_context(viewport={"width": 1600, "height": 1000}, locale="pl-PL")
        context.route("**/*", route)
        page = context.new_page()
        page.on("console", lambda message: console.append(f"{message.type}: {message.text}"))
        page.on("pageerror", lambda exception: console.append(f"pageerror: {exception}"))
        page.on("response", on_response)
        page.set_default_timeout(20000)
        mv = Journey(state, page, directory)
        try:
            journey(mv)
        except Exception:
            error = traceback.format_exc()
            print(error, file=sys.stderr)
            try:
                mv.shot("error")
            except Exception:
                pass
        browser.close()

    crashes = sorted({line for line in console if line.startswith("pageerror:")})
    if crashes:
        mv.check(False, f"the page threw: {crashes}")
    if blocked:
        mv.check(False, f"the UI called local addresses outside this instance: {sorted(set(blocked))}")
    passed = error is None and bool(mv.results) and all(r["ok"] for r in mv.results)
    (directory / "network.log").write_text("\n".join(network), encoding="utf-8")
    (directory / "console.log").write_text("\n".join(console), encoding="utf-8")
    (directory / "result.json").write_text(
        json.dumps({"passed": passed, "revision": revision(), "run": state["run_id"], "checks": mv.results, "error": error}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"{'PASSED' if passed else 'FAILED'}  evidence: {directory}")
    sys.exit(0 if passed else 1)


def cmd_api(args):
    body = json.loads(args.body) if args.body else None
    status, response = http(args.method.upper(), api_url(load_state(), args.path), body)
    print(status)
    print(json.dumps(response, indent=2, ensure_ascii=False) if not isinstance(response, str) else response)


def cmd_sql(args):
    print(run_sql(load_state(), args.query))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Throwaway Mankkoo instance for verification")
    commands = parser.add_subparsers(required=True)
    up = commands.add_parser("up", help="start database, backend and UI, then seed")
    up.add_argument("--no-seed", action="store_true", help="leave the database empty")
    up.add_argument("--no-retirement", action="store_true", help="seed without a retirement stream")
    up.set_defaults(handler=cmd_up)
    commands.add_parser("doctor", help="read-only health check").set_defaults(handler=cmd_doctor)
    commands.add_parser("down", help="remove what `up` started, keep the evidence").set_defaults(handler=cmd_down)
    run = commands.add_parser("run", help="run a journey script in the browser")
    run.add_argument("journey")
    run.add_argument("--name", help="evidence folder name, default: script name")
    run.set_defaults(handler=cmd_run)
    api = commands.add_parser("api", help="call the backend of this instance")
    api.add_argument("method")
    api.add_argument("path")
    api.add_argument("body", nargs="?", help="JSON")
    api.set_defaults(handler=cmd_api)
    sql = commands.add_parser("sql", help="query the database of this instance")
    sql.add_argument("query")
    sql.set_defaults(handler=cmd_sql)
    args = parser.parse_args()
    args.handler(args)


if __name__ == "__main__":
    main()
