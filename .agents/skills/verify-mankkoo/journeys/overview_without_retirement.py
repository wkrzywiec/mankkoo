"""A kind of savings the owner does not hold is left out of the Overview. Needs `up --no-retirement`."""


def journey(mv):
    mv.check("retirement" not in mv.seed, "the instance was started with --no-retirement")
    mv.goto("/")
    tile = mv.tile("Financial Savings").first
    tile.get_by_role("cell", name="Checking Accounts").wait_for()
    mv.shot("overview-without-retirement")
    rows = [row.inner_text().replace("\xa0", " ") for row in tile.get_by_role("row").all()]
    mv.check(not any("Retirement" in row for row in rows), "Financial Savings has no Retirement row")
    mv.check(any("Total" in row and "7500,00 zł" in row for row in rows), "Financial Savings totals 7500,00 zł")
