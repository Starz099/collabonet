"""Browser check of the main write flows through the UI, against the API and the seeded local database.

It changes data, so run it on a freshly seeded local database and reseed afterwards:

    apps/api/.venv/Scripts/python apps/web/tests/demo_flows_browser.py [http://localhost:5173]

Flows: brief draft and publish; application accepted, deal room opened and a contract sent; the
Delhi deal accepted, signed by both sides, funded, delivered, approved, released with a second
approver and completed; a calendar task; a collaboration request accepted; an invite accepted.
"""
import re
import sys

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173").rstrip("/")


class Session:
    def __init__(self, browser, key):
        self.context = browser.new_context()
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(BASE + "/start")
        self.page.wait_for_selector("select", timeout=15000)
        self.page.select_option("select", key)
        self.page.click("text=Continue")
        self.page.wait_for_url(re.compile(r"/(brand|creator)/dashboard"), timeout=20000)
        self.side = "brand" if "/brand/" in self.page.url else "creator"

    def go(self, path):
        self.page.goto(BASE + path)
        self.page.wait_for_load_state("networkidle")

    def click(self, text, scope="main"):
        self.page.locator(f"{scope} button", has_text=text).first.click()

    def toast(self, pattern, timeout=15000):
        self.page.wait_for_selector(f"text=/{pattern}/i", timeout=timeout)

    def scan(self):
        self.page.locator("button", has_text="Scan to confirm").click()

    def open_deal(self, title, tab=None):
        self.go(f"/{self.side}/deals")
        self.page.locator("main a", has_text=title).first.click()
        self.page.wait_for_load_state("networkidle")
        if tab:
            self.page.locator("main button", has_text=tab).first.click()

    def close(self):
        assert not self.errors, self.errors
        self.context.close()


def step(name, fn):
    try:
        fn()
        print(f"ok    {name}")
        return 0
    except Exception as e:  # report and keep going so one run shows every broken flow
        print(f"FAIL  {name}: {str(e).splitlines()[0][:200]}")
        return 1


def main():
    failures = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        s = {}

        def as_(key):
            if key not in s:
                s[key] = Session(browser, key)
            return s[key]

        def brief_draft_and_publish():
            r = as_("riya")
            r.go("/brand/briefs")
            r.click("New brief")
            dialog = r.page.locator("[role=dialog]")
            dialog.locator("input").nth(0).fill("Browser Spring Mocktails")
            dialog.locator("textarea").first.fill("Three spring reels.")
            dialog.locator("input").nth(1).fill("Reel, Story set")
            dialog.locator("input[type=number]").first.fill("20000")
            dialog.locator("input[type=date]").fill("2027-03-01")
            r.click("Save draft", scope="[role=dialog]")
            r.toast("Brief saved as a draft")
            r.page.locator("main a", has_text="Browser Spring Mocktails").click()
            r.click("Publish")
            r.toast("Brief published")
            r.page.wait_for_selector("main >> text=open")

        def application_to_contract():
            r = as_("riya")
            r.go("/brand/briefs")
            r.page.locator("main a", has_text="Winter Citrus Launch").click()
            r.page.wait_for_selector("text=Maya Iyer")
            r.click("Accept")
            r.toast("Accepted. Chat is open")
            r.click("Open deal room")
            r.click("Open deal room", scope="[role=dialog]")
            r.page.wait_for_url(re.compile(r"/brand/deals/[0-9a-f-]{36}"), timeout=15000)
            r.page.locator("main button", has_text="Contract").first.click()
            r.click("Edit and send to creator")
            r.click("Send to the creator", scope="[role=dialog]")
            r.toast("Version sent to the creator")

        def accept_and_sign():
            f = as_("farhan")
            f.open_deal("Delhi Street Food Series: Farhan", "Contract")
            f.click("Accept version 1")
            f.toast("Accepted. Now both sides sign")
            f.page.locator("main button", has_text="Contract").first.click()
            f.click("Sign as creator")
            f.scan()
            f.toast("Signature recorded")
            b = as_("bela")
            b.open_deal("Delhi Street Food Series: Farhan", "Contract")
            b.click("Sign for the brand")
            b.scan()
            b.toast("Signed by both sides")

        def fund():
            fi = as_("fiona")
            fi.open_deal("Delhi Street Food Series: Farhan", "Payments")
            fi.click("Hold 100%")
            fi.scan()
            fi.toast("Funded. The deal is Active")

        def deliver_approve_release_complete():
            f = as_("farhan")
            f.open_deal("Delhi Street Food Series: Farhan", "Deliverables")
            f.click("Submit file or link")
            f.page.locator("[role=dialog] input").first.fill("https://instagram.example/reel/browser")
            f.click("Submit", scope="[role=dialog]")
            f.toast("Submitted. The brand is notified")
            a = as_("aman")
            a.open_deal("Delhi Street Food Series: Farhan", "Deliverables")
            a.page.locator("main button", has_text=re.compile(r"^Approve$")).first.click()
            a.toast("Approved. Release is a separate step")
            a.page.locator("main button", has_text="Payments").first.click()
            a.click("Release")
            a.scan()
            a.toast("Needs a second approver")
            fi = as_("fiona")
            fi.go("/brand/approvals")
            fi.page.locator("main button", has_text=re.compile(r"^Approve$")).first.click()
            fi.scan()
            fi.toast("Approved")
            a.open_deal("Delhi Street Food Series: Farhan")
            a.click("Mark complete")
            a.toast("Deal complete")

        def calendar_task():
            c = as_("cara")
            c.go("/creator/calendar")
            c.page.locator("button", has_text="Schedule a task").click()
            c.page.locator("[role=dialog] input").first.fill("Browser task")
            c.click("Add to calendar", scope="[role=dialog]")
            c.toast("Task scheduled")

        def collab_request():
            n = as_("nia")
            n.go("/creator/network")
            card = n.page.locator("main div.lift", has_text="Maya Iyer").first
            card.locator("button", has_text="Send collaboration request").click()
            n.page.locator("[role=dialog] textarea").fill("Plant-based Pune guide together?")
            n.click("Send request", scope="[role=dialog]")
            n.toast("Collaboration request sent")
            m = as_("maya")
            m.go("/creator/network")
            m.page.locator("main button", has_text="Requests").first.click()
            m.click("Accept")
            m.toast("Connected. Chat is open")

        def invite_accept():
            ar = as_("arjun")
            ar.go("/creator/invites")
            ar.click("Accept")
            ar.toast("Accepted. Chat is now open")

        for name, fn in (("brief draft and publish", brief_draft_and_publish),
                         ("application accepted, deal room, contract sent", application_to_contract),
                         ("contract accepted and signed by both sides", accept_and_sign),
                         ("protected hold placed by finance", fund),
                         ("deliverable submitted, approved, released, completed", deliver_approve_release_complete),
                         ("calendar task", calendar_task), ("collaboration request accepted", collab_request),
                         ("invite accepted", invite_accept)):
            failures += step(name, fn)
        for key, sess in s.items():
            failures += step(f"no page errors for {key}", sess.close)
        browser.close()
    print("PASS" if not failures else f"FAIL ({failures})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
