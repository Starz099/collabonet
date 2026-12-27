"""Read-only UI smoke run: signs in as demo personas, opens every sidebar route
and the first deal, and reports page errors, failed API calls and missing <main>.

Usage (dev server on :5173, API on :8000, demo mode on):
    apps/api/.venv/Scripts/python.exe apps/web/tests/ui_smoke_browser.py [screenshot_dir]
Exits 1 when any route raises a page error or renders without <main>.
"""
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://localhost:5173"
PERSONAS = ["olivia", "aman", "farhan", "max"]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None


def visit(page, path, errors, label):
    page.goto(BASE + path)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(400)
    if not page.query_selector("main"):
        errors.append(f"{label} {path}: no <main>")
    if OUT:
        name = re.sub(r"[^a-z0-9]+", "_", f"{label}{path}".lower()).strip("_")
        page.screenshot(path=str(OUT / f"{name}.png"), full_page=False)


def run_persona(browser, key, failures):
    ctx = browser.new_context(viewport={"width": 1400, "height": 1000})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))

    def resp(r):
        if "/api/" in r.url and r.status >= 500:
            errors.append(f"api {r.status} {r.request.method} {r.url.split('/api/')[1][:90]}")

    page.on("response", resp)
    page.goto(BASE + "/start")
    page.wait_for_selector("select", timeout=15000)
    page.select_option("select", key)
    page.click("text=Continue")
    page.wait_for_url(re.compile(r"/(brand|creator|agency)/dashboard"), timeout=20000)
    page.wait_for_load_state("networkidle")

    hrefs = []
    for a in page.locator("aside nav a[href]").all():
        h = a.get_attribute("href")
        if h and h.startswith("/") and h not in hrefs:
            hrefs.append(h)
    for h in hrefs:
        before = len(errors)
        visit(page, h, errors, key)
        status = "FAIL" if len(errors) > before else "ok  "
        print(f"{status} {key:8} {h}")

    deals = [h for h in hrefs if h.endswith("/deals")]
    if deals:
        page.goto(BASE + deals[0])
        page.wait_for_load_state("networkidle")
        link = page.locator(f"main a[href^='{deals[0]}/']").first
        if link.count():
            target = link.get_attribute("href")
            before = len(errors)
            visit(page, target, errors, key)
            print(f"{'FAIL' if len(errors) > before else 'ok  '} {key:8} {target}")
    for e in errors:
        failures.append(f"{key}: {e}")
    ctx.close()


def main():
    if OUT:
        OUT.mkdir(parents=True, exist_ok=True)
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for key in PERSONAS:
            try:
                run_persona(browser, key, failures)
            except Exception as exc:  # sign-in or navigation broke
                failures.append(f"{key}: {str(exc).splitlines()[0][:200]}")
        browser.close()
    print(f"\n{len(failures)} problem(s)")
    for f in failures:
        print("  ", f)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
