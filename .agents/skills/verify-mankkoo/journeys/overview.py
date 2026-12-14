def journey(mv):
    mv.goto("/")
    mv.shot("overview")
    main = mv.page.locator("main")
    text = main.inner_text().replace("\xa0", " ")
    mv.check("9500,00 zł" in text, "Savings indicator shows 9500,00 zł")
    savings = mv.tile("Financial Savings").first.inner_text().replace("\xa0", " ")
    for label, amount in [("Checking Accounts", "1000,00 zł"), ("Savings Accounts", "5000,00 zł"), ("Total", "9500,00 zł")]:
        mv.check(label in savings and amount in savings, f"Financial Savings tile lists {label} {amount}")
    mv.check(main.locator("canvas").count() >= 4, f"charts are drawn ({main.locator('canvas').count()} canvases)")
    mv.check(mv.api("GET", "api/main/indicators")["savings"] == 9500, "API agrees: savings 9500")
