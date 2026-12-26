"""Demo agency campaign story, loaded with the extras by db.seed (python -m db.seed).

Talent Desk approached Lumen Beverages, Lumen accepted, and Max is the account lead (Olivia is Lumen's contact), so the two
companies have a chat thread. Lumen opened the "Festive Sparkle Campaign" brief to agencies and awarded Talent Desk a mandate:
the creator pays Talent Desk 10%, Lumen pays it nothing. Two creators are in it:

* Nisha agreed and Talent Desk proposed her. Sign in as Olivia, open Agencies, Proposed creators, and approve her: a claim, a
  chat thread and a deal appear.
* Esha was invited as a campaign-only creator. Sign in as Esha, open Agency, and review every fee before agreeing.

Nisha also lets Talent Desk see her opportunities and deal status. Cara is represented by nobody yet: propose Max to her
(Find creators) to walk the representation flow first. Northwind Talent is an agency that is not verified yet (Noor Winds, demo
persona northwind): its Opportunities, Brands and Find Creators show the locked state until verification_status is verified. Rates, fees and day counts come from the rows below and agency_rules.
"""
from datetime import timedelta

from psycopg.types.json import Jsonb

from .seed import insert, sid

KEYS: tuple[str, ...] = ("northwind",)  # Noor Winds owns the unverified agency
LUMEN, TD = sid("org"), sid("org:talent-desk")
LINK, MANDATE, BRIEF = sid("link:lumen:talent-desk"), sid("mandate:festive"), sid("brief:festive")
THREAD = sid("thread:lumen:talent-desk")


def seeded(conn) -> bool:
    return conn.execute("SELECT EXISTS (SELECT 1 FROM agency_mandates WHERE id = %s)", (MANDATE,)).fetchone()[0]


def unverified_agency(conn, now) -> None:
    """An agency whose verification is still pending: the seed flag that gates Opportunities, Brands and Find Creators."""
    owner, org = sid("user:northwind"), sid("org:northwind")
    insert(conn, "users", id=owner, email="northwind@talent.example", email_verified_at=now, full_name="Noor Winds",
           timezone="Asia/Kolkata", locale="en", status="active", signup_persona="agency", onboarding_completed_at=now,
           mfa_required=False)
    insert(conn, "organizations", id=org, name="Northwind Talent", slug="northwind-talent", kind="agency",
           base_currency="INR", verification_status="pending", hq_country="IN", created_by_user_id=owner,
           owner_user_id=owner)
    insert(conn, "org_settings", org_id=org)
    branch = conn.execute("INSERT INTO org_branches(org_id, name, city, country) VALUES (%s,'Main','Pune','IN') RETURNING id",
                          (org,)).fetchone()[0]
    insert(conn, "org_members", id=sid("member:northwind:noor"), org_id=org, user_id=owner, status="active",
           job_title="Agency owner", home_branch_id=branch, joined_at=now, last_active_at=now)


def seed(conn, now) -> None:
    unverified_agency(conn, now)
    max_user, max_member, olivia_member = sid("user:max"), sid("member:talent:max"), sid("member:olivia")
    conn.execute("UPDATE org_settings SET accepts_agency_approaches = true WHERE org_id = %s", (LUMEN,))
    conn.execute("UPDATE creators SET open_to_campaign_invites = true WHERE id = %s", (sid("creator:esha"),))

    insert(conn, "brand_agency_links", id=LINK, brand_org_id=LUMEN, agency_org_id=TD, brand_owner_member_id=olivia_member,
           agency_lead_member_id=max_member, status="linked",
           approach_message="We place food and lifestyle creators with launch campaigns.",
           requested_by_user_id=max_user, decided_by_user_id=sid("user:olivia"), decided_at=now - timedelta(days=20),
           created_at=now - timedelta(days=21))
    insert(conn, "chat_threads", id=THREAD, thread_type="brand_agency", org_id=LUMEN, agency_org_id=TD)
    insert(conn, "chat_thread_origins", thread_id=THREAD, origin_type="agency_link", agency_link_id=LINK)
    for side, user, member, label in (("brand", "olivia", olivia_member, "Lumen Beverages, contact Olivia Owner"),
                                      ("agency", "max", max_member, "Talent Desk, lead Max Manager")):
        insert(conn, "chat_participants", id=sid(f"participant:lumen-td:{side}"), thread_id=THREAD,
               user_id=sid(f"user:{user}"), side=side, org_member_id=member, label=label, is_primary_contact=True,
               branch_id=conn.execute("SELECT home_branch_id FROM org_members WHERE id=%s", (member,)).fetchone()[0])
    for i, (who, side, body, days) in enumerate((
            ("olivia", "brand", "Thanks for the approach. We have a festive campaign coming up.", 19),
            ("max", "agency", "Great. We have food and lifestyle creators ready. Can we pitch?", 19),
            ("olivia", "brand", "Yes, pitch on the Festive Sparkle brief. Fee terms in the pitch please.", 18))):
        insert(conn, "chat_messages", id=sid(f"message:lumen-td:{i}"), thread_id=THREAD,
               sender_participant_id=sid(f"participant:lumen-td:{side}"), sender_user_id=sid(f"user:{who}"),
               capacity="brand_member", body=body, created_at=now - timedelta(days=days))

    insert(conn, "briefs", id=BRIEF, org_id=LUMEN, branch_id=sid("branch:mum"), owner_member_id=sid("member:riya"),
           title="Festive Sparkle Campaign",
           description="Two creators show Lumen's festive citrus pack at a family table. Honest tasting, clear product shots.",
           budget_amount=60000, budget_cap=80000, currency="INR", deadline=now + timedelta(days=40),
           required_creator_count=2, status="open", published_at=now - timedelta(days=12))
    for position, (title, platform) in enumerate((("Festive table reel", "instagram"), ("Story set", "instagram")), 1):
        insert(conn, "brief_deliverables", brief_id=BRIEF, position=position, title=title, platform=platform, quantity=1,
               due_at=now + timedelta(days=35), acceptance_criteria="Pack visible, link in the description")
    insert(conn, "brief_platforms", brief_id=BRIEF, platform="instagram")
    for slug in ("food", "lifestyle"):
        conn.execute("INSERT INTO brief_genres(brief_id, genre_id) SELECT %s, id FROM genres WHERE slug = %s",
                     (BRIEF, slug))

    insert(conn, "agency_mandates", id=MANDATE, link_id=LINK, brand_org_id=LUMEN, agency_org_id=TD, brief_id=BRIEF,
           route="pitch", status="active",
           approach="Our food and lifestyle creators have run six launch campaigns. We curate and brief them for you.",
           timeline="Creators confirmed within a week of award", fee_payer="creator", creator_fee_percent=10,
           created_by_member_id=max_member, submitted_at=now - timedelta(days=11), decided_by_user_id=sid("user:olivia"),
           decided_at=now - timedelta(days=10), created_at=now - timedelta(days=12))

    expiry = conn.execute("SELECT value FROM agency_rules WHERE key = 'campaign_invite_expiry_days'").fetchone()[0]
    snapshot = {"agency_name": "Talent Desk", "brand_name": "Lumen Beverages", "brief_title": "Festive Sparkle Campaign",
                "proposed_rate": 35000, "currency": "INR",
                "fee": {"payer": "creator", "creator_percent": 10, "creator_amount": 3500, "brand_terms": None, "version": 1}}
    insert(conn, "mandate_creators", id=sid("slot:festive:nisha"), mandate_id=MANDATE, brief_id=BRIEF,
           creator_id=sid("creator:nisha"), relationship="represented", status="proposed", proposed_rate=35000,
           currency="INR", invite_message="A food and style crossover for Lumen's festive pack.",
           invited_by_member_id=max_member, invited_at=now - timedelta(days=6), expires_at=now + timedelta(days=1),
           consented_at=now - timedelta(days=5), consented_by_user_id=sid("user:nisha"), consented_fee_version=1,
           consented_terms=Jsonb(snapshot), proposed_at=now - timedelta(days=4))
    insert(conn, "mandate_creators", id=sid("slot:festive:esha"), mandate_id=MANDATE, brief_id=BRIEF,
           creator_id=sid("creator:esha"), relationship="campaign_only", status="invited", proposed_rate=25000,
           currency="INR", invite_message="Street food explorer, a good fit for the festive table.",
           invited_by_member_id=max_member, invited_at=now - timedelta(days=1),
           expires_at=now + timedelta(days=expiry - 1))

    # Nisha lets Talent Desk see her opportunities and deal status (terms and amounts stay off).
    conn.execute("""
        UPDATE agency_representations SET share_opportunities = true, share_deal_status = true,
            visibility_changed_at = %s WHERE id = %s
        """, (now - timedelta(days=5), sid("representation:talent:nisha")))

    for recipient, kind, title, body, creator, org in (
            ("olivia", "agency.creator_proposed", "Talent Desk proposes Nisha Kapoor", "Festive Sparkle Campaign", None, LUMEN),
            ("esha", "agency.campaign_invite", "Talent Desk wants to put you forward for Festive Sparkle Campaign",
             "Brand: Lumen Beverages. Review every fee before you decide.", sid("creator:esha"), None)):
        conn.execute("""
            INSERT INTO notifications(recipient_user_id, context_party, org_id, creator_id, type, title, body,
                                      entity_type, deep_link, created_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,'agency_mandate',%s,%s)
            """, (sid(f"user:{recipient}"), "brand" if org else "creator", org, creator, kind, title, body,
                  "/brand/agencies?tab=proposals" if org else "/creator/agency", now - timedelta(hours=3)))
    conn.execute("""
        INSERT INTO audit_log(occurred_at, actor_user_id, actor_capacity, on_behalf_of_party, on_behalf_of_org_id,
                              action, entity_type, entity_id, metadata)
        VALUES (%s,%s,'brand_member','brand',%s,'pitch.submitted','agency_mandate',%s,%s)
        """, (now - timedelta(days=11), max_user, TD, MANDATE, Jsonb({"brief_id": str(BRIEF)})))
