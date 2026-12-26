import sys, os, tempfile
sys.path.insert(0, __file__.rsplit("\\",1)[0])
from bt_common import *
def step(name, fn):
    try:
        fn(); print("ok   ", name)
    except Exception as e:
        print("FAIL ", name, "::", str(e).splitlines()[0][:300])
def dlg(p): return p.locator("[role=dialog]")
def f(b):
    s = S(b, "riya"); p = s.page
    p.on("dialog", lambda d: d.accept())
    s.go("/brand/briefs")
    def create():
        s.click("New brief"); d = dlg(p)
        d.locator("label:has-text('Title') input").first.fill("BT Draft Brief")
        d.locator("textarea").fill("Browser test brief")
        d.locator("input[placeholder='2 reels, 1 story set']").fill("1 reel, 1 story")
        d.locator("input[type=number]").first.fill("12000")
        d.locator("input[type=date]").fill("2027-03-01")
        d.locator("input[type=checkbox]").first.check()
        d.locator("button", has_text="Save draft").click(); p.wait_for_timeout(1500)
        p.locator("main a", has_text="BT Draft Brief").first.click(); p.wait_for_timeout(1000); print("   url", p.url)
    step("create draft", create)
    def edit():
        print("   btns", s.buttons())
        s.click("Edit draft"); d = dlg(p); p.wait_for_timeout(800)
        d.locator("input").first.fill("BT Draft Brief edited")
        s.click("Save", scope="[role=dialog]"); p.wait_for_timeout(1200)
        print("   title", "edited" in s.text(), s.text()[:80].replace("\n"," | "))
    step("edit draft", edit)
    def attach():
        s.click("Overview", exact=True)
        pdf = os.path.join(tempfile.gettempdir(), "bt_note.pdf"); open(pdf,"wb").write(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF")
        p.locator("main input[type=file]").set_input_files(pdf); p.wait_for_timeout(3000)
        print("   files:", s.text()[s.text().find("Files"):][:120].replace("\n"," | "))
    step("attach file", attach)
    def attach_dl():
        for i in range(12):
            if p.locator("main button", has_text="Download").count(): break
            p.wait_for_timeout(3000); p.reload(); p.wait_for_load_state("networkidle"); s.click("Overview", exact=True)
        print("   files:", s.text()[s.text().find("Files"):][:120].replace("\n"," | "))
        with p.context.expect_page(timeout=15000) as pg: p.locator("main button", has_text="Download").first.click()
        n = pg.value; p.wait_for_timeout(1500); print("   opened", n.url[:70])
    step("attachment download", attach_dl)
    def dup():
        
        s.click("Duplicate"); p.wait_for_timeout(1500); print("   url", p.url, s.text()[:100].replace("\n"," | "))
    step("duplicate", dup)
    def delete():
        s.click("Delete draft"); p.wait_for_timeout(400)
        print("   confirm:", p.inner_text("body")[-250:].replace("\n"," | "))
        p.locator("[role=dialog] button", has_text=re.compile("Delete")).last.click(); p.wait_for_timeout(1500)
        print("   url", p.url)
    step("delete draft", delete)
    print(s.drain())
run(f)







