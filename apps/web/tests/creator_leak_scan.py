"""Lists the JSON keys the API sends to creator sessions, so a human can spot company-internal fields.

    apps/api/.venv/Scripts/python apps/web/tests/creator_leak_scan.py [http://localhost:5173]

Opens every creator page and every deal-room tab as a few creator and manager personas, records every JSON key
of every 200 response, then prints the keys that look company-internal (limits, approvals, internal notes,
members, budgets, other people's contact details or private rate floors) with the first URLs that carried them.
It also fails if a key from FORBIDDEN is present at all.
"""
import re
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, __file__.rsplit("creator_leak_scan", 1)[0])
sys.argv = [sys.argv[0]] + [a for a in sys.argv[1:] if a.startswith("http")]
import creator_browser as h  # noqa: E402

FORBIDDEN = {"approval_limit", "signing_limit", "release_limit", "internal_notes", "min_rate_floor", "backup_owner_name",
             "authorized_signatory", "is_funder", "budget_cap", "tax_id", "account_number", "second_approver_name",
             "requested_by_member_id", "second_approval_request_id"}
SUSPECT = re.compile(r"internal|limit|floor|budget|approv|tax|bank|email|phone|secret|token|signator|funder|member|branch|owner|margin|commission|hash", re.I)
PERSONAS = [("cara", None), ("farhan", None), ("rohan", None), ("tara", None), ("max", "Cara Sharma")]
PAGES = ["dashboard", "find-work", "invites", "network", "deals", "earnings", "calendar", "profile", "team", "activity"]
TABS = ["Contract", "Deliverables", "Payments", "Activity", "People & access", "Deal room",
        "People and activity", "Contract terms", "Files and dates", "Ledger, refunds, invoices"]


def walk(obj, url, keys):
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.setdefault(k, set()).add(url)
            walk(v, url, keys)
    elif isinstance(obj, list):
        for v in obj[:50]:
            walk(v, url, keys)


def main():
    keys = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for persona, workspace in PERSONAS:
            s = h.Session(browser, persona, workspace)

            def on_response(r):
                if "/api/v1/" in r.url and r.status == 200 and "json" in (r.headers.get("content-type") or ""):
                    try:
                        walk(r.json(), re.sub(r"[0-9a-f-]{36}", "{id}", r.url.split("/api/v1")[1].split("?")[0]), keys)
                    except Exception:
                        pass
            s.page.on("response", on_response)
            for name in PAGES:
                s.page.goto(h.BASE + "/creator/" + name)
                s.page.wait_for_load_state("networkidle")
            s.page.goto(h.BASE + "/creator/deals")
            s.page.wait_for_load_state("networkidle")
            link = s.page.locator("main a[href^='/creator/deals/']")
            if link.count():
                link.first.click()
                s.page.wait_for_load_state("networkidle")
                for tab in TABS:
                    b = s.page.locator("main button", has_text=tab).first
                    if b.count() and b.is_enabled():
                        b.click()
                        s.page.wait_for_timeout(500)
        browser.close()
    print("keys that look company-internal (check each by eye):")
    for k in sorted(keys):
        if SUSPECT.search(k):
            print(f"  {k:32} {sorted(keys[k])[:2]}")
    bad = sorted(FORBIDDEN & set(keys))
    print("FAIL: forbidden keys sent to creators: " + ", ".join(bad) if bad else "PASS: no forbidden key")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

