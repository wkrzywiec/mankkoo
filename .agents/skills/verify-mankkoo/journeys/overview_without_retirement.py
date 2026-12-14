"""Known bug: fails until the Overview page accepts a null total. Needs `up --no-retirement`."""


def journey(mv):
    mv.check("retirement" not in mv.seed, "the instance was started with --no-retirement")
    mv.goto("/")
    mv.page.wait_for_timeout(3000)  # the crash happens when the second response arrives
    mv.shot("overview-without-retirement")
    mv.check(mv.page.locator("main").count() == 1, "Overview renders without a retirement stream")
