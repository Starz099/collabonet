import sys, os, tempfile
sys.path.insert(0, __file__.rsplit("\\",1)[0])
from bt_common import *
src = open(__file__.rsplit("\\",1)[0] + "\\bt_deliverables.py", encoding="utf-8-sig").read().split("def f(b):")[0]
exec(src)
def submit_again(c, D, name):
    open_room(c, "creator", D, "Files and dates"); p = c.page
    pdf = os.path.join(tempfile.gettempdir(), name); open(pdf, "wb").write(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF")
    p.locator("input[type=file]").last.set_input_files(pdf)
    for i in range(12):
        p.wait_for_timeout(3000); open_room(c, "creator", D, "Files and dates")
        sb = p.locator("main button", has_text=re.compile("^Submit"))
        if sb.count() and sb.first.is_enabled(): break
    sb.first.click(); p.wait_for_timeout(1500)
def f(b):
    c = S(b, "rohan"); o = S(b, "riya"); p = o.page
    D = "Winter Citrus"
    for rnd in (1, 2):
        def req():
            o.go("/brand/deals"); p.locator("main a", has_text=D).first.click(); p.wait_for_timeout(1200); o.click("Deliverables", exact=True); p.wait_for_timeout(1000)
            o.click("Request changes"); p.wait_for_timeout(500)
            d = p.locator("[role=dialog], main textarea")
            print("   dialog:", p.inner_text("body")[-300:].replace("\n"," | "))
            p.locator("textarea").last.fill(f"Round {rnd}: tighten the intro"); 
            p.locator("[role=dialog] button", has_text=re.compile("^Send")).click(); p.wait_for_timeout(1500)
        step(f"request changes round {rnd}", req)
        step(f"creator resubmits {rnd}", lambda: submit_again(c, D, f"bt_r{rnd}.pdf"))
    def final():
        open_room(o, "brand", D, "Files and dates"); print("   ", o.buttons()[13:])
        o.click("Reject", exact=True); p = o.page; p.wait_for_timeout(500)
        p.locator("main textarea").last.fill("Final: does not meet the brief"); o.click("Reject deliverable"); p.wait_for_timeout(1800)
        t = o.text(); i = t.find("Three shorts"); print("   ", t[i:i+300].replace("\n"," | "))
    step("final reject", final)
    print(c.drain(), o.drain())
run(f)
