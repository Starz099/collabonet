"""Three-window walkthrough: brand (Olivia), agency (Max) and creators (Esha, Cara) through the whole agency story, then a
375px mobile pass over chat, approvals and review.

It changes data. Run it on a freshly seeded local database and reseed afterwards:

    apps/api/.venv/Scripts/python apps/web/tests/agency_e2e_browser.py [http://localhost:5173]

Story: Talent Desk's seeded Festive Sparkle mandate: Lumen approves Nisha, Esha agrees and is proposed and approved
(two deals appear). Then Talent Desk pitches on a second brief and Lumen awards it. Then Max is proposed to Cara and Cara
accepts. Finally the three personas are checked on a phone-sized screen.
"""
import re
import sys

from playwright.sync_api import expect, sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173").rstrip("/")


class Window:
    def __init__(self, browser, key, label, viewport=None):
        self.key, self.label = key, label
        self.context = browser.new_context(viewport=viewport or {"width": 1280, "height": 900})
        self.page = self.context.new_page()
        self.errors = []
        page = self.page
        page.on("pageerror", lambda e: self.errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: self.errors.append(f"console: {m.text[:160]}") if m.type == "error"
                and not re.search(r"\b(40[0-9])\b", m.text) else None)
        page.on("response", lambda r: self.errors.append(f"api {r.status} {r.request.method} {r.url.split('/api/')[1][:90]}")
                if "/api/" in r.url and r.status >= 500 else None)
        page.goto(BASE + "/start")
        page.wait_for_selector("select", timeout=15000)
        page.select_option("select", key)
        page.click("text=Continue")
        page.wait_for_url(re.compile(r"/(brand|creator|agency)/dashboard"), timeout=20000)

    def go(self, path):
        self.page.goto(BASE + path)
        self.page.wait_for_load_state("networkidle")
        self.page.wait_for_timeout(300)

    def dump(self, what):
        body = self.page.inner_text("main") if self.page.query_selector("main") else self.page.inner_text("body")
        print(f"[{self.label}] {what} at {self.page.url}\n{body[:1800]}", flush=True)

    def click(self, role, name, nth=0, within=None):
        scope = within or self.page
        target = scope.get_by_role(role, name=re.compile(name)).nth(nth)
        try:
            target.scroll_into_view_if_needed(timeout=6000)
        except Exception:
            self.dump(f"no {role} {name}")
            raise
        target.click()
        self.page.wait_for_load_state("networkidle")
        self.page.wait_for_timeout(500)

    def button(self, name, nth=0, within=None):
        self.click("button", name, nth, within)

    def link(self, name, nth=0):
        self.click("link", name, nth)

    def see(self, text, timeout=8000):
        try:
            expect(self.page.locator("main").get_by_text(re.compile(text)).first).to_be_visible(timeout=timeout)
        except Exception:
            self.dump(f"did not see {text}")
            raise

    def overflow(self):
        return self.page.evaluate("document.documentElement.scrollWidth - window.innerWidth")

    def check(self):
        errors, self.errors = self.errors, []
        assert not errors, f"{self.label}: {errors}"


def step(label):
    print(f"- {label}", flush=True)


def run(browser):
    brand = Window(browser, "olivia", "brand")
    agency = Window(browser, "max", "agency")
    esha = Window(browser, "esha", "creator Esha")
    cara = Window(browser, "cara", "creator Cara")

    step("Brand approves Nisha, a creator the agency proposed: a deal appears")
    brand.go("/brand/agencies?tab=proposals")
    brand.see("Nisha Kapoor")
    brand.button("^Approve$")
    brand.see("Deal created")
    brand.check()

    step("Creator Esha reviews every fee and agrees to be put forward")
    esha.go("/creator/agency")
    esha.see("The creator pays the agency 10%")
    esha.button("Agree to be put forward")
    esha.see("Consented")
    esha.check()

    step("Agency proposes Esha to the brand from the campaign board")
    agency.go("/agency/campaigns")
    agency.link("Open campaign")
    agency.see("Esha Rao")
    agency.see("Esha Rao agreed")
    agency.button("Propose to brand")
    agency.see("Proposed to brand")
    agency.check()

    step("Brand approves Esha: second deal, brief filled")
    brand.go("/brand/agencies?tab=proposals")
    brand.see("Esha Rao")
    brand.button("^Approve$")
    brand.see("Deal created")
    brand.check()
    agency.go("/agency/campaigns")
    agency.link("Open campaign")
    agency.see("Approved")
    agency.check()

    step("Agency pitches on another brief and the brand awards it")
    agency.go("/agency/opportunities")
    agency.button("^Pitch$")  # the first brief on the page is Winter Citrus Launch
    agency.page.get_by_label("Your approach").fill("We curate food creators with launch results.")
    agency.page.get_by_label("Timeline").fill("Two weeks from award")
    agency.page.get_by_label("Who pays the agency").select_option(label="The creator pays the agency")
    agency.page.get_by_label("Creator fee percent").fill("10")
    agency.button("Create draft pitch")
    agency.go("/agency/campaigns?tab=pitches")
    agency.see("Winter Citrus Launch")
    agency.button("^Submit")
    agency.see("Submitted")
    agency.check()
    brand.go("/brand/agencies?tab=pitches")
    brand.see("Winter Citrus Launch")
    brand.button("^Award$")
    brand.go("/brand/agencies?tab=campaigns")
    brand.see("Winter Citrus Launch")
    brand.check()
    agency.go("/agency/campaigns")
    agency.see("Winter Citrus Launch")
    agency.check()

    step("Max is proposed to Cara and Cara accepts: Max works as her manager")
    agency.go("/agency/find-creators")
    agency.button("^Request$")  # Cara is the first creator listed
    agency.page.get_by_label(re.compile("message", re.I)).first.fill("We would like Max to manage you.")
    agency.button("Send request|Send")
    agency.see("Request sent")
    agency.check()
    cara.go("/creator/agency")
    cara.see("Talent Desk")
    cara.button("^Accept")
    cara.see("Talent Desk|Max Manager")
    cara.check()
    agency.go("/agency/talent")
    agency.see("Cara Sharma")
    agency.check()

    step("Phone-sized check of chat, approvals and review for all three")
    for window, paths in ((brand, ["/brand/approvals", "/brand/agencies?tab=proposals", "/brand/inbox"]),
                          (agency, ["/agency/inbox", "/agency/campaigns", "/agency/talent"]),
                          (cara, ["/creator/inbox", "/creator/agency", "/creator/deals"])):
        window.page.set_viewport_size({"width": 375, "height": 812})
        for path in paths:
            window.go(path)
            assert window.overflow() <= 1, f"{window.label} {path} scrolls sideways by {window.overflow()}px"
        # Review: the deal room, where deliverables are reviewed, on the same small screen.
        side = "brand" if window is brand else "creator"
        if window is not agency:
            window.go(f"/{side}/deals")
            first = window.page.locator(f"a[href^='/{side}/deals/']").first
            first.click()
            window.page.wait_for_load_state("networkidle")
            window.page.wait_for_timeout(500)
            assert window.overflow() <= 1, f"{window.label} deal room scrolls sideways by {window.overflow()}px"
        window.check()


with sync_playwright() as playwright:
    chromium = playwright.chromium.launch()
    try:
        run(chromium)
        print("walkthrough passed")
    finally:
        chromium.close()
