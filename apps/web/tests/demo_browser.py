"""Browser check of every workspace page for the seeded demo personas.

Needs the local stack running: the API with DEMO_AUTH=true on the seeded local database, and the web
dev server with VITE_DEMO_MODE=true.

    apps/api/.venv/Scripts/python -m pip install playwright && apps/api/.venv/Scripts/python -m playwright install chromium
    apps/api/.venv/Scripts/python apps/web/tests/demo_browser.py [http://localhost:5173]

For each persona it signs in through the demo page, opens every page in that persona's navigation and
fails on page errors, console errors, failed API calls (other than expected 403/404 permission
checks) and empty renders. It also checks that seeded data, read from the API, appears on the page.
"""
import re
import sys

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173").rstrip("/")
# persona -> (home path, text that must appear somewhere in their workspace, pages to open)
BRAND_PAGES = ["dashboard", "discover", "briefs", "events", "roster", "deals", "calendar", "portfolio", "approvals", "team"]
CREATOR_PAGES = ["dashboard", "find-work", "invites", "network", "deals", "calendar", "profile", "team", "activity"]
PERSONAS = {
    "riya": ("brand", {"briefs": "Winter Citrus Launch", "deals": "Summer Cooler Reel deal", "discover": "Cara Sharma"}),
    "aman": ("brand", {"briefs": "Delhi Street Food Series", "events": "Creator Mixer Delhi", "deals": "Delhi Street Food Series: Farhan"}),
    "olivia": ("brand", {"approvals": "Diwali Gifting Series", "team": "Fiona Finance", "portfolio": "Sparkling water"}),
    "fiona": ("brand", {"deals": "Summer Cooler Reel deal"}),
    "viewer": ("brand", {"briefs": "Monsoon Launch (draft)"}),
    "branch-manager": ("brand", {"approvals": "Diwali Gifting Series"}),
    "cara": ("creator", {"deals": "Summer Cooler Reel deal", "team": "Max Manager", "calendar": "Shoot story set", "profile": "cara.creates"}),
    "farhan": ("creator", {"deals": "Delhi Street Food Series: Farhan", "find-work": "Winter Citrus Launch"}),
    "arjun": ("creator", {"invites": "Delhi Street Food Series"}),
    "max": ("brand", {}),  # first workspace is the Talent Desk agency; the creator manager workspace is a switch away
    "scheduler": ("brand", {}),  # also a Talent Desk coordinator; Cara's manager role is in the switcher
    "nia": ("creator", {"network": "Kabir Mehta"}),
    # Disputes, reviews and team administration (seed_disputes.py, seed_team.py, seed_creator_admin.py)
    "bela": ("brand", {"team": "kiran@lumen.example", "roster": "Vikram Sen"}),
    "tara": ("creator", {"deals": "Old Delhi Food Walk: Tara"}),
    "isha": ("creator", {"deals": "Monsoon Getaway Reels: Isha"}),
    "rohan": ("creator", {"deals": "Morning Workout Hydration: Rohan"}),
}
CRASH = re.compile(r"Something went wrong|Cannot read properties|is not a function|Unexpected Application Error", re.I)


def check_persona(browser, key, side, expectations):
    problems = []
    context = browser.new_context()
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" and "403" not in m.text and "404" not in m.text else None)

    def failed(response):
        if "/api/v1/" in response.url and response.status >= 400 and response.status not in (403, 404):
            errors.append(f"api {response.status}: {response.request.method} {response.url}")
    page.on("response", failed)

    page.goto(BASE + "/start")
    page.wait_for_selector("select", timeout=15000)
    page.select_option("select", key)
    page.click("text=Continue")
    page.wait_for_url(re.compile(rf"/{side}/dashboard"), timeout=20000)
    page.wait_for_selector("main", timeout=20000)

    nav = [a.get_attribute("href") for a in page.query_selector_all("aside nav a")]
    pages = BRAND_PAGES if side == "brand" else CREATOR_PAGES
    visited = []
    for name in pages:
        path = f"/{side}/{name}"
        if path not in nav:
            continue
        errors.clear()
        page.goto(BASE + path)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(300)
        body = page.inner_text("main") if page.query_selector("main") else page.inner_text("body")
        if CRASH.search(body) or len(body.strip()) < 20:
            problems.append(f"{path}: empty or crashed render: {body.strip()[:120]!r}")
        if "Loading workspace" in body:
            problems.append(f"{path}: stuck loading")
        want = expectations.get(name)
        if want and want not in body:
            problems.append(f"{path}: expected seeded text {want!r}")
        problems.extend(f"{path}: {e}" for e in errors)
        visited.append(name)
    # Open the first deal room, where most of the mapping happens.
    page.goto(BASE + f"/{side}/deals")
    page.wait_for_load_state("networkidle")
    link = page.query_selector(f"main a[href^='/{side}/deals/']")
    if link:
        errors.clear()
        link.click()
        page.wait_for_load_state("networkidle")
        for tab in ("Contract", "Deliverables", "Payments", "Activity", "Dispute", "Feedback & reviews", "People & access", "Chat"):
            button = page.locator("main button", has_text=tab).first
            if button.count() and button.is_enabled():
                button.click()
                page.wait_for_timeout(200)
                text = page.inner_text("main")
                if CRASH.search(text):
                    problems.append(f"deal room {tab}: crashed: {text[:120]!r}")
        body = page.inner_text("main")
        if CRASH.search(body):
            problems.append(f"deal room: crashed: {body[:120]!r}")
        problems.extend(f"deal room: {e}" for e in errors)
        visited.append("deal room")
    context.close()
    return visited, problems


def main():
    failures = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for key, (side, expectations) in PERSONAS.items():
            visited, problems = check_persona(browser, key, side, expectations)
            status = "ok" if not problems else f"{len(problems)} problem(s)"
            print(f"{key:15} {side:8} {status:14} pages: {', '.join(visited)}")
            for problem in problems:
                print("    -", problem)
            failures += len(problems)
        browser.close()
    print("PASS" if not failures else f"FAIL ({failures})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
