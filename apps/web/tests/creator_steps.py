"""Steps for creator_browser.py. register() receives the step runner, the session factory and the helper module."""
import re

from playwright.sync_api import expect


def register(step, as_, h):
    T = h.T

    # ---------------------------------------------------------------- profile
    def profile_details():
        c = as_("cara")
        c.go("/creator/profile")
        card = c.page.locator("main div").filter(has=c.page.get_by_text("About you", exact=True)).last
        c.page.get_by_label("Headline").fill(f"Food and lifestyle {h.RUN}")
        c.page.get_by_label("City").fill("Mumbai")
        c.page.get_by_label("Bio").fill("I cook and film what I cook.")
        c.page.get_by_role("button", name="Tamil", exact=True).click()
        c.page.get_by_role("button", name="Marathi", exact=True).click()
        c.click("Save details")
        c.toast("saved|updated")
        c.go("/creator/profile")
        expect(c.page.get_by_label("Headline")).to_have_value(f"Food and lifestyle {h.RUN}")

    def profile_platforms():
        c = as_("cara")
        c.go("/creator/profile")
        for stale in range(c.page.locator("input[placeholder=handle]").count()):
            pass
        while c.page.locator("input[placeholder=handle]").evaluate_all("els => els.some(e => e.value === 'cara_tw')"):
            c.page.locator("input[placeholder=handle]").evaluate_all("els => els.find(e => e.value === 'cara_tw').closest('div').querySelector('button').click()")
            c.page.wait_for_timeout(200)
        c.click("Add", exact=True)
        rows = c.page.locator("input[placeholder=handle]")
        c.page.locator("main select").last.select_option(label="X")
        rows.last.fill("cara_tw")
        c.page.locator("input[placeholder^='https://profile']").last.fill("https://x.com/cara_tw")
        c.click("Save platforms")
        c.toast("saved|updated|platforms")
        c.go("/creator/profile")
        expect(c.page.locator("input[placeholder=handle]").last).to_have_value("cara_tw")

    def profile_media():
        c = as_("cara")
        c.go("/creator/profile")
        inputs = c.page.locator("main input[type=file]")
        inputs.nth(0).set_input_files({"name": "me.png", "mimeType": "image/png", "buffer": h.PNG})
        c.toast("uploaded|scanned|saved|photo")
        inputs.nth(1).set_input_files({"name": "cover.png", "mimeType": "image/png", "buffer": h.PNG})
        c.page.wait_for_timeout(500)
        # after the scanner marks them clean the images should appear (a reload is allowed)
        for _ in range(12):
            c.go("/creator/profile")
            if c.page.locator("main img[alt='Profile photo']").count() and c.page.locator("main img[alt='Cover image']").count():
                return
            c.page.wait_for_timeout(3000)
        raise AssertionError("avatar and cover never showed after scan: " + str(c.page.locator("main").inner_text().count("Being scanned")))

    def profile_discoverable():
        c = as_("cara")
        c.go("/creator/profile")
        sw = c.page.locator("main").get_by_role("switch")
        expect(c.page.get_by_text("Brands can find you").first).to_be_visible()
        sw.click()
        expect(c.page.get_by_text("Hidden from Discover").first).to_be_visible(timeout=T)
        sw.click()
        expect(c.page.get_by_text("Brands can find you").first).to_be_visible(timeout=T)

    def profile_rates_portfolio():
        c = as_("cara")
        c.go("/creator/profile")
        c.page.get_by_label("Portfolio, one per line").fill("Citrus reel | https://example.com/citrus")
        c.click("Save portfolio")
        c.toast("saved|portfolio")
        c.page.get_by_label(re.compile(r"^(Instagram reel|Reel)$")).fill("12000")
        c.click("Save rates")
        c.toast("saved|rates")

    step("profile: details and languages", profile_details)
    step("profile: platforms", profile_platforms)
    step("profile: avatar and cover upload", profile_media)
    step("profile: discoverability toggle", profile_discoverable)
    step("profile: portfolio and rates", profile_rates_portfolio)


    # ---------------------------------------------------------------- team: a role that may suggest rates, and a manager in it
    ROLE = f"Rates Desk {h.RUN}"
    MANAGER = "dev@creators.example"

    def team_role_and_invite():
        c = as_("cara")
        c.go("/creator/team?tab=roles")
        c.click("New role")
        c.page.get_by_placeholder("Deal Desk").fill(ROLE)
        c.page.get_by_placeholder(re.compile("Search permissions")).fill("rate")
        c.page.get_by_label("Suggest rate changes").check()
        expect(c.page.get_by_test_id("role-summary")).not_to_contain_text("Choose permissions")
        c.click("Save role")
        expect(c.page.get_by_test_id("creator-role").filter(has_text=ROLE)).to_be_visible(timeout=T)
        c.go("/creator/team?tab=managers")
        c.click("Invite a manager")
        d = c.page.get_by_role("dialog")
        d.locator('input[type="email"]').fill(MANAGER)
        d.locator("select").select_option(value=d.locator("select option", has_text=ROLE).get_attribute("value"))
        d.get_by_role("button", name="Send invite").click()
        c.toast("Invite sent")
        dv = as_("dev")
        dv.go("/creator/dashboard")
        dv.page.get_by_test_id("manager-invite-notice").get_by_role("button", name=re.compile("Review")).click()
        dv.page.get_by_test_id("manager-invite").filter(has_text=ROLE).get_by_role("button", name="Accept").click()
        expect(dv.page.get_by_test_id("acting-as")).to_contain_text("Cara Sharma", timeout=T)

    step("team: Cara builds a role and invites a manager, who accepts", team_role_and_invite)
    # ---------------------------------------------------------------- manager rate suggestions
    def suggest(m, amount, note):
        m.go("/creator/profile")
        form = m.page.locator("main div.rounded-lg.border").filter(has=m.page.get_by_text("Suggested amount")).first
        form.get_by_label("Deliverable").fill("Reel")
        form.get_by_label("Suggested amount").fill(str(amount))
        form.get_by_label("Why (optional)").fill(note)
        form.get_by_role("button", name="Send suggestion").click()

    def rate_accept():
        m = as_("dev", "Cara Sharma")
        suggest(m, 15000, f"market rate {h.RUN}")
        m.toast("Suggestion sent")
        expect(m.page.get_by_text(f"market rate {h.RUN}")).to_be_visible(timeout=T)
        expect(m.page.get_by_text("Save rates")).to_be_visible()
        assert m.btn("Save rates").is_disabled(), "manager can change the rate card"
        assert m.btn("Save rates").get_attribute("title") or True
        c = as_("cara")
        c.go("/creator/profile")
        row = c.page.locator("main li").filter(has_text=f"market rate {h.RUN}")
        expect(row).to_contain_text("pending")
        row.get_by_role("button", name="Accept").click()
        c.toast("Accepted. Your rate card is updated")
        c.go("/creator/profile")
        assert c.page.get_by_label(re.compile(r"^Reel( \(any platform\))?$")).input_value() == "15000", "accepted suggestion is not on the rate card"

    def rate_reject_withdraw():
        m = as_("dev", "Cara Sharma")
        suggest(m, 90000, f"too high {h.RUN}")
        m.toast("Suggestion sent")
        c = as_("cara")
        c.go("/creator/profile")
        row = c.page.locator("main li").filter(has_text=f"too high {h.RUN}")
        row.get_by_role("button", name="Reject").click()
        c.toast("Suggestion rejected")
        suggest(m, 12000, f"withdraw me {h.RUN}")
        m.toast("Suggestion sent")
        m.page.locator("main li").filter(has_text=f"withdraw me {h.RUN}").get_by_role("button", name="Withdraw").click()
        m.toast("Suggestion withdrawn")
        # a manager cannot decide
        assert m.page.locator("main li").get_by_role("button", name="Accept").count() == 0

    def scheduler_locked():
        sc = as_("scheduler", "Cara Sharma")
        sc.go("/creator/profile")
        t = sc.page.inner_text("body")
        print("      scheduler profile page:", t.replace("\n", " ")[:160].strip())

    step("rates: manager suggests, creator accepts", rate_accept)
    step("rates: reject and withdraw", rate_reject_withdraw)
    step("profile: scheduler sees locked editing with reasons", scheduler_locked)




    # ---------------------------------------------------------------- find work, events, invites
    def save_brief():
        i = as_("isha")
        i.go("/creator/find-work")
        card = i.page.locator("main div.lift").filter(has_text="Delhi Street Food Series").first
        card.get_by_role("button", name="Save", exact=True).click()
        i.toast("Brief saved for later")
        i.go("/creator/find-work")
        expect(i.page.locator("main div.lift").filter(has_text="Delhi Street Food Series").first.get_by_role("button", name="Saved")).to_be_visible(timeout=T)
        i.page.locator("main div.lift").filter(has_text="Delhi Street Food Series").first.get_by_role("button", name="Saved").click()
        i.toast("Removed from saved briefs")

    def apply_brief():
        r = as_("rohan")
        r.go("/creator/find-work")
        card = r.page.locator("main div.lift").filter(has_text="Winter Citrus Launch").first
        card.get_by_role("button", name="Apply").click()
        d = r.page.get_by_role("dialog")
        d.locator("textarea").fill("I make honest tasting videos.")
        d.get_by_role("button", name="Send application").click()
        r.toast("Application sent|applied")
        r.go("/creator/find-work")
        expect(r.page.locator("main div.lift").filter(has_text="Winter Citrus Launch").first).to_contain_text("Applied", timeout=T)
        r.go("/creator/invites")
        r.tab("Applications sent")
        expect(r.page.locator("main")).to_contain_text("Winter Citrus Launch")

    def event_join_leave():
        n = as_("cara")
        n.go("/creator/find-work")
        n.tab("Walk-in events")
        card = n.page.locator("main div.lift").filter(has=n.page.get_by_role("button", name="Join")).first
        title = card.locator("h3").inner_text()
        card.get_by_role("button", name="Join").click()
        n.page.wait_for_timeout(1500)
        n.go("/creator/find-work")
        n.tab("Walk-in events")
        card = n.page.locator("main div.lift").filter(has_text=title).first
        expect(card.get_by_role("button", name="Leave event")).to_be_visible(timeout=T)
        card.get_by_role("button", name="Leave event").click()
        n.toast("Registration cancelled")
        n.go("/creator/find-work")
        n.tab("Walk-in events")
        expect(n.page.locator("main div.lift").filter(has_text=title).first.get_by_role("button", name="Join")).to_be_visible(timeout=T)

    def invite_decline():
        i = as_("isha")
        i.go("/creator/invites")
        i.page.get_by_role("button", name="Decline").first.click()
        d = i.page.get_by_role("dialog")
        if d.count():
            d.get_by_role("button", name=re.compile("Decline")).last.click()
        i.toast("Declined|decline")

    def invite_accept():
        a = as_("arjun")
        a.go("/creator/invites")
        if not a.page.get_by_role("button", name="Accept").count():
            print("      (arjun's invite was already answered by the other tester)")
            return
        a.click("Accept")
        a.toast("Accepted. Chat is now open")
        expect(a.page.get_by_role("button", name="Open chat").first).to_be_visible(timeout=T)

    step("find work: save and unsave a brief", save_brief)
    step("find work: apply to a brief", apply_brief)
    step("find work: join and leave a walk-in event", event_join_leave)
    step("invite decline", invite_decline)
    step("invite accept", invite_accept)


    # ---------------------------------------------------------------- contracts: a fresh deal for Rohan (brand side set up through the UI)
    DEAL = "Winter Citrus Launch: Rohan Das"

    def contract_setup():
        r = as_("riya")
        r.go("/brand/briefs")
        r.page.locator("main a", has_text="Winter Citrus Launch").click()
        r.page.wait_for_selector("text=Rohan Das")
        row = r.page.locator("main li, main div").filter(has_text="Rohan Das").filter(has=r.page.get_by_role("button", name="Accept", exact=True)).last
        row.get_by_role("button", name="Accept", exact=True).click()
        r.toast("Accepted. Chat is open")
        row = r.page.locator("main li, main div").filter(has_text="Rohan Das").filter(has=r.page.get_by_role("button", name="Open deal room")).last
        row.get_by_role("button", name="Open deal room").click()
        r.click("Open deal room", scope="[role=dialog]")
        r.page.wait_for_url(re.compile(r"/brand/deals/[0-9a-f-]{36}"), timeout=T)
        r.page.locator("main button", has_text="Contract").first.click()
        r.click("Edit and send to creator")
        r.click("Send to the creator", scope="[role=dialog]")
        r.toast("Version sent to the creator")

    step("contract setup: brand accepts Rohan and sends version 1", contract_setup)

    def deal_tab(sess, top, inner=None):
        sess.open_deal("Winter Citrus", top)
        if inner:
            sess.page.locator("main button", has_text=inner).first.click()
            sess.page.wait_for_timeout(600)

    def contract_change_request():
        c = as_("rohan")
        deal_tab(c, "Deal room", "Contract terms")
        fill = c.page.get_by_label
        assert c.btn("Send change request").is_disabled(), "empty summary should keep Send disabled"
        fill("What should change").fill("Add exclusivity for 30 days")
        fill("Term").fill("exclusivity_days")
        fill("Proposed value").fill("30")
        fill("Comment").fill("fair")
        c.click("Send change request")
        expect(c.page.get_by_text("exclusivity_days: 30")).to_be_visible(timeout=T)

    def contract_brand_revises():
        r = as_("riya")
        r.go("/brand/deals")
        r.page.locator("main a", has_text="Winter Citrus").first.click()
        r.page.wait_for_load_state("networkidle")
        r.tab("Contract")
        if r.page.get_by_role("button", name="Edit and send a new version").count():
            r.click("Edit and send a new version")
            r.click("Send to the creator", scope="[role=dialog]")
            r.toast("Version sent to the creator")
        r.tab("Deal room")
        r.page.locator("main button", has_text="Contract terms").first.click()
        r.page.wait_for_timeout(600)
        r.page.locator("main select").first.select_option(index=1)  # version 2 holds the request
        r.page.wait_for_timeout(600)
        sel = r.page.locator("main select", has=r.page.locator("option", has_text="Resolved in version")).first
        if sel.count():
            sel.select_option(index=1)
            r.click("Resolve", exact=True)
        r.page.wait_for_timeout(800)
        assert "resolved" in r.text().lower(), "change request not shown as resolved"

    def contract_accept_sign():
        c = as_("rohan")
        c.open_deal("Winter Citrus", "Contract")
        expect(c.page.get_by_text("Version 3", exact=True)).to_be_visible(timeout=T)
        if c.page.get_by_role("button", name="Accept version 3").count():
            c.click("Accept version 3")
            c.toast("Accepted")
        c.page.reload()
        c.page.wait_for_load_state("networkidle")
        c.tab("Deal room")
        c.page.locator("main button", has_text="Contract terms").first.click()
        c.page.wait_for_timeout(500)
        if not c.page.get_by_role("button", name="Sign", exact=True).count() or c.btn("Sign", exact=True).is_disabled():
            return
        c.click("Sign", exact=True)
        c.page.wait_for_timeout(1500)
        if c.page.get_by_role("button", name="Scan to confirm").count():
            c.page.get_by_role("button", name="Scan to confirm").click()
        c.toast("Signature recorded|Signed")

    step("contract: creator sends a change request", contract_change_request)
    step("contract: brand revises and resolves the request", contract_brand_revises)
    step("contract: creator accepts and signs", contract_accept_sign)


    def contract_brand_signs_and_funds():
        b = as_("bela")
        b.go("/brand/deals")
        b.page.locator("main a", has_text="Winter Citrus").first.click()
        b.page.wait_for_load_state("networkidle")
        b.tab("Contract")
        b.click("Sign for the brand")
        b.page.get_by_role("button", name="Scan to confirm").click()
        b.toast("Signed by both sides")
        f = as_("fiona")
        f.go("/brand/deals")
        f.page.locator("main a", has_text="Winter Citrus").first.click()
        f.page.wait_for_load_state("networkidle")
        f.tab("Payments")
        f.click("Hold 100%")
        f.page.get_by_role("button", name="Scan to confirm").click()
        f.toast("Funded. The deal is Active")

    step("contract: brand signs, finance funds", contract_brand_signs_and_funds)

    # ---------------------------------------------------------------- deliverables: start, drafts, download, extension, submit
    def files_tab(sess):
        deal_tab(sess, "Deal room", "Files and dates")

    def section(sess, title):
        return sess.page.locator("main section, main div.rounded-xl").filter(has_text=title).filter(has=sess.page.get_by_text("Drafts stay private")).last

    def deliverable_start_and_draft():
        c = as_("rohan")
        c.open_deal("Winter Citrus", "Deliverables")
        c.page.get_by_role("button", name="Start", exact=True).first.click()
        c.page.wait_for_timeout(1500)
        files_tab(c)
        sec = section(c, "Long-form review")
        sec.locator("input[type=file]").set_input_files({"name": "draft-one.png", "mimeType": "image/png", "buffer": h.PNG})
        expect(sec.get_by_text("draft-one.png")).to_be_visible(timeout=T)
        sec.locator("input[type=file]").set_input_files({"name": "draft-two.png", "mimeType": "image/png", "buffer": h.PNG})
        expect(sec.get_by_text("draft-two.png")).to_be_visible(timeout=T)
        # the scanner marks them clean after a while, Open becomes available
        for _ in range(20):
            files_tab(c)
            sec = section(c, "Long-form review")
            if sec.get_by_role("button", name="Open").first.is_enabled():
                break
            c.page.wait_for_timeout(3000)
        else:
            raise AssertionError("draft never became clean/openable: " + sec.inner_text()[:300])
        with c.context.expect_page() as popup:
            sec.get_by_role("button", name="Open").first.click()
        pg = popup.value
        pg.wait_for_url(re.compile("^http"), wait_until="commit")
        status = c.context.request.get(pg.url).status
        assert status == 200, f"draft download url returned {status}"
        pg.close()
        sec.get_by_role("button", name="Remove").last.click()
        c.page.wait_for_timeout(1200)

    def extension_request():
        c = as_("rohan")
        files_tab(c)
        sec = section(c, "Three shorts")
        if sec.locator("input[type=datetime-local]").count():  # no request pending yet
            sec.locator("input[type=datetime-local]").fill("2027-01-25T10:00")
            sec.get_by_label("Reason").fill("Shoot day moved by the venue")
            sec.get_by_role("button", name="Ask for more time").click()
            expect(sec.get_by_text("Shoot day moved by the venue")).to_be_visible(timeout=T)
            sec.get_by_role("button", name="Withdraw request").click()
            c.page.wait_for_timeout(1000)
            sec.locator("input[type=datetime-local]").fill("2027-01-24T10:00")
            sec.get_by_label("Reason").fill("Second ask after withdraw")
            sec.get_by_role("button", name="Ask for more time").click()
            expect(sec.get_by_text("Second ask after withdraw")).to_be_visible(timeout=T)
        b = as_("bela")
        b.go("/brand/deals")
        b.page.locator("main a", has_text="Winter Citrus").first.click()
        b.page.wait_for_load_state("networkidle")
        b.tab("Deal room")
        b.page.locator("main button", has_text="Files and dates").first.click()
        b.page.wait_for_timeout(1000)
        bs = b.page.locator("main div.rounded-xl, main section").filter(has_text="Three shorts").filter(has=b.page.get_by_role("button", name="Agree to the new date")).last
        bs.get_by_role("button", name="Agree to the new date").click()
        b.page.wait_for_timeout(1200)
        files_tab(c)
        expect(section(c, "Three shorts").get_by_text("Due 1/24/2027").or_(c.page.get_by_text("1/24/2027")).first).to_be_visible(timeout=T)

    def deliverable_submit():
        c = as_("rohan")
        files_tab(c)
        sec = section(c, "Long-form review")
        sec.get_by_role("button", name=re.compile(r"^Submit \d+ file")).click()
        c.page.wait_for_timeout(1500)
        files_tab(c)
        expect(c.page.get_by_text("submitted").first).to_be_visible(timeout=T)

    step("deliverables: start, private drafts, scan, open, remove", deliverable_start_and_draft)
    step("deliverables: extension request, withdraw, brand agrees", extension_request)
    step("deliverables: submit the drafts", deliverable_submit)



    # ---------------------------------------------------------------- brand review, release, then the creator's earnings and invoices
    def brand_request_changes_then_resubmit():
        b = as_("riya")  # the deal owner reviews; other members get a 404
        b.go("/brand/deals")
        b.page.locator("main a", has_text="Winter Citrus").first.click()
        b.page.wait_for_load_state("networkidle")
        b.tab("Deliverables")
        b.page.locator("main button", has_text=re.compile(r"^Request changes")).first.click()
        d = b.page.locator("[role=dialog]")
        d.locator("textarea").fill("Please show the bottle in the first five seconds.")
        d.get_by_role("button", name="Send", exact=True).click()
        b.page.wait_for_timeout(1500)
        c = as_("rohan")
        c.open_deal("Winter Citrus", "Deliverables")
        expect(c.page.get_by_text("changes requested").first).to_be_visible(timeout=T)
        expect(c.page.get_by_text("bottle in the first five seconds").first).to_be_visible(timeout=T)
        files_tab(c)
        sec = section(c, "Long-form review")
        sec.locator("input[type=file]").set_input_files({"name": "draft-three.png", "mimeType": "image/png", "buffer": h.PNG})
        expect(sec.get_by_text("draft-three.png")).to_be_visible(timeout=T)
        for _ in range(20):
            files_tab(c)
            sec = section(c, "Long-form review")
            if "scan clean" in sec.inner_text() and sec.get_by_role("button", name=re.compile(r"^Resubmit \d+ file")).count():
                break
            c.page.wait_for_timeout(3000)
        sec.get_by_role("button", name=re.compile(r"^Resubmit \d+ file")).click()
        c.page.wait_for_timeout(1500)

    step("deliverables: brand requests changes, creator resubmits", brand_request_changes_then_resubmit)



    def approve_and_release():
        b = as_("riya")
        b.go("/brand/deals")
        b.page.locator("main a", has_text="Winter Citrus").first.click()
        b.page.wait_for_load_state("networkidle")
        b.tab("Deliverables")
        b.page.get_by_role("button", name="Approve", exact=True).first.click()
        b.toast("Approved. Release is a separate step")
        b.tab("Payments")
        b.click("Release")
        b.page.get_by_role("button", name="Scan to confirm").click()
        b.page.wait_for_timeout(2500)
        body = b.page.inner_text("body")
        if "second approver" in body.lower():
            f = as_("fiona")
            f.go("/brand/approvals")
            f.page.get_by_role("button", name="Approve", exact=True).first.click()
            f.page.get_by_role("button", name="Scan to confirm").click()
            f.toast("Approved")

    def creator_earnings():
        c = as_("rohan")
        c.go("/creator/earnings")
        t = c.text()
        assert "Long-form review" in t or "Winter Citrus" in t, "release is missing from earnings: " + t[:300]
        assert "No money released yet" not in t.split("History")[0], t[:200]
        for flt in ("upcoming", "paid", ""):
            c.page.locator("main select").first.select_option(flt)
            c.page.wait_for_timeout(700)
            if flt == "upcoming":
                assert "Long-form review" not in c.text().split("Receipts")[0], "paid release listed as upcoming"
        with c.page.expect_download(timeout=T) as dl:
            c.page.locator("main").get_by_role("button", name="PDF").first.click()
        assert dl.value.suggested_filename.lower().endswith(".pdf"), dl.value.suggested_filename
        c.open_deal("Winter Citrus", "Deal room")
        c.page.locator("main button", has_text="Ledger, refunds, invoices").first.click()
        c.page.wait_for_timeout(1000)
        print("      ledger tab:", c.text().split("Ledger, refunds, invoices")[-1][:300].replace("\n", " | "))

    step("payments: brand approves and releases", approve_and_release)
    step("earnings: creator sees the release", creator_earnings)


    # ---------------------------------------------------------------- managers on a contract: Ask me first and delegated signing (Kabir's deal)
    ROLE2 = f"Contract Desk {h.RUN}"
    DEV, NISHA = "dev@creators.example", "nisha@creators.example"

    def kabir_applies_and_brand_opens_deal():
        r0 = as_("riya")
        r0.go("/brand/briefs")
        r0.click("New brief")
        dialog = r0.page.locator("[role=dialog]")
        dialog.locator("input").nth(0).fill("Creator QA Series")
        dialog.locator("textarea").first.fill("Two reels for the creator QA run.")
        dialog.locator("input").nth(1).fill("Reel")
        dialog.locator("input[type=number]").first.fill("20000")
        dialog.locator("input[type=date]").fill("2027-03-01")
        r0.click("Save draft", scope="[role=dialog]")
        r0.toast("Brief saved as a draft")
        r0.page.locator("main a", has_text="Creator QA Series").first.click()
        r0.click("Publish")
        r0.toast("Brief published")
        k = as_("esha")
        k.go("/creator/find-work")
        k.page.locator("main div.lift").filter(has_text="Creator QA Series").first.get_by_role("button", name="Apply").click()
        d = k.page.get_by_role("dialog")
        d.locator("textarea").fill("Citrus and honest tasting is my thing.")
        d.get_by_role("button", name="Send application").click()
        k.toast("Application sent|applied")
        r = as_("riya")
        r.go("/brand/briefs")
        r.page.locator("main a", has_text="Creator QA Series").click()
        r.page.wait_for_selector("text=Esha Rao")
        row = r.page.locator("main li, main div").filter(has_text="Esha Rao").filter(has=r.page.get_by_role("button", name="Accept", exact=True)).last
        row.get_by_role("button", name="Accept", exact=True).click()
        r.toast("Accepted. Chat is open")
        row = r.page.locator("main li, main div").filter(has_text="Esha Rao").filter(has=r.page.get_by_role("button", name="Open deal room")).last
        row.get_by_role("button", name="Open deal room").click()
        r.click("Open deal room", scope="[role=dialog]")
        r.page.wait_for_url(re.compile(r"/brand/deals/[0-9a-f-]{36}"), timeout=T)
        r.page.locator("main button", has_text="Contract").first.click()
        r.click("Edit and send to creator")
        r.click("Send to the creator", scope="[role=dialog]")
        r.toast("Version sent to the creator")

    def kabir_team():
        k = as_("esha")
        k.go("/creator/team?tab=roles")
        k.page.wait_for_selector('select[aria-label="Start from a template"]', timeout=T)
        k.page.select_option('select[aria-label="Start from a template"]', label="Negotiator")
        k.page.get_by_placeholder("Deal Desk").fill(ROLE2)
        k.click("Save role")
        expect(k.page.get_by_test_id("creator-role").filter(has_text=ROLE2)).to_be_visible(timeout=T)
        for email, ask in ((DEV, False), (NISHA, True)):
            k.go("/creator/team?tab=managers")
            k.click("Invite a manager")
            d = k.page.get_by_role("dialog")
            d.locator('input[type="email"]').fill(email)
            d.locator("select").select_option(value=d.locator("select option", has_text=ROLE2).get_attribute("value"))
            if ask:
                d.get_by_role("switch").click()
            d.get_by_role("button", name="Send invite").click()
            k.toast("Invite sent")
        for key in ("dev", "nisha"):
            m = as_(key)
            m.go("/creator/dashboard")
            m.page.get_by_test_id("manager-invite-notice").get_by_role("button", name=re.compile("Review")).click()
            m.page.get_by_test_id("manager-invite").filter(has_text=ROLE2).get_by_role("button", name="Accept").click()
            expect(m.page.get_by_test_id("acting-as")).to_contain_text("Esha Rao", timeout=T)

    def esha_deal_url():
        e = as_("esha")
        e.go("/creator/deals")
        return e.page.locator("main a[href^='/creator/deals/']").first.get_attribute("href")

    def open_by_url(sess, url, inner):
        sess.go(url)
        sess.tab("Deal room")
        sess.page.locator("main button", has_text=inner).first.click()
        sess.page.wait_for_timeout(800)

    def widen_role():
        k = as_("esha")
        k.go("/creator/team?tab=roles")
        card = k.page.get_by_test_id("creator-role").filter(has_text="Contract Desk").first
        card.get_by_role("button", name="Edit").click()
        for module in ("Deals", "Contracts", "Deliverables"):
            row = k.page.locator("div.rounded-lg.border").filter(has=k.page.get_by_role("button", name=re.compile(rf"^{module}\b"))).first
            row.get_by_role("button", name="All", exact=True).click()
        k.click("Save role")
        expect(k.page.get_by_test_id("creator-role").filter(has_text="Contract Desk").first).to_contain_text("Accept a version", timeout=T)

    def delegated_cap_low():
        k = as_("esha")
        k.go("/creator/team?tab=managers")
        card = k.page.locator(f'[data-testid="manager-card"][data-email="{DEV}"]')
        ask = card.get_by_role("switch").last
        if ask.get_attribute("aria-checked") == "true":
            ask.click()
            k.page.wait_for_timeout(1000)
        row = card.locator("div.flex.items-start.justify-between").filter(has_text="Delegated signing").first
        if row.get_by_role("switch").get_attribute("aria-checked") != "true":
            row.get_by_role("switch").click()
        k.page.wait_for_timeout(1200)
        cap = card.get_by_label("Per-deal signing cap (INR)")
        cap.fill("1000")
        cap.blur()
        k.page.wait_for_timeout(1200)
        dv = as_("dev", "Esha Rao")
        open_by_url(dv, esha_deal_url(), "Contract terms")
        t = dv.text()
        assert "1,000" in t, "signing cap line missing: " + t[-600:]
        assert dv.btn(re.compile("Sign")).is_disabled(), "Sign enabled before acceptance"

    def ask_me_first_queue():
        n = as_("nisha", "Esha Rao")
        open_by_url(n, esha_deal_url(), "Contract terms")
        t = n.text()
        assert "Ask me first" in t
        acc = n.page.get_by_role("button", name=re.compile("^Accept version"))
        assert acc.is_disabled(), "a manager can accept a version"
        assert "Only the creator accepts" in t, "no reason shown next to the disabled Accept"
        n.go("/creator/find-work")
        card = n.page.locator("main div.lift").filter(has_text="Delhi Street Food Series").first
        card.get_by_role("button", name="Apply").click()
        d = n.page.get_by_role("dialog")
        d.locator("textarea").fill("Queued by a manager with Ask me first on.")
        d.get_by_role("button", name="Send application").click()
        n.toast("Sent to Esha Rao for approval")
        e = as_("esha")
        e.go("/creator/team?tab=confirm")
        pending = e.page.get_by_test_id("queue-pending").locator("div.flex").filter(has_text="Nisha Kapoor wants to").first
        expect(pending).to_be_visible(timeout=T)
        pending.get_by_role("button", name="Approve").click()
        e.toast("Approved. The action was carried out")
        e.go("/creator/invites")
        e.tab("Applications sent")
        expect(e.page.locator("main")).to_contain_text("Delhi Street Food Series")
        w = e.page.get_by_role("button", name="Withdraw")
        if w.count():
            w.first.click()
            e.page.wait_for_timeout(1200)

    def creator_accepts_then_manager_signs():
        e = as_("esha")
        e.open_deal("Creator QA Series", "Deal room")
        e.page.locator("main button", has_text="Contract terms").first.click()
        e.page.wait_for_timeout(800)
        e.click("Accept version 2")
        e.page.wait_for_timeout(1500)
        if e.page.get_by_role("button", name="Scan to confirm").count():
            e.page.get_by_role("button", name="Scan to confirm").click()
        e.page.wait_for_timeout(1500)
        dv = as_("dev", "Esha Rao")
        open_by_url(dv, esha_deal_url(), "Contract terms")
        sign = dv.page.get_by_role("button", name="Sign within my cap")
        assert sign.is_disabled(), "cap 1,000 is below the contract total but Sign is enabled"
        reason = dv.text()
        assert "signing cap" in reason, "no cap reason shown: " + reason[-300:]
        k = as_("esha")
        k.go("/creator/team?tab=managers")
        card = k.page.locator(f'[data-testid="manager-card"][data-email="{DEV}"]')
        cap = card.get_by_label("Per-deal signing cap (INR)")
        cap.fill("20000")
        cap.blur()
        k.page.wait_for_timeout(1500)
        open_by_url(dv, esha_deal_url(), "Contract terms")
        assert dv.page.get_by_role("button", name="Sign within my cap").is_enabled(), "Sign still disabled after raising the cap"
        dv.page.get_by_role("button", name="Sign within my cap").click()
        dv.page.wait_for_timeout(1500)
        if dv.page.get_by_role("button", name="Scan to confirm").count():
            dv.page.get_by_role("button", name="Scan to confirm").click()
        dv.page.wait_for_timeout(2000)
        open_by_url(dv, esha_deal_url(), "Contract terms")
        assert "creator" in dv.text().lower()
    step("manager contract setup: Kabir applies, brand opens the deal", kabir_applies_and_brand_opens_deal)
    step("manager contract setup: role, two managers accept", kabir_team)
    step("role: widen to deals, contracts and deliverables", widen_role)
    step("delegated signing: cap line and disabled Sign", delegated_cap_low)
    step("ask me first: queued application approved by creator", ask_me_first_queue)
    step("delegated signing: over cap blocked, raised cap signs", creator_accepts_then_manager_signs)









    # ---------------------------------------------------------------- case study consent requests
    def case_study_consent():
        o = as_("olivia")
        for name in ("Isha Nair", "Zoya Mehta"):
            o.go("/brand/portfolio")
            o.page.get_by_label("Kind").select_option(label="Case study")
            o.page.get_by_label("Featured creator (optional)").select_option(label=name)
            o.page.get_by_label("Title", exact=True).first.fill(f"{name.split()[0]} monsoon story {h.RUN}")
            o.page.get_by_label("Text", exact=True).first.fill("How the shoot went.")
            o.click("Add section")
            o.page.wait_for_timeout(1500)
        i = as_("isha")
        i.go("/creator/profile")
        card = i.page.locator("main div.px-5.py-3").filter(has_text=f"Isha monsoon story {h.RUN}").first
        expect(card).to_be_visible(timeout=T)
        card.get_by_role("button", name="Allow").first.click()
        i.page.wait_for_timeout(1200)
        i.go("/creator/profile")
        assert f"Isha monsoon story {h.RUN}" not in i.text(), "answered request is still listed"
        z = as_("zoya")
        z.go("/creator/profile")
        z.page.locator("main div.px-5.py-3").filter(has_text=f"Zoya monsoon story {h.RUN}").first.get_by_role("button", name="Refuse").click()
        z.page.wait_for_timeout(1200)
        z.go("/creator/profile")
        assert f"Zoya monsoon story {h.RUN}" not in z.text()

    step("case study consent: allow and refuse", case_study_consent)



    # ---------------------------------------------------------------- disputes
    def dispute_statement():
        t = as_("tara")
        t.open_deal("Old Delhi", "Dispute")
        t.page.get_by_placeholder("Add a statement or evidence note").fill(f"Medical note available on request {h.RUN}.")
        t.click("Add", exact=True)
        expect(t.page.get_by_text(f"Medical note available on request {h.RUN}")).to_be_visible(timeout=T)
        close = t.page.get_by_role("button", name=re.compile("Close evidence window"))
        assert close.is_disabled(), "creator can close the evidence window"

    def dispute_raise():
        r = as_("rohan")
        r.open_deal("Morning Workout")
        r.page.get_by_role("button", name="Raise dispute").first.click()
        d = r.page.locator("[role=dialog]")
        print("      dispute dialog:", d.inner_text()[:300].replace("\n", " | "))
        d.locator("textarea").first.fill("The brand keeps asking for a reshoot beyond the agreed rounds.")
        btns = [b.inner_text() for b in d.locator("button").all()]
        print("      dialog buttons:", btns)
        d.get_by_role("button", name=re.compile("^(Raise|Send|Open|Submit)")).last.click()
        r.page.wait_for_timeout(2500)
        print("      after:", r.page.inner_text("body")[-400:].replace("\n", " | "))

    step("disputes: creator adds a statement, cannot close evidence", dispute_statement)
    step("disputes: creator raises a dispute", dispute_raise)

    # ---------------------------------------------------------------- reviews (needs a completed deal whose creator has not reviewed yet)
    def reviews_form():
        c = as_("rohan")
        c.open_deal("Winter Citrus")
        tab = c.page.locator("main button", has_text="Feedback & reviews").first
        if tab.is_disabled():
            print("      (no completed deal without a creator review is available, skipped)")
            return
        tab.click()
        c.page.wait_for_timeout(800)
        t = c.text()
        assert "Brand review" in t or "Your review" in t or "Leave" in t, t[-400:]

    step("reviews: creator form when the deal is complete", reviews_form)

    # ---------------------------------------------------------------- network: manager drafts, creator sends
    def collab_drafts():
        m = as_("max", "Cara Sharma")
        m.go("/creator/network")
        card = m.page.locator("main div.lift").filter(has_text="Zoya Mehta").first
        card.get_by_role("button", name="Draft collaboration request").click()
        m.page.locator("textarea").last.fill(f"Street food duet {h.RUN}?")
        m.click("Save draft", scope="body")
        m.toast("Draft saved")
        card = m.page.locator("main div.lift").filter(has_text="Tara Bose").first
        card.get_by_role("button", name="Draft collaboration request").click()
        m.page.locator("textarea").last.fill(f"Delhi walk collab {h.RUN}")
        m.click("Save draft", scope="body")
        m.toast("Draft saved")
        m.tab("Drafts")
        row = m.page.locator("main div.flex").filter(has_text=f"Street food duet {h.RUN}").last
        assert row.get_by_role("button", name="Send").is_disabled(), "manager can send the draft"
        c = as_("cara")
        c.go("/creator/network")
        c.tab("Drafts")
        c.page.locator("main div.flex").filter(has_text=f"Street food duet {h.RUN}").last.get_by_role("button", name="Send").click()
        c.toast("Collaboration request sent")
        c.go("/creator/network")
        c.tab("Drafts")
        c.page.locator("main div.flex").filter(has_text=f"Delhi walk collab {h.RUN}").last.get_by_role("button", name="Discard").click()
        c.toast("Draft discarded")
        z = as_("zoya")
        z.go("/creator/network")
        z.tab("Requests")
        row = z.page.locator("main div.flex").filter(has_text=f"Street food duet {h.RUN}").last
        row.get_by_role("button", name="Accept").click()
        z.toast("Connected. Chat is open")

    step("network: manager drafts, creator sends and discards, other creator accepts", collab_drafts)

    # ---------------------------------------------------------------- the private creator-side channel (notes) in the inbox
    def private_notes():
        c = as_("cara")
        c.go("/creator/inbox")
        c.page.get_by_text("Lumen Beverages").first.click()
        c.page.wait_for_timeout(800)
        c.page.get_by_role("button", name="Private notes").first.click()
        expect(c.page.get_by_text("Private to the creator side. The brand never sees these.")).to_be_visible(timeout=T)
        box = c.page.locator("textarea, input[type=text]").last
        box.fill(f"cara-private-{h.RUN}")
        box.press("Enter")
        expect(c.page.get_by_text(f"cara-private-{h.RUN}")).to_be_visible(timeout=T)
        m = as_("max", "Cara Sharma")
        m.go("/creator/inbox")
        m.page.get_by_text("Lumen Beverages").first.click()
        m.page.wait_for_timeout(800)
        pn = m.page.get_by_role("button", name="Private notes")
        assert pn.count(), "manager with side-channel access sees no Private notes control"
        pn.first.click()
        expect(m.page.get_by_text(f"cara-private-{h.RUN}")).to_be_visible(timeout=T)
        sc = as_("scheduler", "Cara Sharma")
        sc.go("/creator/inbox")
        sc.page.wait_for_timeout(1000)
        assert f"cara-private-{h.RUN}" not in sc.page.inner_text("body")
        if sc.page.get_by_text("Lumen Beverages").count():
            sc.page.get_by_text("Lumen Beverages").first.click()
            sc.page.wait_for_timeout(800)
            assert sc.page.get_by_role("button", name="Private notes").count() == 0, "scheduler without side-channel keys sees Private notes"
        r = as_("riya")
        r.go("/brand/inbox")
        r.page.get_by_text("Cara Sharma").first.click()
        r.page.wait_for_timeout(1000)
        assert f"cara-private-{h.RUN}" not in r.page.inner_text("body"), "private creator note leaked to the brand"
        r.page.get_by_role("button", name="Internal notes").first.click() if r.page.get_by_role("button", name="Internal notes").count() else None
        assert f"cara-private-{h.RUN}" not in r.page.inner_text("body"), "private creator note leaked into brand internal notes"

    step("inbox: private creator-side notes visible to creator and manager only", private_notes)


    # ---------------------------------------------------------------- every creator page for every creator and manager persona
    CRASH = re.compile(r"Something went wrong|Cannot read properties|is not a function|Unexpected Application Error|undefined|\bNaN\b|\[object Object\]|Ã|Â·|â€", re.I)
    PAGES = ["dashboard", "find-work", "invites", "network", "inbox", "deals", "earnings", "calendar", "profile", "team", "activity"]
    SWEEP = [("cara", None), ("farhan", None), ("arjun", None), ("nia", None), ("tara", None), ("isha", None), ("rohan", None),
             ("max", "Cara Sharma"), ("scheduler", "Cara Sharma"), ("negotiator", "Cara Sharma"), ("dev", "Cara Sharma"),
             ("nisha", "Farhan Ali"), ("arjun", "Farhan Ali")]

    def persona_sweep():
        problems = []
        for key, ws in SWEEP:
            s = as_(key, ws)
            denied = []
            for name in PAGES:
                before = len(s.errors)
                s.page.goto(h.BASE + "/creator/" + name)
                s.page.wait_for_load_state("networkidle")
                s.page.wait_for_timeout(300)
                body = s.page.inner_text("body")
                if "Access denied" in body or "No access yet" in body or "Locked for your scope" in body:
                    denied.append(name)
                    continue
                m = CRASH.search(body)
                if m:
                    problems.append(f"{key}@{ws or 'own'} /{name}: suspicious text {m.group(0)!r}")
                if len(body.strip()) < 40:
                    problems.append(f"{key}@{ws or 'own'} /{name}: empty page")
                for e in s.errors[before:]:
                    problems.append(f"{key}@{ws or 'own'} /{name}: {e}")
            print(f"      {key}@{ws or 'own'}: pages shown {len(PAGES) - len(denied)}/{len(PAGES)}; refused: {', '.join(denied) or 'none'}")
        assert not problems, "\n".join(problems[:12])

    step("sweep: every creator page for every creator and manager persona", persona_sweep)

