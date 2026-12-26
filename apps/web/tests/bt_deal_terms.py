import sys
sys.path.insert(0, __file__.rsplit("\\",1)[0])
from bt_common import *
def step(name, fn):
    try:
        fn(); print("ok   ", name)
    except Exception as e:
        print("FAIL ", name, "::", str(e).splitlines()[0][:300])
def opendeal(s, title, tab=None):
    s.go("/brand/deals"); s.page.locator("main a", has_text=title).first.click(); s.page.wait_for_timeout(1200)
    if tab: s.click(tab, exact=True); s.page.wait_for_timeout(900)
def f(b):
    r = S(b, "riya"); p = r.page
    D = "Summer Cooler Reel Campaign"
    def terms():
        opendeal(r, D, "Contract"); r.click("Edit and send to creator"); p.wait_for_timeout(600)
        d = p.locator("[role=dialog]")
        d.locator("label:has-text('Exclusivity') input").first.fill("Rival soda brands")
        d.locator("label:has-text('Days') input").fill("30")
        d.locator('input[type=checkbox]').first.check()
        d.locator("select").select_option(index=1)
        d.locator("label:has-text('Cancellation fee') input").fill("10")
        d.locator("label:has-text('Cancellation terms') textarea").fill("Ten percent if cancelled within 7 days")
        d.locator('input[type=checkbox]').last.check()
        d.locator("button", has_text="Send to the creator").click(); p.wait_for_timeout(2500)
        print("   dlg open:", p.locator("[role=dialog]").count(), r.text()[:200].replace("\n"," | "))
    step("edit terms + confidential + send", terms)
    def seeterms(k, expect):
        def inner():
            s = S(b, k); opendeal(s, D, "Deal room"); s.click("Contract terms", exact=True); p.wait_for_timeout(100); s.page.wait_for_timeout(1200)
            t = s.text(); i = t.find("Ledger, refunds, invoices")+25; print("   ", k, "|", t[i:i+500].replace("\n"," | ")); print("   ", s.drain())
        step(f"terms as {k}", inner)
    for k in ("olivia", "riya", "fiona", "viewer", "bela"): seeterms(k, None)
    print(r.drain())
run(f)

