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
    s.go("/brand/roster")
    row = lambda n: p.locator("main li, main tr, main div").filter(has_text=n).filter(has=p.locator("button", has_text="Notes")).last
    def notes():
        row("Cara Sharma").locator("button", has_text="Notes").click(); p.wait_for_timeout(600)
        p.locator("[role=dialog] textarea").fill("Great on reels - BT note"); s.click("Add", scope="[role=dialog]") ; p.wait_for_timeout(1000)
        print("   ", p.locator("[role=dialog]").inner_text()[:300].replace("\n"," | "))
        p.keyboard.press("Escape"); p.wait_for_timeout(300)
        if p.locator("[role=dialog]").count(): s.click("Close", scope="[role=dialog]")
    step("notes", notes)
    def tags():
        s.go("/brand/roster")
        row("Cara Sharma").locator("button", has_text="Tags").click(); p.wait_for_timeout(600)
        print("   ", p.locator("[role=dialog]").inner_text()[:300].replace("\n"," | "))
        inp = p.locator("[role=dialog] input[type=text], [role=dialog] input:not([type])").first
        inp.fill("reels-star"); inp.press("Enter"); s.click("Save", scope="[role=dialog]"); p.wait_for_timeout(1000)
        print("   after", "reels-star" in s.text())
    step("tags", tags)
    def end():
        s.go("/brand/roster")
        row("Arjun Bose").locator("button", has_text="End").click(); p.wait_for_timeout(500)
        print("   ", p.locator("[role=dialog]").inner_text()[:400].replace("\n"," | "))
        d = p.locator("[role=dialog]")
        if d.locator("textarea").count(): d.locator("textarea").fill("Not a fit")
        if d.locator("select").count(): d.locator("select").first.select_option(index=1)
        d.locator("button", has_text=re.compile("End")).last.click(); p.wait_for_timeout(1500)
        print("   Arjun row:", "Arjun" in s.text(), s.text()[:300].replace("\n"," | "))
        s.click("Show ended"); p.wait_for_timeout(800); print("   with ended:", "Arjun" in s.text())
    step("end relationship", end)
    o = S(b, "olivia"); o.go("/brand/roster")
    def export():
        with o.page.expect_download(timeout=15000) as d: o.page.locator("main button", has_text="Export").first.click()
        print("   ", d.value.suggested_filename)
    step("export (olivia)", export)
    print(s.drain(), o.drain())
run(f)
