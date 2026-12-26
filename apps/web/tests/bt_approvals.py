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
    p.on("response", lambda x: print("  RESP", x.status, x.request.method, x.url.split("/api/")[1][:70], x.text()[:150] if x.status>=400 else "") if "/api/" in x.url and x.request.method not in ("GET",) and "demo" not in x.url else None)
    def policy():
        s.go("/brand/approvals"); s.click("Policy", exact=True); p.wait_for_timeout(800)
        inp = p.locator("main input[type=number]").first; inp.fill("60000"); s.click("Save policy"); p.wait_for_timeout(1500); print("   ", s.text()[-120:].replace("\n"," | "))
        inp.fill("0"); s.click("Save policy"); p.wait_for_timeout(1200)
    step("policy save", policy)
    def approve():
        s.go("/brand/approvals"); s.click("Approve", exact=True); p.wait_for_timeout(1500); print("   ", s.text()[:400].replace("\n"," | "))
        s.click("Decided", exact=True); p.wait_for_timeout(800); print("   decided:", s.text()[200:600].replace("\n"," | "))
    step("approve pending", approve)
    def team():
        s.go("/brand/team"); print("   ", s.text()[:600].replace("\n"," | ")); print("   ", s.buttons())
    step("team", team)
    print(s.drain())
run(f)
