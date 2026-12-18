import datetime as dt


def journey(mv):
    account = mv.seed["checking"]
    before = mv.api("GET", "api/main/indicators")["savings"]
    last_month = dt.date.today().replace(day=1) - dt.timedelta(days=1)
    csv = mv.ing_csv([
        (last_month.replace(day=3).isoformat(), "Salary", 250.00),
        (last_month.replace(day=8).isoformat(), "Groceries", -40.50),
    ])

    mv.goto("/accounts")
    mv.page.get_by_role("button", name="Verify Bank - Verify Checking").click()
    transactions = mv.tile("Transactions")
    transactions.get_by_text("Seed deposit").wait_for()
    mv.shot("before-import")

    mv.page.locator("#upload-transactions").set_input_files(csv)
    mv.accept_alert("Success!", "upload-success")

    mv.goto("/accounts")  # the page does not refresh itself after an upload
    mv.page.get_by_role("button", name="Verify Bank - Verify Checking").click()
    transactions.get_by_text("Verify Shop - Salary").wait_for()
    mv.shot("after-import")
    table = transactions.inner_text().replace("\xa0", " ")
    for expected in ("Verify Shop - Salary", "250,00 zł", "Verify Shop - Groceries", "-40,50 zł", "1209,50 zł"):
        mv.check(expected in table, f"Transactions table shows '{expected}'")

    rows = mv.sql(f"select type, data->>'amount', data->>'balance' from events where stream_id = '{account}' order by version")
    mv.check("(3 rows)" in rows and "1209.5" in rows, "three events stored, last balance 1209.5")
    mv.eventually(lambda: mv.api("GET", "api/main/indicators")["savings"] == before + 209.5, f"Overview figures include the import: savings {before + 209.5}")

    # the same file again: its rows are older than the latest event, so the whole file is refused
    mv.page.locator("#upload-transactions").set_input_files(csv)
    popup = mv.page.locator(".swal2-popup")
    popup.locator(".swal2-title", has_text="Error!").wait_for(timeout=15000)
    text = popup.inner_text()
    mv.check("The file was not imported, nothing was stored." in text and "An event cannot be dated before it." in text, "a second import of the same file is refused with the reason")
    mv.accept_alert("Error!", "reimport-refused")
    rows = mv.sql(f"select type, data->>'amount', data->>'balance' from events where stream_id = '{account}' order by version")
    mv.check("(3 rows)" in rows, "the refused file stored nothing")
