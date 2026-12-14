import datetime as dt


def open_stream(mv, tab, name):
    mv.goto("/streams")
    mv.page.get_by_role("tab", name=tab, exact=True).click()
    mv.tile(f"List of {tab.lower().rstrip('s')} streams").get_by_role("cell", name=name, exact=True).click()
    mv.tile("Stream summary").get_by_role("table").wait_for()


def journey(mv):
    name = "Verify Streams Page"

    # create
    mv.goto("/streams")
    mv.page.get_by_role("button", name="Add stream").click()
    modal = mv.modal()
    modal.locator(".Dropdown-control").nth(1).click()
    modal.locator(".Dropdown-option", has_text="savings").click()
    modal.locator("input").nth(0).fill(name)
    modal.locator("input").nth(1).fill("Verify Bank")
    mv.fill_property(modal.locator("table"), "alias", "Verify Alias")
    mv.shot("add-stream-form")
    modal.get_by_role("button", name="Submit").click()
    mv.accept_alert("Success!", "stream-created")
    modal.get_by_role("button", name="Close").click()

    listed = [s for s in mv.api("GET", "api/streams?type=account") if s["name"] == name]
    mv.check(len(listed) == 1 and listed[0]["subtype"] == "savings", "one savings account stream was stored")
    stream_id = listed[0]["id"]

    # label it
    open_stream(mv, "Accounts", name)
    mv.tile("Stream summary").get_by_role("button", name="Edit").click()
    labels = mv.modal().locator("[class*='tableContainer']").nth(1)
    labels.get_by_role("button", name="Add Row").click()
    labels.locator("tbody tr input").nth(0).fill("wallet")
    labels.locator("tbody tr input").nth(1).fill("Page Wallet")
    mv.modal().get_by_role("button", name="Submit").click()
    mv.accept_alert("Success!", "labels-saved")
    mv.modal().get_by_role("button", name="Close").click()
    mv.check(mv.api("GET", f"api/streams/{stream_id}")["labels"] == {"wallet": "Page Wallet"}, "the wallet label was stored")

    # add an event
    open_stream(mv, "Accounts", name)
    mv.tile("Events").get_by_role("button", name="Add event").click()
    modal = mv.modal()
    modal.locator("input[type='date']").fill(dt.date.today().isoformat())
    modal.locator(".Dropdown-control").click()
    modal.locator(".Dropdown-option", has_text="MoneyDeposited").click()
    for prop, value in (("amount", "300"), ("currency", "PLN"), ("title", "From the Streams page")):
        mv.fill_property(modal.locator("table"), prop, value)
    # the form offers no balance row, see streams_event_without_balance.py
    table = modal.locator("[class*='tableContainer']")
    table.get_by_role("button", name="Add Row").click()
    table.locator("tbody tr").last.locator("input").nth(0).fill("balance")
    table.locator("tbody tr").last.locator("input").nth(1).fill("300")
    mv.shot("add-event-form")
    modal.get_by_role("button", name="Submit").click()
    mv.accept_alert("Success!", "event-added")
    modal.get_by_role("button", name="Close").click()

    open_stream(mv, "Accounts", name)
    mv.tile("Events").get_by_text("From the Streams page").wait_for()
    mv.shot("event-listed")
    events = mv.api("GET", f"api/streams/{stream_id}/events")
    mv.check(len(events) == 1 and events[0]["type"] == "MoneyDeposited", "one MoneyDeposited event was stored")
    summary = mv.tile("Stream summary").inner_text()
    mv.check("Verify Alias" in summary and "Page Wallet" in summary, "Stream summary shows the alias and wallet")
