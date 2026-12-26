import sys, os, tempfile, struct, zlib
sys.path.insert(0, __file__.rsplit("\\",1)[0])
from bt_common import *
def step(name, fn):
    try:
        fn(); print("ok   ", name)
    except Exception as e:
        print("FAIL ", name, "::", str(e).splitlines()[0][:300])
def png(path):
    def ch(t, d): c = struct.pack(">I", len(d)) + t + d; return c + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    raw = b"\x00\xff\x00\x00" * 4 * 1; raw = (b"\x00" + b"\xff\x00\x00" * 4) * 4
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b""))
def f(b):
    s = S(b, "olivia"); p = s.page
    s.go("/brand/portfolio")
    def details():
        vals = [(e.evaluate("e=>(e.closest('label')?.innerText||'').slice(0,20).replace(/\\n/g,' ')"), e.input_value()) for e in p.locator("main input:not([type=file]), main textarea").all()][:9]
        print("   ", vals)
        tag = p.locator("label:has-text('Tagline') input"); tag.fill("Citrus that refreshes")
        p.locator("label:has-text('Description') textarea").fill("Sparkling water and citrus coolers from Mumbai.")
        s.click("Save details"); p.wait_for_timeout(1500); print("   ", s.text()[:120].replace("\n"," | "))
    step("save details", details)
    def logo():
        path = os.path.join(tempfile.gettempdir(), "bt_logo.png"); png(path)
        p.locator("main input[type=file]").first.set_input_files(path); p.wait_for_timeout(5000)
        print("   ", s.text()[s.text().find("Logo and cover"):][:260].replace("\n"," | "))
    step("upload logo", logo)
    def section():
        p.locator("label:has-text('Title') input").last.fill("Our story"); p.locator("label:has-text('Text') textarea").last.fill("Founded for honest citrus.")
        s.click("Add section", exact=True); p.wait_for_timeout(1500); print("   ", s.text()[-300:].replace("\n"," | "))
    step("add section", section)
    def publish():
        s.click("Publish changes"); p.wait_for_timeout(2500); print("   ", s.text()[:200].replace("\n"," | "), s.buttons()[:5])
    step("publish", publish)
    def reviews():
        s.click("Reviews", exact=True); p.wait_for_timeout(1500); print("   ", s.text()[:900].replace("\n"," | ")); print("   ", s.buttons())
    step("reviews", reviews)
    print(s.drain())
run(f)
