import sys
sys.path.insert(0, __file__.rsplit("\\",1)[0])
from bt_common import *
def step(name, fn):
    try:
        fn(); print("ok   ", name)
    except Exception as e:
        print("FAIL ", name, "::", str(e).splitlines()[0][:260])
def f(b):
    s = S(b, "riya"); p = s.page
    p.on("dialog", lambda d: d.accept("Genre food search") if d.type == "prompt" else d.accept())
    s.go("/brand/discover")
    def export():
        s.click("Lists"); p.wait_for_timeout(500)
        with p.expect_download(timeout=15000) as d:
            p.locator("button", has_text="Export").first.click()
        print("   download", d.value.suggested_filename)
        p.keyboard.press("Escape")
    step("list export", export)
    def saved():
        s.go("/brand/discover")
        s.click("Genre"); p.get_by_role("button", name="Food & Beverage", exact=True).click(); p.mouse.click(700,180); p.wait_for_timeout(500)
        s.click("Save search"); p.wait_for_timeout(1000)
        s.click("Saved searches"); p.wait_for_timeout(500)
        print("   saved menu:", p.inner_text("main")[:700].replace("\n"," | ")[-400:])
    step("save search", saved)
    def invite():
        s.go("/brand/discover")
        p.locator("main button", has_text="Invite").nth(0).click(); p.wait_for_timeout(1200)
        print("   invite dlg:", p.inner_text("body")[-700:].replace("\n"," | "))
        print("   btns", [b for b in s.buttons()][-6:])
        p.screenshot(path="C:/Users/sharm/AppData/Local/Temp/inv.png")
    step("invite", invite)
    def contact():
        p.keyboard.press("Escape"); s.go("/brand/discover")
        s.click("Contact owner"); p.wait_for_timeout(400)
        print("   menu:", p.locator("[role=menuitem]").all_inner_texts())
        p.locator("[role=menuitem]").first.click(); p.wait_for_timeout(800)
        print("   after:", p.inner_text("body")[-500:].replace("\n"," | "))
    step("contact owner", contact)
    print(s.drain())
run(f)
