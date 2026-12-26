"""Shared helpers for brand browser tests."""
import re, sys
from playwright.sync_api import sync_playwright
BASE = "http://localhost:5173"

class S:
    def __init__(self, browser, key):
        self.key = key
        self.ctx = browser.new_context(accept_downloads=True, viewport={"width":1400,"height":1000})
        self.page = self.ctx.new_page()
        self.errors = []
        p = self.page
        p.on("pageerror", lambda e: self.errors.append(f"pageerror: {e}"))
        p.on("console", lambda m: self.errors.append(f"console: {m.text[:200]}") if m.type == "error" and "403" not in m.text and "404" not in m.text else None)
        def resp(r):
            if "/api/" in r.url and r.status >= 400 and r.status not in (403, 404):
                self.errors.append(f"api {r.status} {r.request.method} {r.url.split('/api/')[1][:90]}")
        p.on("response", resp)
        p.goto(BASE + "/start"); p.wait_for_selector("select", timeout=15000)
        p.select_option("select", key); p.click("text=Continue")
        p.wait_for_url(re.compile(r"/(brand|creator)/dashboard"), timeout=20000)
    def go(self, path):
        self.page.goto(BASE + path); self.page.wait_for_load_state("networkidle"); self.page.wait_for_timeout(300)
    def text(self):
        return self.page.inner_text("main") if self.page.query_selector("main") else self.page.inner_text("body")
    def buttons(self):
        out = []
        for b in self.page.locator("main button, main a[role=button]").all():
            try:
                if b.is_visible():
                    out.append(("-" if b.is_disabled() else "") + (b.inner_text().strip().replace("\n"," ")[:40] or b.get_attribute("aria-label") or "?"))
            except Exception: pass
        return out
    def click(self, text, scope="main", exact=False, nth=0):
        loc = self.page.locator(f"{scope} button", has_text=re.compile(f"^{re.escape(text)}$") if exact else text)
        loc.nth(nth).click(); self.page.wait_for_timeout(400)
    def drain(self):
        e = list(self.errors); self.errors.clear(); return e

def run(fn):
    with sync_playwright() as p:
        b = p.chromium.launch()
        fn(b)
        b.close()
