def open_etf(mv):
    mv.goto("/investments")
    mv.page.get_by_role("tab", name="Verify Wallet").click()
    mv.tile("Investments").get_by_role("cell", name="Verify ETF").click()
    mv.tile("Transactions").get_by_text("ETF Bought").wait_for()


def add_transaction(mv, action, total, units=None):
    mv.page.get_by_role("button", name="Add Transaction").click()
    modal = mv.modal()
    modal.locator("#eventType").select_option(action)
    if action == "price_update":
        modal.locator("#totalValuePriceUpdate").fill(total)
    else:
        modal.locator("#units").fill(units)
        modal.locator("#totalValue").fill(total)


def journey(mv):
    etf = mv.seed["etf"]
    before = mv.api("GET", "api/investments/indicators")["totalInvestments"]
    open_etf(mv)
    mv.shot("before")

    # refused: more units than are held
    add_transaction(mv, "sell", "5000", units="11")
    mv.modal().get_by_role("button", name="Submit").click()
    mv.modal().get_by_text("Cannot sell more units than currently owned").wait_for()
    mv.shot("sale-refused")
    mv.modal().get_by_role("button", name="Close").click()
    mv.check(len(mv.api("GET", f"api/investments/transactions/{etf}")) == 1, "the refused sale stored nothing")

    add_transaction(mv, "price_update", "1200")
    mv.shot("price-update-form")
    with mv.page.expect_response(lambda r: r.url.endswith("/api/investments/events") and r.request.method == "POST") as posted:
        mv.modal().get_by_role("button", name="Submit").click()
    mv.check(posted.value.status == 201, f"POST /api/investments/events -> {posted.value.status}")

    # the page reloads at once, before the views are rebuilt: wait, then open it again
    mv.wait_for(lambda: mv.api("GET", "api/investments/indicators")["totalInvestments"] == before + 200, "views to include the price")
    open_etf(mv)
    mv.tile("Transactions").get_by_text("ETF Priced").wait_for()
    mv.shot("after-price-update")
    text = mv.page.locator("main").inner_text().replace("\xa0", " ")
    total = f"{before + 200:.2f}".replace(".", ",")
    mv.check(f"{total} zł" in text, f"Total Investments shows {total} zł")
    by_type = mv.tile("Results by Type").inner_text().replace("\xa0", " ")
    mv.check("1200,00 zł" in by_type and "200,00 zł" in by_type, "Results by Type shows ETF value 1200 and gain 200")
    rows = mv.sql(f"select type, data->>'balance', data->>'pricePerUnit' from events where stream_id = '{etf}' order by version")
    mv.check("ETFPriced" in rows and "(2 rows)" in rows, "ETFPriced stored as the second event")
