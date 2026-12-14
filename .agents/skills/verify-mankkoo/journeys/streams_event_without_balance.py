"""A deposit added with only the fields the form offers counts in the totals and leaves the account importable."""

import datetime as dt


def journey(mv):
    before = mv.api("GET", "api/main/indicators")["savings"]

    # exactly the fields the form offers
    mv.goto("/streams")
    mv.tile("List of account streams").get_by_role("cell", name="Verify Checking", exact=True).click()
    mv.tile("Stream summary").get_by_role("table").wait_for()
    mv.tile("Events").get_by_role("button", name="Add event").click()
    modal = mv.modal()
    modal.locator("input[type='date']").fill(dt.date.today().isoformat())
    modal.locator(".Dropdown-control").click()
    modal.locator(".Dropdown-option", has_text="MoneyDeposited").click()
    for prop, value in (("amount", "300"), ("currency", "PLN"), ("title", "Without balance")):
        mv.fill_property(modal.locator("table"), prop, value)
    mv.shot("add-event-form")
    modal.get_by_role("button", name="Submit").click()
    mv.accept_alert("Success!", "event-added")
    modal.get_by_role("button", name="Close").click()

    mv.eventually(lambda: mv.api("GET", "api/main/indicators")["savings"] == before + 300, "the 300 deposit is counted in savings")

    csv = mv.ing_csv([(dt.date.today().isoformat(), "After manual event", 10.0)])
    mv.goto("/accounts")
    mv.page.get_by_role("button", name="Verify Bank - Verify Checking").click()
    mv.tile("Transactions").get_by_text("Without balance").wait_for()
    with mv.page.expect_response(lambda r: "/operations/import" in r.url and r.request.method == "POST") as posted:
        mv.page.locator("#upload-transactions").set_input_files(csv)
    status = posted.value.status
    mv.check(status == 200, f"a CSV import into the same account still works (status {status}: {posted.value.text().strip()})")
    mv.shot("import-after-manual-event")
