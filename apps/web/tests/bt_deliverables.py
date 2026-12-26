import sys, os, tempfile
sys.path.insert(0, __file__.rsplit("\\",1)[0])
from bt_common import *
def step(name, fn):
    try:
        fn(); print("ok   ", name)
    except Exception as e:
        print("FAIL ", name, "::", str(e).splitlines()[0][:300])
def open_room(s, side, deal, tab):
    s.go(f"/{side}/deals"); s.page.locator("main a", has_text=deal).first.click(); s.page.wait_for_timeout(1200)
    s.click("Deal room", exact=True); s.page.wait_for_timeout(800); s.click(tab, exact=True); s.page.wait_for_timeout(1500)
def f(b):
    c = S(b, "rohan"); r = S(b, "riya"); o = S(b, "olivia")
    for x in (c, r, o): x.page.on("dialog", lambda d: d.accept())
    D = "Winter Citrus Launch"
    def ext_request():
        open_room(c, "creator", D, "Files and dates"); p = c.page
        p.locator("input[type=datetime-local]").last.fill("2027-02-10T10:00"); p.locator("label:has-text('Reason') input").last.fill("Venue shoot moved again")
        c.click("Ask for more time"); p.wait_for_timeout(1500); print("   ", "Venue shoot moved again" in c.text())
    step("creator asks extension", ext_request)
    def ext_decide():
        open_room(o, "brand", D, "Files and dates"); print("   ", o.buttons()[13:])
        o.click("Agree to the new date"); o.page.wait_for_timeout(1500); print("   ", "accepted" in o.text())
    step("brand agrees extension", ext_decide)
    def upload_submit():
        open_room(c, "creator", D, "Files and dates"); p = c.page
        pdf = os.path.join(tempfile.gettempdir(), "bt_short.pdf"); open(pdf, "wb").write(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF")
        p.locator("input[type=file]").last.set_input_files(pdf); p.wait_for_timeout(3000)
        for i in range(10):
            sb = p.locator("main button", has_text=re.compile("Submit"))
            if sb.count() and sb.first.is_enabled(): break
            p.wait_for_timeout(3000); open_room(c, "creator", D, "Files and dates")
        print("   ", c.buttons()[13:])
        p.locator("main button", has_text=re.compile("Submit")).first.click(); p.wait_for_timeout(2000); print("   ", c.text()[c.text().find("Three shorts"):][:250].replace("\n"," | "))
    step("creator upload + submit", upload_submit)
    def brand_reject():
        open_room(r, "brand", D, "Files and dates"); print("   ", r.buttons()[13:])
        r.click("Reject", exact=True); p = r.page; p.wait_for_timeout(500)
        p.locator("main textarea").last.fill("Audio is too quiet in the second short"); r.click("Reject deliverable"); p.wait_for_timeout(1800)
        print("   ", r.text()[r.text().find("Three shorts"):][:300].replace("\n"," | "))
    step("brand rejects (changes)", brand_reject)
    print(c.drain(), r.drain(), o.drain())
run(f)

