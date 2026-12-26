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
    p.on("dialog", lambda d: d.accept())
    s.go("/brand/dashboard")
    def bell():
        bt = p.get_by_role("button", name=re.compile("otification", re.I)).first
        print("   bell", bt.inner_text()[:10], bt.get_attribute("aria-label")); bt.click(); p.wait_for_timeout(1000)
        print("   ", p.inner_text("body")[-900:].replace("\n"," | "))
        btns = p.locator("[role=dialog] button, [role=menu] button, header ~ div button")
    step("bell", bell)
    def bell_actions():
        for name in ("Mark all read", "Mark all as read", "Read all"):
            if p.get_by_role("button", name=name).count(): p.get_by_role("button", name=name).first.click(); p.wait_for_timeout(1000); print("   marked via", name); break
        print("   ", p.get_by_role("button", name=re.compile("otification", re.I)).first.inner_text()[:10])
    step("bell mark read", bell_actions)
    def widgets():
        s.go("/brand/dashboard"); print("   ", s.buttons())
        # setup checklist items clickable?
        for t in ("Add branches", "Complete the company profile"):
            loc = p.get_by_text(t).first; print("   ", t, loc.evaluate("e=>e.closest('a')?.getAttribute('href')||e.closest('button')?.tagName||'text'"))
        for t in ("Needs your action",):
            print("   ", t, p.get_by_text(t).count())
    step("dashboard", widgets)
    print(s.drain())
run(f)
