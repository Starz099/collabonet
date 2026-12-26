import sys
sys.path.insert(0, __file__.rsplit("\\",1)[0])
from bt_common import *
def step(name, fn):
    try:
        fn(); print("ok   ", name)
    except Exception as e:
        print("FAIL ", name, "::", str(e).splitlines()[0][:300])
def f(b):
    s = S(b, "olivia"); p = s.page
    rows = lambda: p.locator("main tbody tr").count()
    def audit():
        s.go("/brand/audit"); n0 = rows(); print("   rows", n0)
        sels = p.locator("main select"); print("   selects", sels.count())
        sels.nth(0).select_option(label="Payments"); p.wait_for_timeout(1500); print("   payments rows", rows(), [t for t in p.locator("main tbody tr td:nth-child(4)").all_inner_texts()][:3])
        sels.nth(0).select_option(label="All categories"); sels.nth(1).select_option(label="brief.published") if False else None
        sels.nth(1).select_option(index=3); p.wait_for_timeout(1500); print("   action filter rows", rows(), p.locator("main tbody tr td:nth-child(3)").all_inner_texts()[:2])
        sels.nth(2).select_option(label="Riya Mumbai"); p.wait_for_timeout(1500); print("   person rows", rows())
        s.click("Clear filters"); p.wait_for_timeout(1200); print("   cleared rows", rows())
        p.locator("main input[type=date]").first.fill("2030-01-01"); p.wait_for_timeout(1500); print("   future-from rows", rows())
        s.click("Clear filters"); p.wait_for_timeout(1000)
        s.click("Details", nth=0); p.wait_for_timeout(500); print("   details:", p.inner_text("body")[-300:].replace("\n"," | "))
        p.keyboard.press("Escape")
        s.click("Show older entries"); p.wait_for_timeout(1500); print("   after older rows", rows())
        with p.expect_download(timeout=20000) as d: s.click("Export CSV")
        print("   export", d.value.suggested_filename)
    step("audit filters+export", audit)
    def settings():
        s.go("/brand/settings")
        for tab in ("Data retention", "Notifications", "Ownership"):
            s.click(tab, exact=True); p.wait_for_timeout(800)
            print("  ==", tab, s.text()[:700].replace("\n"," | ")); print("  ", s.buttons()[4:])
        print("   tz selected:", s.page.evaluate("document.querySelector('main select')?.value"))
    step("settings", settings)
    print(s.drain())
run(f)
