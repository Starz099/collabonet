"""Browser test of the creator side: creators, their managers and the new screens, clicked through.

Needs the local stack (API with DEMO_AUTH=true on a freshly seeded local database, web dev server with
VITE_DEMO_MODE=true, MinIO, ClamAV and the job caller). It changes data, so reseed after a run.

    apps/api/.venv/Scripts/python apps/web/tests/creator_browser.py [http://localhost:5173] [only-substring]

Every step runs in its own try block so one run lists every broken flow. Each session records page errors,
console errors and failed API calls other than 403/404 (expected permission refusals) and reports them.
"""
import base64
import re
import sys
import time
import traceback

from playwright.sync_api import expect, sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 and sys.argv[1].startswith("http") else "http://localhost:5173").rstrip("/")
ONLY = next((a for a in sys.argv[1:] if not a.startswith("http")), "")
T = 20000
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
RUN = str(int(time.time()) % 100000)


class Session:
    def __init__(self, browser, key, workspace=None):
        self.key = key
        self.context = browser.new_context()
        self.page = self.context.new_page()
        self.errors = []
        self.api = []
        p = self.page
        p.on("pageerror", lambda e: self.errors.append(f"pageerror: {e}"))
        p.on("console", lambda m: self.errors.append(f"console: [{self.page.url.replace(BASE, '')}] {m.text[:200]} {[a.json_value() for a in m.args[1:2]]}")
             if m.type == "error" and "403" not in m.text and "404" not in m.text else None)
        p.on("response", self._response)
        p.goto(BASE + "/start")
        p.wait_for_selector("select", timeout=T)
        p.select_option("select", key)
        p.click("text=Continue")
        p.wait_for_url(re.compile(r"/(brand|creator)/dashboard"), timeout=T)
        p.wait_for_selector("main", timeout=T)
        if workspace:
            self.switch(workspace)

    def _response(self, r):
        if "/api/v1/" in r.url and r.status >= 400:
            self.api.append((r.status, r.request.method, r.url.split("/api/v1/")[1][:90]))
            if r.status not in (403, 404):
                self.errors.append(f"api {r.status}: {r.request.method} {r.url.split('/api/v1/')[1][:90]}")

    def switch(self, name):
        sel = self.page.locator("aside select").first
        value = sel.locator("option", has_text=name).first.get_attribute("value")
        sel.select_option(value=value)
        self.page.wait_for_url(re.compile(r"/creator/"), timeout=T)
        self.page.wait_for_load_state("networkidle")

    def go(self, path):
        self.page.goto(BASE + path)
        self.page.wait_for_load_state("networkidle")
        if "/inbox" not in path:  # the inbox renders without a main landmark
            self.page.wait_for_selector("main", timeout=T)

    def text(self):
        return self.page.inner_text("main")

    def btn(self, name, scope="main", exact=False):
        return self.page.locator(scope).get_by_role("button", name=name, exact=exact).first

    def click(self, name, scope="main", exact=False):
        self.btn(name, scope, exact).click()

    def toast(self, pattern, timeout=T):
        expect(self.page.get_by_text(re.compile(pattern, re.I)).first).to_be_visible(timeout=timeout)

    def tab(self, name):
        self.page.locator("main button", has_text=name).first.click()
        self.page.wait_for_timeout(250)

    def open_deal(self, title, tab=None):
        self.go("/creator/deals")
        self.page.locator("main a", has_text=title).first.click()
        self.page.wait_for_load_state("networkidle")
        if tab:
            self.tab(tab)

    def disabled(self, name, scope="main"):
        b = self.page.locator(scope).get_by_role("button", name=name).first
        return b.count() > 0 and b.is_disabled()


results = []


def step(name, fn):
    if ONLY and ONLY.lower() not in name.lower():
        return
    try:
        fn()
        print(f"ok    {name}", flush=True)
        results.append((name, None))
    except Exception as e:  # keep going so one run shows every broken flow
        msg = str(e).strip().splitlines()
        frames = [f for f in traceback.extract_tb(e.__traceback__) if f.filename.endswith("creator_steps.py")]
        where = f" [creator_steps.py:{frames[-1].lineno}]" if frames else ""
        print(f"FAIL  {name}{where}: {' | '.join(msg[:3])[:300]}", flush=True)
        results.append((name, str(e)))


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        s = {}

        def as_(key, workspace=None):
            k = (key, workspace)
            if k not in s:
                s[k] = Session(browser, key, workspace)
            return s[k]

        try:
            import creator_steps
        except ImportError:
            sys.path.insert(0, __file__.rsplit("tests", 1)[0] + "tests")
            import creator_steps
        creator_steps.register(step, as_, sys.modules[__name__])
        print("--- console/API problems per session")
        bad = 0
        for (key, ws), sess in s.items():
            label = f"{key}{'@' + ws if ws else ''}"
            if sess.errors:
                bad += len(sess.errors)
                print(f"  {label}: {len(sess.errors)} problem(s)")
                for e in sess.errors[:8]:
                    print("     -", e)
            refused = sorted({f"{m} {u.split('?')[0]} -> {c}" for c, m, u in sess.api})
            if refused:
                print(f"  {label}: refused calls (403/404 ok if expected): {refused[:6]}")
        browser.close()
    failed = [r for r in results if r[1]]
    print("PASS" if not failed and not bad else f"FAIL ({len(failed)} steps, {bad} session problems)")
    return 1 if failed or bad else 0


if __name__ == "__main__":
    sys.exit(main())



