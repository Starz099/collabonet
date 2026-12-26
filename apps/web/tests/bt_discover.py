import sys
sys.path.insert(0, __file__.rsplit("\\",1)[0])
from bt_common import *
R = []
def step(name, fn):
    try:
        fn(); print("ok   ", name)
    except Exception as e:
        R.append(name); print("FAIL ", name, "::", str(e).splitlines()[0][:260])
def f(b):
    s = S(b, "riya"); p = s.page
    p.on("dialog", lambda d: d.accept("Test search 1") if d.type == "prompt" else d.accept())
    s.go("/brand/discover")
    def server_filter():
        reqs = []
        p.on("request", lambda r: reqs.append(r.url) if "creators" in r.url and "/api/" in r.url else None)
        s.click("Genre"); p.wait_for_timeout(300)
        p.get_by_role("button", name="Food & Beverage", exact=True).click()
        p.wait_for_timeout(1200)
        print("   reqs", [r.split("/api/")[1][:140] for r in reqs[-2:]])
        p.keyboard.press("Escape"); p.mouse.click(700,180); p.wait_for_timeout(300); print("   count", p.inner_text("main").split("Scope")[0][-80:].replace("\n"," "))
    step("genre filter", server_filter)
    def tabs():
        s.click("Available"); p.wait_for_timeout(800); s.click("Saved"); p.wait_for_timeout(500)
        print("   saved tab:", p.inner_text("main")[1200:1500].replace("\n"," | "))
        s.click("Recommended")
    step("tabs", tabs)
    def paging():
        s.go("/brand/discover")
        n0 = p.locator("main input[aria-label^='Select ']").count()
        s.click("Show more"); p.wait_for_timeout(1000)
        print("   cards", n0, "->", p.locator("main input[aria-label^='Select ']").count())
    step("paging", paging)
    def compare():
        s.go("/brand/discover")
        p.locator("input[aria-label^='Select ']").nth(0).check(); p.locator("input[aria-label^='Select ']").nth(1).check()
        s.click("Compare"); p.wait_for_timeout(800)
        print("   compare:", p.inner_text("body")[-500:].replace("\n"," | "))
        p.keyboard.press("Escape")
    step("compare", compare)
    def lists():
        s.go("/brand/discover")
        p.locator("input[aria-label^='Select ']").nth(0).check()
        s.click("Save to list"); p.wait_for_timeout(300)
        p.locator("input[placeholder='New list name']").fill("Riya shortlist"); s.click("Add", scope="main")
        p.wait_for_timeout(1000)
        s.click("Lists"); p.wait_for_timeout(600)
        print("   lists:", p.inner_text("body")[-600:].replace("\n"," | "))
        print("   btns", s.buttons()[-12:])
    step("lists", lists)
    print(s.drain())
run(f)

