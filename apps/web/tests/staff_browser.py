"""Browser check of Phase 5: the owner adds an employee in the wizard, then switches to that person.

Needs the local stack running: the API with DEMO_AUTH=true on a seeded local database, and the web
dev server with VITE_DEMO_MODE=true.

    apps/api/.venv/Scripts/python apps/web/tests/staff_browser.py [http://localhost:5173]

Steps: sign in as Olivia (owner) through the demo page, open Team & Access, run the 4-step Add employee
wizard (username suggested by the API, home branch and the first role from the API), check the result
screen and the Members table, switch to the new person and check their workspace and the persona picker.
Then, as the owner again, it drives the other screens on that employee: Authority, Access (add and revoke a
deny rule), Suspend and Reactivate, a new branch archived into another, a company-wide budget, Offboard
with the step counts, and the Reassignments queue. Every run creates one employee and offboards it.
Fails on page errors, console errors and failed API calls other than expected 403/404 permission checks.
"""
import random
import re
import sys

from playwright.sync_api import expect, sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173").rstrip("/")
OWNER = "olivia"


def run(browser):
    problems = []
    context = browser.new_context()
    page = context.new_page()
    page.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))
    page.on("console", lambda m: problems.append(f"console: {m.text}") if m.type == "error" and "403" not in m.text and "404" not in m.text else None)
    page.on("response", lambda r: problems.append(f"api {r.status}: {r.request.method} {r.url}")
            if "/api/v1/" in r.url and r.status >= 400 and r.status not in (403, 404) else None)

    # 1. Owner signs in.
    page.goto(BASE + "/start")
    page.wait_for_selector("select", timeout=15000)
    page.select_option("select", OWNER)
    page.click("text=Continue")
    page.wait_for_url(re.compile(r"/brand/dashboard"), timeout=20000)

    # 2. Team & Access, Members tab, Add employee.
    page.goto(BASE + "/brand/team")
    page.get_by_role("button", name="Add employee").first.click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Add employee")

    full_name = f"Neha Tester{random.randint(1000, 9999)}"
    dialog.get_by_label("Full name").fill(full_name)
    dialog.get_by_label("Job title (optional)").fill("Campaign Executive")
    dialog.get_by_label("Contact email").fill("neha.tester@gmail.com")
    dialog.get_by_role("button", name="Next").click()

    # 3. Sign-in: username suggested by the API, no password.
    username_box = dialog.get_by_label("Username")
    expect(username_box).not_to_have_value("", timeout=10000)
    username = username_box.input_value()
    if not re.fullmatch(r"[a-z0-9._-]{3,40}", username):
        problems.append(f"suggested username looks wrong: {username!r}")
    expect(dialog).to_contain_text("No password yet")
    dialog.get_by_role("button", name="Next").click()

    # 4. Access: the first branch and the first role, both from the API.
    branch = dialog.get_by_label("Home branch")
    options = [o for o in branch.locator("option").evaluate_all("els => els.map(e => e.value)") if o]
    if not options:
        problems.append("no branches offered")
    else:
        branch.select_option(options[0])
    boxes = dialog.locator("input[type=checkbox]")
    if boxes.count():
        boxes.first.check()
        expect(dialog).to_contain_text("will be able to", timeout=10000)
    else:
        problems.append("no roles offered")
    dialog.get_by_role("button", name="Next").click()

    # 5. Confirm with the (demo) step-up and create.
    expect(dialog).to_contain_text(username)
    dialog.get_by_role("button", name="Verify and create").click()
    expect(page.get_by_role("dialog")).to_contain_text("Employee added", timeout=15000)
    shown = page.get_by_test_id("new-username").inner_text().strip()
    if shown != username:
        problems.append(f"result shows {shown!r}, expected {username!r}")
    expect(page.locator(f"tr[data-member='{username}']")).to_contain_text(full_name, timeout=10000)

    # 6. Switch to the new person and land in their workspace.
    page.get_by_role("button", name="Switch to this person").click()
    page.wait_for_url(re.compile(r"/brand/"), timeout=20000)
    page.wait_for_selector("main", timeout=20000)
    page.wait_for_load_state("networkidle")
    body = page.inner_text("body")
    if "Loading workspace" in body:
        problems.append("new person's workspace stuck loading")

    # 7. The persona picker lists them with their username, and the account is theirs.
    page.goto(BASE + "/start")
    page.wait_for_selector("select", timeout=15000)
    labels = page.locator("select option").evaluate_all("els => els.map(e => [e.value, e.textContent])")
    mine = [text for value, text in labels if value == username]
    if not mine or username not in mine[0] or full_name not in mine[0]:
        problems.append(f"persona picker entry for {username}: {mine!r}")
    expect(page.locator("body")).to_contain_text(f"Signed in as {full_name}", timeout=10000)

    context.close()
    return username, problems


def admin_screens(browser, username):
    """Owner drives the other tabs and the row menu against the employee created above."""
    problems = []
    context = browser.new_context()
    page = context.new_page()
    page.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))
    page.on("response", lambda r: problems.append(f"api {r.status}: {r.request.method} {r.url}")
            if "/api/v1/" in r.url and r.status >= 400 and r.status not in (403, 404) else None)
    page.goto(BASE + "/start")
    page.wait_for_selector("select", timeout=15000)
    page.select_option("select", OWNER)
    page.click("text=Continue")
    page.wait_for_url(re.compile(r"/brand/dashboard"), timeout=20000)
    page.goto(BASE + "/brand/team")
    main = page.locator("main")
    dialog = page.get_by_role("dialog")
    row = page.locator(f"tr[data-member='{username}']")
    expect(row).to_be_visible(timeout=15000)

    def menu(item):
        row.get_by_role("button", name=re.compile("Actions for")).click()
        page.get_by_role("menuitem", name=item).click()

    # Authority: a spend limit.
    menu("Authority")
    dialog.get_by_label(re.compile("Spend limit")).fill("2500")
    dialog.get_by_role("button", name="Save").click()
    expect(dialog).to_have_count(0, timeout=10000)

    # Access: add a deny rule, then revoke it.
    menu("Access")
    dialog.get_by_label("Search permissions").fill("dashboard")
    perm = dialog.get_by_label("Permission", exact=True)
    expect(perm.locator("option").nth(1)).to_be_attached(timeout=10000)
    first = [v for v in perm.locator("option").evaluate_all("els => els.map(e => e.value)") if v][0]
    perm.select_option(first)
    dialog.get_by_label("Effect").select_option("deny")
    dialog.get_by_role("button", name="Add rule").click()
    expect(dialog.get_by_role("button", name="Revoke")).to_have_count(1, timeout=10000)
    dialog.get_by_role("button", name="Revoke").click()
    expect(dialog).to_contain_text("No personal rules", timeout=10000)
    dialog.get_by_role("button", name="Close").last.click()

    # Suspend, then reactivate.
    menu("Suspend")
    dialog.get_by_role("button", name="Suspend").click()
    expect(row).to_contain_text("Suspended", timeout=10000)
    menu("Reactivate")
    dialog.get_by_role("button", name="Reactivate").click()
    expect(row).to_contain_text("Active", timeout=10000)

    # Branches: create one, then archive it into another branch.
    main.get_by_role("button", name=re.compile("^Branches")).click()
    branch_name = f"QA Branch {random.randint(1000, 9999)}"
    page.get_by_role("button", name="New branch").click()
    dialog.get_by_label("Name", exact=True).fill(branch_name)
    dialog.get_by_label("Country").fill("IN")
    dialog.get_by_label("Time zone").fill("Asia/Kolkata")
    dialog.get_by_role("button", name="Create branch").click()
    branch_row = main.locator("tr", has_text=branch_name)
    expect(branch_row).to_be_visible(timeout=10000)
    branch_row.get_by_role("button", name="Archive").click()
    target = dialog.get_by_label("Move people and work to")
    target.select_option([v for v in target.locator("option").evaluate_all("els => els.map(e => e.value)") if v][0])
    dialog.get_by_role("button", name="Verify and archive").click()
    expect(dialog).to_contain_text("is archived", timeout=10000)
    dialog.get_by_role("button", name="Done").click()

    # Budgets: a company-wide budget.
    main.get_by_role("button", name=re.compile("^Budgets")).click()
    expect(main).to_contain_text("Your spend limit", timeout=10000)
    page.get_by_role("button", name="New budget").first.click()
    dialog.get_by_label("From", exact=True).fill("2027-01-01")
    dialog.get_by_label("To", exact=True).fill("2027-03-31")
    dialog.get_by_label("Amount").fill("125000")
    dialog.get_by_role("button", name="Verify and save").click()
    expect(main).to_contain_text("Company-wide", timeout=10000)

    # Offboard with no backup and read the step counts; then the queue loads.
    main.get_by_role("button", name=re.compile("^Members")).click()
    menu("Offboard")
    dialog.get_by_role("button", name="Offboard").click()
    expect(dialog).to_contain_text("is offboarded", timeout=10000)
    expect(dialog).to_contain_text("Sessions ended")
    dialog.get_by_role("button", name="Done").click()
    expect(row).to_contain_text("Offboarded", timeout=10000)
    main.get_by_role("button", name=re.compile("^Reassignments")).click()
    page.wait_for_load_state("networkidle")
    if re.search(r"Could not load", main.inner_text()):
        problems.append("reassignments failed to load")
    context.close()
    return problems


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            username, problems = run(browser)
            if not problems:
                problems += admin_screens(browser, username)
        finally:
            browser.close()
    print(f"created and switched to {username}")
    for problem in problems:
        print("    -", problem)
    print("PASS" if not problems else f"FAIL ({len(problems)})")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
