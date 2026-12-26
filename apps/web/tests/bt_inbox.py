import sys, os, tempfile
sys.path.insert(0, __file__.rsplit("\\",1)[0])
from bt_common import *
def step(name, fn):
    try:
        fn(); print("ok   ", name)
    except Exception as e:
        print("FAIL ", name, "::", str(e).splitlines()[0][:300])
def f(b):
    s = S(b, "riya"); p = s.page
    s.go("/brand/inbox"); p.locator("a[href*='/brand/inbox/']").first.click(); p.wait_for_timeout(1500)
    menu = lambda: (p.get_by_role("button", name="Menu").first.click(), p.wait_for_timeout(300))
    def people():
        menu(); p.get_by_text("People in this chat").click(); p.wait_for_timeout(800)
        print("   ", p.locator("[role=dialog]").inner_text()[:500].replace("\n"," | "))
        sel = p.locator("[role=dialog] select")
        if sel.count() and sel.first.locator("option").count() > 1:
            sel.first.select_option(index=1); s.click("Add", scope="[role=dialog]"); p.wait_for_timeout(1000)
            print("   after add", p.locator("[role=dialog]").inner_text()[:400].replace("\n"," | "))
            rm = p.locator("[role=dialog] button", has_text="Remove")
            if rm.count(): rm.last.click(); p.wait_for_timeout(1000); print("   removed")
        (p.keyboard.press("Escape"), p.wait_for_timeout(300), p.locator("[role=dialog] button", has_text="Close").first.click() if p.locator("[role=dialog]").count() else None)
    step("participants", people)
    def summary():
        menu(); p.get_by_text("AI summary").click(); p.wait_for_timeout(1000)
        print("   ", p.locator("[role=dialog]").inner_text()[:400].replace("\n"," | "))
        (p.keyboard.press("Escape"), p.wait_for_timeout(300), p.locator("[role=dialog] button", has_text="Close").first.click() if p.locator("[role=dialog]").count() else None)
    step("ai summary", summary)
    def pdf():
        menu()
        with p.expect_download(timeout=30000) as d: p.get_by_text("Export chat as PDF").click()
        print("   ", d.value.suggested_filename)
    step("pdf export", pdf)
    def propose():
        menu(); p.get_by_text("Propose contract").click(); p.wait_for_timeout(2000); print("   ", p.url, "|", s.text()[:150].replace("\n"," | "))
    step("propose contract", propose)
    def upload():
        s.go("/brand/inbox"); p.locator("a[href*='/brand/inbox/']").first.click(); p.wait_for_timeout(1200)
        pdfp = os.path.join(tempfile.gettempdir(), "bt_chat.pdf"); open(pdfp,"wb").write(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF")
        inp = p.locator("input[type=file]").first
        inp.set_input_files(pdfp); p.wait_for_timeout(2500)
        print("   ", p.inner_text("body")[-300:].replace("\n"," | "))
        p.get_by_role("button", name="Send", exact=True).last.click(); p.wait_for_timeout(1500)
    step("file upload", upload)
    def download():
        for i in range(10):
            if p.get_by_text("bt_chat.pdf").count() and p.locator("button, a", has_text="Download").count(): break
            p.wait_for_timeout(3000); p.reload(); p.wait_for_load_state("networkidle")
        print("   ", p.inner_text("body")[-300:].replace("\n"," | "))
        with p.context.expect_page(timeout=15000) as pg: p.locator("button, a", has_text="Download").last.click()
        print("   popup", pg.value.url[:60])
    step("download after scan", download)
    def review():
        s.go("/brand/inbox"); p.get_by_text("Review a thread").click(); p.wait_for_timeout(800)
        print("   ", p.locator("[role=dialog]").inner_text()[:400].replace("\n"," | "))
        p.locator("[role=dialog] textarea").fill("Quality check for a complaint")
        p.locator("[role=dialog] button", has_text="Open").first.click(); p.wait_for_timeout(1500)
        print("   ", p.url, p.inner_text("body")[:200].replace("\n"," | "))
    step("review thread not in", review)
    print(s.drain())
run(f)

