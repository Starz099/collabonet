import sys
sys.path.insert(0, __file__.rsplit("\\",1)[0])
from bt_common import *
def step(name, fn):
    try:
        fn(); print("ok   ", name)
    except Exception as e:
        print("FAIL ", name, "::", str(e).splitlines()[0][:260])
def f(b):
    r = S(b, "riya"); p = r.page
    a = S(b, "aman")
    r.go("/brand/discover")
    def send_invite():
        p.locator("main button", has_text="Invite").nth(0).click(); p.wait_for_timeout(800)
        p.locator("select").last.select_option(index=1)
        p.locator("button", has_text="Send invite").click(); p.wait_for_timeout(1500)
        print("   ", p.inner_text("body")[-300:].replace("\n"," | "))
    step("send invite", send_invite)
    def handoff():
        r.go("/brand/discover")
        r.click("Contact owner")
        p.locator("[role=menuitem]", has_text="Request handoff").click(); p.wait_for_timeout(500)
        p.locator("textarea, input[placeholder*=eason]").last.fill("Brief fit for Mumbai launch")
        p.locator("button", has_text=re.compile("^Send$")).click(); p.wait_for_timeout(1500)
        print("   ", p.inner_text("body")[-250:].replace("\n"," | "))
    step("request handoff", handoff)
    def approve():
        a.go("/brand/discover")
        print("   panel:", a.text()[:700].replace("\n"," | "))
        a.click("Approve"); a.page.wait_for_timeout(1500)
        print("   after:", a.text()[:500].replace("\n"," | "))
    step("owner approves", approve)
    def sees():
        r.go("/brand/discover")
        print("   ", [t for t in p.locator("main").inner_text().split("\n") if "Arjun" in t or "Engaged" in t][:6])
    step("requester sees", sees)
    print(r.drain(), a.drain())
run(f)
