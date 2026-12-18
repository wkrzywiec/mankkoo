import datetime as dt


def open_etf(mv):
    mv.goto("/investments")
    mv.page.get_by_role("tab", name="Verify Wallet").click()
    mv.tile("Investments").get_by_role("cell", name="Verify ETF").click()
    mv.tile("Transactions").get_by_text("ETF Bought").wait_for()


def add_transaction(mv, action, total=None, units=None, price=None):
    mv.page.get_by_role("button", name="Add Transaction").click()
    modal = mv.modal()
    modal.locator("#eventType").select_option(action)
    if action == "price_update":
        modal.locator("#pricePerUnit").fill(price)
    else:
        modal.locator("#units").fill(units)
        modal.locator("#totalValue").fill(total)


def journey(mv):
    etf = mv.seed["etf"]
    before = mv.api("GET", "api/investments/indicators")["totalInvestments"]

    def wallet_value():  # from the view that is rebuilt last
        history = mv.api("GET", "api/investments/deposited-vs-value/history/by-type-per-wallet")
        return history["wallets"]["Verify Wallet"]["total"]["value"][-1]

    def row(tile, label):
        cells = mv.tile(tile).get_by_role("row").filter(has_text=label).get_by_role("cell")
        return [cell.replace("\xa0", " ") for cell in cells.all_inner_texts()]

    value_before = wallet_value()
    open_etf(mv)
    mv.shot("before")

    # refused: more units than are held
    add_transaction(mv, "sell", "5000", units="11")
    mv.modal().get_by_role("button", name="Submit").click()
    mv.modal().get_by_text("Cannot sell more units than currently owned").wait_for()
    mv.shot("sale-refused")
    mv.modal().get_by_role("button", name="Close").click()
    mv.check(len(mv.api("GET", f"api/investments/transactions/{etf}")) == 1, "the refused sale stored nothing")

    # refused: dated before the latest event of the stream (the seeded purchase is two months back)
    add_transaction(mv, "price_update", price="120")
    mv.modal().locator("#occuredAt").fill((dt.date.today() - dt.timedelta(days=150)).isoformat())
    mv.modal().get_by_role("button", name="Submit").click()
    mv.modal().get_by_text("An event cannot be dated before it.").wait_for()
    mv.shot("date-refused")
    mv.modal().get_by_role("button", name="Close").click()
    mv.check(len(mv.api("GET", f"api/investments/transactions/{etf}")) == 1, "the event dated before the latest one stored nothing")

    add_transaction(mv, "price_update", price="120")
    mv.modal().get_by_text("Resulting value:").wait_for()
    mv.check("1200,00 zł" in mv.modal().inner_text().replace("\xa0", " "), "the form shows the resulting value of 10 units")
    mv.shot("price-update-form")
    with mv.page.expect_response(lambda r: r.url.endswith("/api/investments/events") and r.request.method == "POST") as posted:
        mv.modal().get_by_role("button", name="Submit").click()
    mv.check(posted.value.status == 201, f"POST /api/investments/events -> {posted.value.status}")

    # the page reloads at once, before the views are rebuilt: wait, then open it again
    mv.wait_for(lambda: wallet_value() == value_before + 200, "views to include the price")
    open_etf(mv)
    mv.tile("Transactions").get_by_text("ETF Priced").wait_for()
    mv.shot("after-price-update")
    text = mv.tile("Total Investments").inner_text().replace("\xa0", " ")
    total = f"{before + 200:.2f}".replace(".", ",")
    mv.check(f"{total} zł" in text, f"Total Investments shows {total} zł")
    etf_row = row("Profit by Type", "Etf")
    mv.check(etf_row[-4:] == ["1000,00 zł", "1200,00 zł", "200,00 zł", "20%"], f"Profit by Type, Etf row: {etf_row}")
    wallet_row = row("Profit by Wallet", "Verify Wallet")
    mv.check(wallet_row[-4:-1] == ["1500,00 zł", "1700,00 zł", "200,00 zł"], f"Profit by Wallet, Verify Wallet row: {wallet_row}")
    twr = mv.tile("Time-weighted return (all time)").first.inner_text().replace("\xa0", " ")
    mv.check("13,33%" in twr, f"Time-weighted return (all time) shows 13,33%: {twr!r}")
    rows = mv.sql(f"select type, data->>'balance', data->>'pricePerUnit' from events where stream_id = '{etf}' order by version")
    mv.check("ETFPriced" in rows and "(2 rows)" in rows, "ETFPriced stored as the second event")
