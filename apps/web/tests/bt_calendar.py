import sys
sys.path.insert(0, __file__.rsplit("\\",1)[0])
from bt_common import *
def step(name, fn):
    try:
        fn(); print("ok   ", name)
    except Exception as e:
        print("FAIL ", name, "::", str(e).splitlines()[0][:300])
def f(b):
    s = S(b, "riya"); p = s.page
    s.go("/brand/calendar")
    def sched():
        s.click("Schedule a task"); d = p.locator("[role=dialog]")
        d.locator("input").first.fill("BT calendar task"); d.locator("input[type=date]").fill("2026-12-30")
        d.locator("button").last.click(); p.wait_for_timeout(1500)
        print("   ", "BT calendar task" in s.text())
    step("schedule", sched)
    def edit():
        p.get_by_label("Edit task").first.click(); p.wait_for_timeout(500)
        d = p.locator("[role=dialog]"); d.locator("input").first.fill("BT calendar task edited")
        d.locator("button").last.click(); p.wait_for_timeout(1500)
        print("   ", "edited" in s.text())
    step("edit task", edit)
    def rm():
        p.get_by_label("Remove task").first.click(); p.wait_for_timeout(1500); print("   gone", "BT calendar task" not in s.text())
    step("remove task", rm)
    print(s.drain())
run(f)

