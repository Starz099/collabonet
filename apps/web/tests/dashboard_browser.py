"""Browser test of the brand, agency and creator dashboards against the API and a seeded local database.

Read-only: it clicks every button and link on each dashboard, hovers the widgets, checks the headline
numbers against the API, and fails on page errors or server errors.

    apps/api/.venv/Scripts/python apps/web/tests/dashboard_browser.py [http://localhost:5173] [--shots DIR]
"""
import re
import sys

from playwright.sync_api import sync_playwright

args = sys.argv[1:]
VERBOSE = "--verbose" in args
SHOTS = args[args.index("--shots") + 1] if "--shots" in args else None
BASE = (args[0] if args and not args[0].startswith("--") else "http://localhost:5173").rstrip("/")
API = "http://localhost:8000/api/v1"
PERSONAS = ["olivia", "branch-manager", "bela", "aman", "fiona", "viewer", "kiran.lumen", "max", "northwind",
            "cara", "rohan", "nisha", "scheduler", "negotiator"]
BAD_TEXT = re.compile(r"Access denied|Page not found|Could not load|Resource unavailable|Something went wrong", re.I)
CLICKABLE = "main button:visible, main a[href]:visible"

failures = []
totals = {"clicks": 0, "hovers": 0, "numbers": 0}


def fail(who, message):
    failures.append(f"{who}: {message}")
    print("  FAIL", message)


def ready(page):
    page.wait_for_selector("[data-testid=dashboard-widgets]", timeout=30000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)  # entry animations


def describe(el):
    return el.evaluate("e => (e.getAttribute('aria-label') || e.innerText || e.getAttribute('href') || e.tagName).replace(/\\s+/g,' ').slice(0,70)")


def dialog_ok(who, page, name):
    dialog = page.get_by_role("dialog")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(250)
    if dialog.get_by_role("alert").count() or BAD_TEXT.search(dialog.inner_text()):
        fail(who, f"dialog from '{name}' shows an error: {dialog.inner_text()[:200]}")
    if not dialog.locator("li, p").count():
        fail(who, f"dialog from '{name}' is empty")
    page.keyboard.press("Escape")
    dialog.wait_for(state="hidden", timeout=5000)


def click_everything(who, page, home):
    count = page.locator(CLICKABLE).count()
    for i in range(count):
        items = page.locator(CLICKABLE)
        try:
            items.nth(count - 1).wait_for(timeout=4000)  # server widgets arrive after the first paint
        except Exception:  # noqa: BLE001
            pass
        if i >= items.count():
            fail(who, f"control {i} disappeared (had {count})")
            break
        el = items.nth(i)
        name = describe(el)
        state = el.evaluate("e => ({pressed: e.getAttribute('aria-pressed'), popup: e.getAttribute('aria-haspopup'), tag: e.tagName})")
        label = el.get_attribute("aria-label") or ""
        before = page.url
        totals["clicks"] += 1
        if VERBOSE:
            print("    click", i, name, flush=True)
        try:
            if label.startswith("Notifications"):
                el.click()
                page.wait_for_load_state("networkidle")
                if not page.get_by_text(re.compile("Mark all read|No notifications|all caught up|Unread only", re.I)).count():
                    fail(who, "bell did not open the notification list")
                page.keyboard.press("Escape")
                continue
            # Card overlays sit under the chart buttons, so click near the top-left corner.
            el.click(position={"x": 8, "y": 8} if label.endswith("Show details") else None, timeout=5000)
            page.wait_for_timeout(150)
            if page.get_by_role("dialog").count():
                dialog_ok(who, page, name)
            elif page.url != before:
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(250)
                text = page.locator("body").inner_text()
                if BAD_TEXT.search(text):
                    fail(who, f"'{name}' -> {page.url} shows: {BAD_TEXT.search(text).group(0)}")
                page.goto(BASE + home) if page.url.split("?")[0] == before else page.go_back()
                ready(page)
            elif label and page.locator("[data-testid^=readout-]", has_text=label).count():
                pass  # chart button wrote its value into the card
            elif state["pressed"] is not None:
                if page.locator(CLICKABLE).nth(i).get_attribute("aria-pressed") != "true":
                    fail(who, f"'{name}' did not become selected")
                # Go back to the first pill so later controls see the whole company again.
                pills = page.locator("[aria-label='Branch view'] button")
                if pills.count():
                    pills.first.click()
                    page.wait_for_timeout(150)
            elif page.locator("[data-testid^=readout-]", has_text=label).count() or (label and page.get_by_text(label, exact=True).count()):
                pass  # chart button wrote its value into the card
            elif state["tag"] == "A" and before.endswith(el.get_attribute("href") or "-"):
                pass
            else:
                fail(who, f"'{name}' did nothing")
        except Exception as error:  # noqa: BLE001 - report and carry on with the next control
            fail(who, f"'{name}' could not be used: {str(error).splitlines()[0]}")
            page.goto(BASE + home)
            ready(page)
    # Leave the branch filter on the first pill for the later checks.
    pills = page.locator("[aria-label='Branch view'] button")
    if pills.count():
        pills.first.click()
    return count


def hover_everything(who, page):
    tracker = page.get_by_test_id("event-tracker")
    if tracker.count():
        tracker.hover()
        if page.locator("[data-testid=spotlight] [role=tooltip]:visible").count():
            fail(who, "the event tracker shows a hover tooltip")
    for chart in page.locator("[data-testid^=widget-] [role=group] button").all():
        totals["hovers"] += 1
        chart.hover()
        want = chart.get_attribute("aria-label")
        card = chart.locator("xpath=ancestor::article")
        if card.locator("[data-testid^=readout-]").inner_text().strip().lower() != want.strip().lower():
            fail(who, f"hovering '{want}' did not show it")
    tips = page.locator("main [role=tooltip]")
    for i in range(tips.count()):
        totals["hovers"] += 1
        host = tips.nth(i).locator("xpath=..")
        host.hover()
        if not tips.nth(i).is_visible():
            fail(who, f"tooltip '{tips.nth(i).text_content()}' did not appear on hover")
    for card in page.locator("[data-testid^=widget-] > button").all():
        if not card.get_attribute("title"):
            fail(who, "a widget has no hover text")


def check_numbers(who, page, token):
    def get(path):
        r = page.request.get(API + path, headers={"Authorization": token})
        return r.json() if r.ok else None

    def shown(key):
        loc = page.get_by_test_id(f"value-{key}")
        return int(loc.inner_text()) if loc.count() else None

    def same(label, got, want):
        totals["numbers"] += 1
        if got != want:
            fail(who, f"{label}: dashboard shows {got}, API says {want}")

    account = get("/account")
    side = "creator" if "/creator/" in page.url else "brand"
    workspace = next(w for w in account["user"]["workspaces"] if w["side"] == side)
    base = workspace["id"]
    if "/creator/" in page.url:
        for key, path, field, keep in (
                ("active", "deals?limit=100", "deals", lambda x: x["status"] == "active"),
                ("invites", "invitations?limit=100", "invitations", lambda x: x["status"] == "invited"),
                ("applications", "applications", "applications", lambda x: True)):
            data = get(f"/creators/{base}/{path}")
            if data is not None:
                same(key, shown(key), len([x for x in data[field] if keep(x)]))
    elif "/agency/" in page.url:
        data = get(f"/organizations/{base}/agency/dashboard")
        for m in data["metrics"] if data else []:
            if shown(m["key"]) is not None:
                same(m["key"], shown(m["key"]), m["value"])
                if m["listable"] and m["value"] <= 50:
                    rows = get(f"/organizations/{base}/agency/dashboard/{m['key']}/items")["items"]
                    same(f"{m['key']} list", len(rows), m["value"])
    else:
        for key, path, field, status in (
                ("active", "deals?limit=100", "deals", "active"),
                ("funding", "deals?limit=100", "deals", "pending_funding"),
                ("applicants", "applications", "applications", "applied")):
            data = get(f"/organizations/{base}/{path}")
            if data is not None:
                same(key, shown(key), len([x for x in data[field] if x["status"] == status]))


def run(browser, who):
    context = browser.new_context(viewport={"width": 1600, "height": 1000})
    page = context.new_page()
    seen = {"token": None}
    errors = []
    page.on("pageerror", lambda e: errors.append(f"page error: {e}"))
    page.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text and errors.append(f"console: {m.text[:200]}"))
    page.on("response", lambda r: r.status >= 500 and errors.append(f"HTTP {r.status} {r.url}"))
    page.on("request", lambda r: r.headers.get("authorization") and seen.update(token=r.headers["authorization"]))
    print(who)
    try:
        page.goto(BASE + "/start")
        page.wait_for_selector("select", timeout=20000)
        page.select_option("select", who)
        page.click("text=Continue")
        page.wait_for_url(re.compile(r"/(brand|creator|agency)/dashboard"), timeout=20000)
        home = "/" + page.url.split("/", 3)[3]
        ready(page)
        if SHOTS:
            page.screenshot(path=f"{SHOTS}/{who}.png")
        check_numbers(who, page, seen["token"])
        hover_everything(who, page)
        n = click_everything(who, page, home)
        print(f"  {home}: {n} controls")
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(400)
        wide = page.evaluate("() => { const s = document.querySelector('main > div.overflow-y-auto'); return s.scrollWidth - s.clientWidth; }")
        if wide > 2:
            fail(who, f"dashboard scrolls sideways by {wide}px on a phone")
        if SHOTS:
            page.screenshot(path=f"{SHOTS}/{who}-phone.png")
    except Exception as error:  # noqa: BLE001
        fail(who, f"stopped: {str(error).splitlines()[0]} at {page.url}")
        if SHOTS:
            page.screenshot(path=f"{SHOTS}/{who}-error.png")
    for e in sorted(set(errors)):
        fail(who, e)
    context.close()


with sync_playwright() as p:
    browser = p.chromium.launch()
    for persona in (args[args.index("--only") + 1].split(",") if "--only" in args else PERSONAS):
        run(browser, persona)
    browser.close()

print(f"\n{totals['clicks']} clicks, {totals['hovers']} hovers, {totals['numbers']} numbers checked, {len(failures)} failures")
for f in failures:
    print(" -", f)
sys.exit(1 if failures else 0)
