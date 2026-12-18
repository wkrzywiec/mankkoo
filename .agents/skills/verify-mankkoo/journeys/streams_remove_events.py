"""Removing an event on the Streams page removes it and every later one, the totals follow, the version is reused and a stream can be emptied."""

import datetime as dt


def open_checking(mv):
    mv.goto("/streams")
    mv.tile("List of account streams").get_by_role("cell", name="Verify Checking", exact=True).click()
    mv.tile("Stream summary").get_by_role("table").wait_for()


def add_deposit(mv, amount, title):
    open_checking(mv)
    mv.tile("Events").get_by_role("button", name="Add event").click()
    modal = mv.modal()
    modal.locator("input[type='date']").fill(dt.date.today().isoformat())
    modal.locator(".Dropdown-control").click()
    modal.locator(".Dropdown-option", has_text="MoneyDeposited").click()
    for prop, value in (("amount", amount), ("currency", "PLN"), ("title", title)):
        mv.fill_property(modal.locator("table"), prop, value)
    modal.get_by_role("button", name="Submit").click()
    mv.accept_alert("Success!", f"added-{title.lower().replace(' ', '-')}")
    modal.get_by_role("button", name="Close").click()


def versions(mv, stream_id):
    return [event["version"] for event in mv.api("GET", f"api/streams/{stream_id}/events")]


def journey(mv):
    stream_id = mv.seed["checking"]
    savings_before = mv.api("GET", "api/main/indicators")["savings"]
    seeded = versions(mv, stream_id)
    # what the account holds before the journey, which leaves the totals when its stream is emptied
    account_balance = mv.api("GET", f"api/streams/{stream_id}/events")[0]["data"]["balance"]

    add_deposit(mv, "300", "To be removed one")
    add_deposit(mv, "200", "To be removed two")
    first_removed = max(seeded) + 1
    mv.check(versions(mv, stream_id) == [first_removed + 1, first_removed, *seeded], "two deposits were added on top of the seeded events")
    mv.eventually(lambda: mv.api("GET", "api/main/indicators")["savings"] == savings_before + 500, "the two deposits are counted in savings")

    # the older of the two: removing it takes the newer one along
    open_checking(mv)
    events = mv.tile("Events")
    events.get_by_text("To be removed two").wait_for()
    mv.shot("events-with-remove-actions")
    events.get_by_role("button", name="Remove").nth(1).click()

    popup = mv.page.locator(".swal2-popup")
    popup.locator(".swal2-title", has_text="Remove 2 events?").wait_for()
    mv.check(popup.locator("li").count() == 2, "the dialog lists the two events that go")
    mv.check("To be removed one" in popup.inner_text() and "To be removed two" in popup.inner_text(), "the dialog shows the data of the events")
    mv.check(popup.locator(".swal2-confirm").inner_text() == "Remove 2 events", "the confirm button says how many events go")
    mv.shot("remove-confirmation")

    popup.locator(".swal2-cancel").click()
    popup.wait_for(state="hidden")
    mv.check(versions(mv, stream_id) == [first_removed + 1, first_removed, *seeded], "cancelling removes nothing")

    events.get_by_role("button", name="Remove").nth(1).click()
    popup.locator(".swal2-title", has_text="Remove 2 events?").wait_for()
    popup.locator(".swal2-confirm").click()
    mv.accept_alert("Success!", "events-removed")

    mv.check(versions(mv, stream_id) == seeded, "the stored events are the seeded ones again")
    mv.check(mv.api("GET", f"api/streams/{stream_id}")["version"] == max(seeded), "the stream went back to its earlier version")
    mv.eventually(lambda: events.get_by_role("button", name="Remove").count() == len(seeded), "the events table refreshed without a reload")
    mv.check(events.get_by_text("To be removed").count() == 0, "the removed events are gone from the table")
    mv.shot("events-after-removal")
    mv.eventually(lambda: mv.api("GET", "api/main/indicators")["savings"] == savings_before, "savings are back to their value before the deposits")
    mv.check(
        mv.sql(f"select count(*) from events where stream_id = '{stream_id}' and removed_at is not null").splitlines()[2].strip() == "2",
        "the rows stay in the database, marked as removed",
    )

    # the next event takes the removed version
    add_deposit(mv, "50", "Reused version")
    mv.check(versions(mv, stream_id) == [first_removed, *seeded], "the next event reuses the removed version")
    mv.eventually(lambda: mv.api("GET", "api/main/indicators")["savings"] == savings_before + 50, "only the new deposit is counted in savings")

    # the first event takes every other one along and leaves a stream with no events
    open_checking(mv)
    events = mv.tile("Events")
    events.get_by_text("Reused version").wait_for()
    remove_buttons = events.get_by_role("button", name="Remove")
    remove_buttons.nth(remove_buttons.count() - 1).click()
    popup = mv.page.locator(".swal2-popup")
    popup.locator(".swal2-title", has_text=f"Remove {len(seeded) + 1} events?").wait_for()
    popup.locator(".swal2-confirm").click()
    mv.accept_alert("Success!", "all-events-removed")

    mv.check(versions(mv, stream_id) == [], "no event is left in the stream")
    mv.check(mv.api("GET", f"api/streams/{stream_id}")["version"] == 0, "the stream is back at version 0")
    mv.eventually(lambda: events.get_by_role("button", name="Remove").count() == 0, "the events table is empty without a reload")
    mv.shot("stream-without-events")
    mv.eventually(lambda: mv.api("GET", "api/main/indicators")["savings"] == savings_before - account_balance, "savings no longer count the emptied account")

    # an emptied stream takes a first event again
    add_deposit(mv, "10", "First again")
    mv.check(versions(mv, stream_id) == [1], "the first event of the emptied stream gets version 1")
    mv.eventually(lambda: mv.api("GET", "api/main/indicators")["savings"] == savings_before - account_balance + 10, "only the new deposit is counted in savings")
