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
    wallet = modal.locator(".Dropdown-control").nth(2)
    wallet.click()
    options = modal.locator(".Dropdown-option").all_inner_texts()
    mv.check(options[0] == "(none)" and "Verify Wallet" in options and options[-1] == "+ New wallet…", "the wallet dropdown offers none, the existing wallet and a new one")
    modal.locator(".Dropdown-option", has_text="New wallet").click()
    modal.get_by_placeholder("New wallet name").fill("Page Wallet")
    mv.fill_property(modal.locator("table"), "alias", "Verify Alias")
    mv.shot("add-stream-form")
    modal.get_by_role("button", name="Submit").click()
    mv.accept_alert("Success!", "stream-created")
    modal.get_by_role("button", name="Close").click()

    listed = [s for s in mv.api("GET", "api/streams?type=account") if s["name"] == name]
    mv.check(len(listed) == 1 and listed[0]["subtype"] == "savings", "one savings account stream was stored")
    stream_id = listed[0]["id"]
    mv.check(mv.api("GET", f"api/streams/{stream_id}")["labels"] == {"wallet": "Page Wallet"}, "the new wallet was stored as the wallet label")
    mv.check("Page Wallet" in mv.api("GET", "api/streams/wallets"), "the new wallet is listed")

    # move it to an existing wallet and add another label
    open_stream(mv, "Accounts", name)
    mv.tile("Stream summary").get_by_role("button", name="Edit").click()
    modal = mv.modal()
    mv.check(modal.locator(".Dropdown-control").nth(0).inner_text() == "Page Wallet", "the edit form preselects the current wallet")
    mv.check(modal.get_by_role("cell", name="wallet", exact=True).count() == 0, "the wallet is not in the labels table")
    modal.locator(".Dropdown-control").nth(0).click()
    modal.locator(".Dropdown-option", has_text="Verify Wallet").click()
    labels = modal.locator("[class*='tableContainer']").nth(1)
    labels.get_by_role("button", name="Add Row").click()
    labels.locator("tbody tr input").nth(0).fill("note")
    labels.locator("tbody tr input").nth(1).fill("Page Note")
    mv.shot("edit-stream-form")
    modal.get_by_role("button", name="Submit").click()
    mv.accept_alert("Success!", "labels-saved")
    modal.get_by_role("button", name="Close").click()
    mv.check(mv.api("GET", f"api/streams/{stream_id}")["labels"] == {"wallet": "Verify Wallet", "note": "Page Note"}, "the wallet and the other label were stored together")

    # add an event
    open_stream(mv, "Accounts", name)
    mv.tile("Events").get_by_role("button", name="Add event").click()
    modal = mv.modal()
    modal.locator("input[type='date']").fill(dt.date.today().isoformat())
    modal.locator(".Dropdown-control").click()
    modal.locator(".Dropdown-option", has_text="MoneyDeposited").click()
    for prop, value in (("amount", "300"), ("currency", "PLN"), ("title", "From the Streams page")):
        mv.fill_property(modal.locator("table"), prop, value)
    mv.shot("add-event-form")
    modal.get_by_role("button", name="Submit").click()
    mv.accept_alert("Success!", "event-added")
    modal.get_by_role("button", name="Close").click()

    open_stream(mv, "Accounts", name)
    mv.tile("Events").get_by_text("From the Streams page").wait_for()
    mv.shot("event-listed")
    events = mv.api("GET", f"api/streams/{stream_id}/events")
    mv.check(len(events) == 1 and events[0]["type"] == "MoneyDeposited", "one MoneyDeposited event was stored")
    mv.check(events[0]["data"]["amount"] == 300 and events[0]["data"]["balance"] == 300, "it has a numeric amount and a balance")
    summary = mv.tile("Stream summary").inner_text()
    mv.check("Verify Alias" in summary and "Verify Wallet" in summary, "Stream summary shows the alias and wallet")

    # refused: an amount that is not a number
    mv.tile("Events").get_by_role("button", name="Add event").click()
    modal = mv.modal()
    modal.locator("input[type='date']").fill(dt.date.today().isoformat())
    modal.locator(".Dropdown-control").click()
    modal.locator(".Dropdown-option", has_text="MoneyDeposited").click()
    mv.fill_property(modal.locator("table"), "amount", "abc")
    modal.get_by_role("button", name="Submit").click()
    mv.page.locator(".swal2-popup").get_by_text("Amount must be a number").wait_for()
    mv.accept_alert("Error!", "amount-refused")
    mv.check(len(mv.api("GET", f"api/streams/{stream_id}/events")) == 1, "the refused amount stored nothing")

    # unset the wallet: "none" removes the key and keeps the other labels
    open_stream(mv, "Accounts", name)
    mv.tile("Stream summary").get_by_role("button", name="Edit").click()
    modal = mv.modal()
    modal.locator(".Dropdown-control").nth(0).click()
    modal.locator(".Dropdown-option", has_text="(none)").click()
    modal.get_by_role("button", name="Submit").click()
    mv.accept_alert("Success!", "wallet-removed")
    modal.get_by_role("button", name="Close").click()
    mv.check(mv.api("GET", f"api/streams/{stream_id}")["labels"] == {"note": "Page Note"}, "choosing none removed the wallet label only")
    mv.check("Page Wallet" not in mv.api("GET", "api/streams/wallets"), "a wallet no stream uses is no longer listed")
