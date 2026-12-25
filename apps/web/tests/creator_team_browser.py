"""Browser check of creator roles and managers (flow v3 sections 6.4, 9.5, 11, 16, 17).

Needs the local stack: the API with DEMO_AUTH=true on a freshly seeded local database (python -m db.seed,
which loads the extras) and the web dev server with VITE_DEMO_MODE=true pointing at that API.

    apps/api/.venv/Scripts/python apps/web/tests/creator_team_browser.py [http://localhost:5173]

It changes the database (a new role, an invite, an access request, a queued and approved application),
so run it on a throwaway seed. Steps:
  1. Esha (seeded) sees her pending invite to manage Farhan, with the role's permission labels.
  2. Farhan builds a role from a catalog template and invites Dev into it with Ask me first on.
  3. Dev accepts from the shell notice and lands in Farhan's workspace with the "Acting as" banner.
  4. Inside the role: an allowed action (a calendar task) works; a locked item shows 🔒 with Request access,
     which is sent; a binding action (applying to a brief) is queued for Farhan instead of failing.
  5. Farhan approves it in "Waiting for you" and the action is carried out.
"""
import re
import sys
import time

from playwright.sync_api import expect, sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173").rstrip("/")
ROLE = f"Phase 6 Desk {int(time.time()) % 100000}"
MANAGER_EMAIL = "dev@creators.example"
TEMPLATE = "Negotiator"  # a creator template seeded in role_templates
TIMEOUT = 20000


class Watch:
    """Page errors, console errors and failed API calls (403/404 are expected permission answers)."""

    def __init__(self, page):
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: self.errors.append(f"console: {m.text}")
                if m.type == "error" and "403" not in m.text and "404" not in m.text else None)
        page.on("response", lambda r: self.errors.append(f"api {r.status}: {r.request.method} {r.url}")
                if "/api/v1/" in r.url and r.status >= 400 and r.status not in (403, 404) else None)


def sign_in(page, key):
    page.goto(BASE + "/start")
    page.wait_for_selector("select", timeout=TIMEOUT)
    page.select_option("select", key)
    page.click("text=Continue")
    page.wait_for_url(re.compile(r"/(creator|brand)/dashboard"), timeout=TIMEOUT)
    page.wait_for_selector("main", timeout=TIMEOUT)


def toast(page, pattern):
    expect(page.get_by_text(re.compile(pattern))).to_be_visible(timeout=TIMEOUT)


def step(name):
    print(f"- {name}", flush=True)


def run(browser):
    context = browser.new_context()
    page = context.new_page()
    watch = Watch(page)

    step("Esha sees the seeded invite to manage Farhan")
    sign_in(page, "esha")
    notice = page.get_by_test_id("manager-invite-notice")
    expect(notice).to_be_visible(timeout=TIMEOUT)
    notice.get_by_role("button", name=re.compile("Review")).click()
    card = page.get_by_test_id("manager-invite").filter(has_text="Farhan Ali")
    expect(card).to_be_visible(timeout=TIMEOUT)
    expect(card).to_contain_text("Role: Deal Desk")
    page.keyboard.press("Escape")

    step(f"Farhan builds '{ROLE}' from the {TEMPLATE} template")
    sign_in(page, "farhan")
    page.goto(BASE + "/creator/team?tab=roles")
    page.wait_for_selector('select[aria-label="Start from a template"]', timeout=TIMEOUT)
    page.select_option('select[aria-label="Start from a template"]', label=TEMPLATE)
    summary = page.get_by_test_id("role-summary")
    expect(summary).to_contain_text("Binding", timeout=TIMEOUT)
    page.get_by_placeholder("Deal Desk").fill(ROLE)
    page.get_by_role("button", name="Save role").click()
    role_card = page.get_by_test_id("creator-role").filter(has_text=ROLE)
    expect(role_card).to_be_visible(timeout=TIMEOUT)
    expect(role_card).to_contain_text("0 managers")

    step(f"Farhan invites {MANAGER_EMAIL} with Ask me first on")
    page.goto(BASE + "/creator/team?tab=managers")
    page.get_by_role("button", name="Invite a manager").first.click()
    dialog = page.get_by_role("dialog")
    dialog.locator('input[type="email"]').fill(MANAGER_EMAIL)
    option = dialog.locator("select option", has_text=ROLE)
    dialog.locator("select").select_option(value=option.get_attribute("value"))
    dialog.get_by_role("switch").click()
    dialog.get_by_role("button", name="Send invite").click()
    toast(page, f"Invite sent to {re.escape(MANAGER_EMAIL)}")
    manager = page.locator(f'[data-testid="manager-card"][data-email="{MANAGER_EMAIL}"]')
    expect(manager).to_contain_text("Invited, not accepted yet", timeout=TIMEOUT)
    expect(manager).to_contain_text("Ask me first")

    step("Dev accepts from the shell notice")
    sign_in(page, "dev")
    page.get_by_test_id("manager-invite-notice").get_by_role("button", name=re.compile("Review")).click()
    invite = page.get_by_test_id("manager-invite").filter(has_text=f"Role: {ROLE}")
    expect(invite).to_contain_text("Ask me first", timeout=TIMEOUT)
    expect(invite).to_contain_text("Apply with pitch and quote")  # a permission label from the API
    invite.get_by_role("button", name="Accept").click()
    banner = page.get_by_test_id("acting-as")
    expect(banner).to_contain_text("Farhan Ali", timeout=TIMEOUT)
    expect(banner).to_contain_text(ROLE)
    expect(banner).to_contain_text("Ask me first on")
    expect(page.locator("aside select")).to_contain_text("Farhan Ali")  # the workspace switcher lists it

    step("An allowed action works: schedule a calendar task")
    page.goto(BASE + "/creator/calendar")
    page.get_by_role("button", name="Schedule a task").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_placeholder("e.g. Review shoot moodboard").fill("Phase 6 manager task")
    dialog.locator('input[type="date"]').fill(time.strftime("%Y-%m-%d"))
    dialog.get_by_role("button", name="Add to calendar").click()
    toast(page, "Task scheduled")

    step("A locked item shows 🔒 with Request access")
    page.goto(BASE + "/creator/dashboard")
    locked = page.get_by_test_id("locked-items")
    expect(locked).to_contain_text("🔒", timeout=TIMEOUT)
    row = locked.locator("li").filter(has=page.get_by_role("button", name="Request access")).first
    key = row.get_attribute("data-key")
    row.get_by_role("button", name="Request access").click()
    page.get_by_role("dialog").get_by_role("button", name="Send request").click()
    toast(page, "Asked Farhan Ali for access")
    expect(locked.locator(f'li[data-key="{key}"]')).to_contain_text("Requested", timeout=TIMEOUT)

    step("A binding action is queued for Farhan (Ask me first)")
    page.goto(BASE + "/creator/find-work")
    apply = page.locator("main").get_by_role("button", name="Apply", exact=True).first
    expect(apply).to_be_enabled(timeout=TIMEOUT)
    apply.click()
    dialog = page.get_by_role("dialog")
    dialog.locator("textarea").fill("Phase 6 check: queued by a manager with Ask me first on.")
    dialog.get_by_role("button", name="Send application").click()
    toast(page, "Sent to Farhan Ali for approval")
    page.goto(BASE + "/creator/activity")
    page.get_by_role("button", name=re.compile("Waiting for approval")).click()
    expect(page.get_by_test_id("my-queue")).to_contain_text("pending", timeout=TIMEOUT)

    step("Farhan approves it and it is carried out")
    sign_in(page, "farhan")
    page.goto(BASE + "/creator/team?tab=confirm")
    pending = page.get_by_test_id("queue-pending").locator("div.flex").filter(has_text="Dev Patel wants to").first
    expect(pending).to_be_visible(timeout=TIMEOUT)
    pending.get_by_role("button", name="Approve").click()
    toast(page, "Approved. The action was carried out")
    expect(page.get_by_test_id("queue-answered")).to_contain_text("Approved and done.", timeout=TIMEOUT)

    step("Farhan sees the access request and Dev's actions in Activity")
    page.goto(BASE + "/creator/team?tab=access")
    expect(page.get_by_test_id("access-requests")).to_contain_text("Dev Patel", timeout=TIMEOUT)
    page.goto(BASE + "/creator/activity")
    page.select_option('select[aria-label="Filter by manager"]', label="Dev Patel")
    expect(page.get_by_test_id("activity-feed")).to_contain_text("Dev Patel, on behalf of Farhan Ali", timeout=TIMEOUT)

    context.close()
    return watch.errors


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            errors = run(browser)
        finally:
            browser.close()
    if errors:
        print("FAILED: errors during the run")
        for e in errors:
            print("  " + e)
        return 1
    print("OK: creator roles, manager invite, locked items, Ask me first and approval work end to end")
    return 0


if __name__ == "__main__":
    sys.exit(main())
