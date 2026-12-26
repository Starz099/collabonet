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
    p.on("dialog", lambda d: d.accept())
    def shortlist():
        s.go("/brand/briefs"); p.locator("main a", has_text="Winter Citrus").first.click(); p.wait_for_timeout(1000)
        s.click("Shortlist"); p.wait_for_timeout(1200)
        print("   ", [x for x in s.buttons() if "ortlist" in x], "Shortlisted by" in p.content())
        s.click("Shortlist" if False else "Shortlisted"); p.wait_for_timeout(1000) if p.locator("main button", has_text="Shortlisted").count() else None
    step("shortlist toggle", shortlist)
    def event_edit():
        s.go("/brand/events"); p.locator("main a", has_text="VIP Tasting").first.click(); p.wait_for_timeout(1000)
        s.click("Edit event"); p.wait_for_timeout(500)
        d = p.locator("[role=dialog]")
        print("   fields", d.locator("input,textarea,select").count())
        t = d.locator("input").first; t.fill("VIP Tasting Dinner"); d.locator("textarea").first.fill("Edited by browser test") if d.locator("textarea").count() else None
        s.click("Save", scope="[role=dialog]"); p.wait_for_timeout(1200)
        print("   open dialogs", p.locator("[role=dialog]").count(), s.text()[:140].replace("\n"," | "))
    step("event edit", event_edit)
    def invitees():
        s.click("Attendees & invitees"); p.wait_for_timeout(600)
        print("   ", s.text()[100:700].replace("\n"," | ")); print("   ", s.buttons())
        sel = p.locator("main select").first
        print("   options", sel.locator("option").all_inner_texts()[:6])
        sel.select_option(index=1); s.click("Invite", exact=True); p.wait_for_timeout(1200)
        print("   after", s.text()[100:600].replace("\n"," | "))
        s.click("Remove"); p.wait_for_timeout(1000)
        print("   removed", s.text()[100:500].replace("\n"," | "))
    step("invite list", invitees)
    def attendance():
        s.go("/brand/events"); p.locator("main a", has_text="Lumen Launch").first.click(); p.wait_for_timeout(1000)
        s.click("Attendees & invitees"); p.wait_for_timeout(600)
        print("   ", s.buttons())
        loc = p.locator("main button", has_text=re.compile("Attended|Mark attended|No-show|No show"))
        print("   att btns", loc.all_inner_texts())
        if loc.count() and loc.first.is_enabled(): loc.first.click(); p.wait_for_timeout(1000); print("   after", s.text()[100:500].replace("\n"," | "))
    step("attendance", attendance)
    def paid():
        s.click("Overview", exact=True); p.wait_for_timeout(500)
        print("   ", s.text()[:1800].replace("\n"," | "))
        print("   ", s.buttons())
    step("paid deal", paid)
    print(s.drain())
run(f)
