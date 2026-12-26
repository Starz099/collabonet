"""Demo data for local development and previews.

    python -m db.seed                 load the demo data (does nothing if it is already there)
    python -m db.seed --baseline      load only the baseline the rule tests use, without the extra demo data
    python -m db.seed --test          load it into TEST_DATABASE_URL (the Neon test branch)
    python -m db.seed --production-ok allow running when APP_ENV=production

Everything goes through the real tables, triggers and state machines, so the data also proves the
rules hold: claims before invites, acceptance before chat, signatures before funding, approval
before release. IDs are derived from fixed keys (uuid5), so rows keep the same id on every database.
The whole load is one transaction: it either lands completely or not at all.

Seed users are fixture identities. They have no password and no Neon Auth identity. Each one gets a
"demo:<key>" subject, which only the local demo sign-in (DEMO_AUTH=true, never production) can use.
Neon never issues that prefix and the API rejects it on Neon tokens. Never link an Auth identity to
these rows by email.
"""
import hashlib
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import psycopg
from psycopg import sql

from modules.rbac import keys as k

from .connection import database_url, describe, test_database_url

NAMESPACE = uuid.UUID("6f1b6a52-3c1e-4d8e-9a57-0c011ab00e00")
ORG_SLUG = "lumen-beverages"


def sid(key: str) -> uuid.UUID:
    """Stable id for a seed row."""
    return uuid.uuid5(NAMESPACE, key)


def insert(conn: psycopg.Connection, table: str, **cols) -> None:
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.Identifier(c) for c in cols),
        sql.SQL(", ").join(sql.Placeholder() for _ in cols),
    )
    conn.execute(query, list(cols.values()))


def update(conn: psycopg.Connection, table: str, row_id: uuid.UUID, **cols) -> None:
    query = sql.SQL("UPDATE {} SET {} WHERE id = %s").format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(c)) for c in cols),
    )
    cur = conn.execute(query, [*cols.values(), row_id])
    if cur.rowcount != 1:
        raise RuntimeError(f"update of {table} {row_id} touched {cur.rowcount} rows")


def lookup(conn: psycopg.Connection, query: str, *params):
    row = conn.execute(query, params).fetchone()
    if row is None:
        raise RuntimeError(f"seed lookup found nothing: {query} {params}")
    return row[0]


def already_seeded(conn: psycopg.Connection) -> bool:
    return conn.execute("SELECT EXISTS (SELECT 1 FROM organizations WHERE slug = %s)", (ORG_SLUG,)).fetchone()[0]


def network_seeded(conn) -> bool:
    return conn.execute(
        "SELECT EXISTS (SELECT 1 FROM creator_connections WHERE id = %s)",
        (sid("connection:nia-kabir"),),
    ).fetchone()[0]


def schema_ready(conn: psycopg.Connection) -> bool:
    return conn.execute(
        "SELECT to_regclass('public.schema_migrations') IS NOT NULL AND to_regclass('public.users') IS NOT NULL"
    ).fetchone()[0]


# ----------------------------------------------------------------------------
# sections
# ----------------------------------------------------------------------------
def seed_users(conn, now):
    people = [
        # key, email, name, persona, mfa
        ("olivia", "olivia@lumen.example", "Olivia Owner", "brand", True),
        ("bela", "bela@lumen.example", "Bela Brandmanager", "brand", True),
        ("riya", "riya@lumen.example", "Riya Mumbai", "brand", False),
        ("aman", "aman@lumen.example", "Aman Delhi", "brand", False),
        ("fiona", "fiona@lumen.example", "Fiona Finance", "brand", True),
        ("cara", "cara@creators.example", "Cara Sharma", "creator", False),
        ("dev", "dev@creators.example", "Dev Patel", "creator", False),
        ("esha", "esha@creators.example", "Esha Rao", "creator", False),
        ("farhan", "farhan@creators.example", "Farhan Ali", "creator", False),
        ("max", "max@talent.example", "Max Manager", "creator", False),
        ("staff", "panel@collabonet.example", "Priya Panel", None, True),
        ("maya", "maya@creators.example", "Maya Iyer", "creator", False),
        ("arjun", "arjun@creators.example", "Arjun Bose", "creator", False),
        ("nisha", "nisha@creators.example", "Nisha Kapoor", "creator", False),
    ]
    for key, email, name, persona, mfa in people:
        insert(
            conn, "users",
            id=sid(f"user:{key}"), email=email, email_verified_at=now, full_name=name,
            timezone="Asia/Kolkata", locale="en", status="active", signup_persona=persona,
            onboarding_completed_at=now, mfa_required=mfa,
        )
    insert(conn, "platform_staff", user_id=sid("user:staff"), staff_role="panel_reviewer")


def seed_brand(conn, now):
    org, owner = sid("org"), sid("user:olivia")
    insert(
        conn, "organizations",
        id=org, name="Lumen Beverages", legal_name="Lumen Beverages Pvt Ltd", slug=ORG_SLUG,
        kind="brand", base_currency="INR", verification_status="verified", hq_country="IN",
        created_by_user_id=owner, owner_user_id=owner,
    )
    insert(conn, "org_settings", org_id=org, manager_contact_lock="strict")
    insert(conn, "verification_records", subject_type="organization", subject_id=org, kind="business",
           status="verified", provider="demo", badge_label="Verified brand", verified_at=now)
    for key, name, city, country in (("ny", "New York", "New York", "US"), ("del", "Delhi", "New Delhi", "IN"),
                                     ("mum", "Mumbai", "Mumbai", "IN"), ("africa", "Africa", "Nairobi", "KE")):
        insert(conn, "org_branches", id=sid(f"branch:{key}"), org_id=org, name=name, city=city,
               country=country, timezone="Asia/Kolkata")

    # Custom roles only. Olivia is the owner through organizations.owner_user_id and holds no role.
    from .seed_roles import assign, create_org_role
    roles = {name: create_org_role(conn, org, name, role_id=sid(f"role:lumen:{name.lower().replace(' ', '-')}"))
             for name in ("Brand Manager", "Branch Manager", "Marketing Employee", "Finance", "Viewer")}
    role_for = {"olivia": None, "bela": "Brand Manager", "riya": "Marketing Employee",
                "aman": "Marketing Employee", "fiona": "Finance"}
    members = [
        # key, user, title, role, branch
        ("olivia", "olivia", "Founder", "owner", None),
        ("bela", "bela", "Head of Brand", "brand_manager", None),
        ("riya", "riya", "Marketing Lead, Mumbai", "marketing", "mum"),
        ("aman", "aman", "Marketing Lead, Delhi", "marketing", "del"),
        ("fiona", "fiona", "Finance Controller", "finance", None),
    ]
    for key, user, title, _role, branch in members:
        insert(conn, "org_members", id=sid(f"member:{key}"), org_id=org, user_id=sid(f"user:{user}"),
               status="active", job_title=title, home_branch_id=sid(f"branch:{branch}") if branch else None,
               joined_at=now, last_active_at=now)
    for key, _user, _title, _role, branch in members:
        role_name = role_for[key]
        if role_name:
            assign(conn, org, sid(f"member:{key}"), roles[role_name],
                   sid(f"branch:{branch}") if branch else None)
    # key: signatory, funder, approval, signing, release, spend. NULL limit = unlimited.
    authority = {
        "olivia": (True, True, None, None, None, None),
        "bela": (True, True, None, 200000, None, None),
        "riya": (False, False, 50000, 0, 5000, 0),
        "aman": (False, False, 50000, 0, 5000, 0),
        "fiona": (False, True, 0, 0, None, 0),
    }
    for key, (sig, fund, appr, sign, rel, spend) in authority.items():
        insert(conn, "org_member_authority", member_id=sid(f"member:{key}"), org_id=org,
               is_authorized_signatory=sig, is_funder=fund, approval_limit=appr,
               signing_limit=sign, release_limit=rel, spend_limit=spend)
    for key in ("mum", "del"):
        insert(conn, "branch_budgets", org_id=org, branch_id=sid(f"branch:{key}"),
               period_start=now.date().replace(month=1, day=1), period_end=now.date().replace(month=12, day=31),
               amount=500000, currency="INR", assigned_by_member_id=sid("member:olivia"))


CREATORS = [
    # key, display, handle, headline, city, verification, genres
    ("cara", "Cara Sharma", "cara.creates", "Food and lifestyle reels", "Mumbai", "verified", ["food", "lifestyle"]),
    ("dev", "Dev Patel", "devtravels", "Travel films from the road", "Bengaluru", "verified", ["travel", "entertainment"]),
    ("esha", "Esha Rao", "eshaeats", "Street food explorer", "Hyderabad", "not_started", ["food"]),
    ("farhan", "Farhan Ali", "farhanfit", "Strength training and nutrition", "New Delhi", "verified", ["fitness", "sports"]),
    ("maya", "Maya Iyer", "mayamakes", "Slow living and plant-based food", "Pune", "verified", ["food", "lifestyle"]),
    ("arjun", "Arjun Bose", "arjunframes", "Travel photographer and filmmaker", "Kolkata", "not_started", ["travel", "entertainment"]),
    ("nisha", "Nisha Kapoor", "nishastyles", "Everyday style and beauty", "Jaipur", "verified", ["lifestyle", "entertainment"]),
]


def seed_creators(conn, now):
    for key, display, handle, headline, city, verification, genres in CREATORS:
        cid = sid(f"creator:{key}")
        insert(conn, "creators", id=cid, owner_user_id=sid(f"user:{key}"), display_name=display, handle=handle,
               headline=headline, bio=f"{headline}. Demo profile.", city=city, country="IN",
               languages=["en", "hi"], verification_status=verification)
        for slug in genres:
            conn.execute("INSERT INTO creator_genres(creator_id, genre_id) SELECT %s, id FROM genres WHERE slug = %s",
                         (cid, slug))
        if verification == "verified":
            insert(conn, "verification_records", subject_type="creator", subject_id=cid, kind="identity",
                   status="verified", provider="demo", badge_label="Verified creator", verified_at=now)
        insert(conn, "creator_private_settings", creator_id=cid, min_rate_floor=3000, min_rate_currency="INR")

    platforms = {
        "cara": [("instagram", "cara.creates", 182000, 41000, 4.8), ("youtube", "CaraCreates", 64000, 12000, 3.1)],
        "dev": [("youtube", "devtravels", 410000, 95000, 5.4)],
        "esha": [("instagram", "eshaeats", 23000, 6000, 6.2)],
        "farhan": [("instagram", "farhanfit", 98000, 22000, 4.1), ("youtube", "FarhanFit", 51000, 9000, 3.6)],
        "maya": [("instagram", "mayamakes", 74000, 18500, 5.2), ("youtube", "MayaMakes", 29000, 8300, 4.1)],
        "arjun": [("youtube", "arjunframes", 127000, 36000, 6.4)],
        "nisha": [("instagram", "nishastyles", 52000, 11000, 5.8), ("youtube", "NishaStyles", 18000, 4200, 4.9)],
    }
    verified_creators = {creator[0] for creator in CREATORS if creator[5] == "verified"}
    for key, rows in platforms.items():
        for plat, handle, followers, views, eng in rows:
            insert(conn, "creator_platforms", id=sid(f"platform:{key}:{plat}"), creator_id=sid(f"creator:{key}"),
                   platform=plat, handle=handle, profile_url=f"https://{plat}.example/{handle}",
                   follower_count=followers, avg_views=views, engagement_rate=eng,
                   is_verified=key in verified_creators, last_synced_at=now)
    for bucket, share in (("18-24", 38), ("25-34", 44), ("35-44", 18)):
        insert(conn, "creator_audience_breakdown", platform_id=sid("platform:cara:instagram"),
               dimension="age", bucket=bucket, share=share)
    for bucket, share in (("IN", 82), ("AE", 7), ("US", 4)):
        insert(conn, "creator_audience_breakdown", platform_id=sid("platform:cara:instagram"),
               dimension="country", bucket=bucket, share=share)

    rates = {
        "cara": [("instagram", "reel", 8000), ("instagram", "story", 2500), ("youtube", "video", 20000)],
        "dev": [("youtube", "video", 45000)],
        "esha": [("instagram", "reel", 3500)],
        "farhan": [("instagram", "reel", 6000)],
        "maya": [("instagram", "reel", 9500), ("youtube", "video", 18000)],
        "arjun": [("youtube", "video", 32000)],
        "nisha": [("instagram", "reel", 7500), ("instagram", "story", 2200)],
    }
    for key, rows in rates.items():
        for plat, kind, amount in rows:
            insert(conn, "creator_rates", creator_id=sid(f"creator:{key}"), platform=plat,
                   deliverable_type=kind, amount=amount, currency="INR")
    # Every creator can receive a contract in the demo, not only the ones with a signed deal already.
    for key, display, _handle, _headline, _city, _verification, _genres in CREATORS:
        if key in {"cara", "farhan"}:  # seeded with their signed deals below
            continue
        created = now - timedelta(days=3)
        insert(conn, "creator_payout_accounts", id=sid(f"payout:{key}"), creator_id=sid(f"creator:{key}"),
               provider="demo_psp", provider_ref=f"acct_demo_{key}", holder_name=display,
               account_mask="****4242", country="IN", currency="INR", status="active", is_primary=True,
               created_by_user_id=sid(f"user:{key}"), created_at=created,
               usable_from=created + timedelta(hours=48))
    insert(conn, "creator_portfolio_items", creator_id=sid("creator:cara"), title="Monsoon chai reel",
           platform="instagram", brand_name="Chai Co", external_url="https://instagram.example/p/demo1")

    # Payout account is past its 48 hour cooling-off, so contracts can name it as payee.
    created = now - timedelta(days=3)
    insert(conn, "creator_payout_accounts", id=sid("payout:cara"), creator_id=sid("creator:cara"),
           provider="demo_psp", provider_ref="acct_demo_cara", holder_name="Cara Sharma",
           account_mask="****4242", country="IN", currency="INR", status="active", is_primary=True,
           created_by_user_id=sid("user:cara"), created_at=created, usable_from=created + timedelta(hours=48))

    # Cara's manager roles are custom roles owned by her creator profile. Managers are assigned
    # below; the creator herself needs no role.
    from .seed_roles import create_creator_role
    roles = {name: create_creator_role(conn, sid("creator:cara"), name,
                                       role_id=sid(f"creator-role:cara:{name.lower()}"))
             for name in ("Scheduler", "Negotiator", "Operator")}
    insert(conn, "creator_managers", id=sid("manager:cara:max"), creator_id=sid("creator:cara"),
           manager_user_id=sid("user:max"), invited_email="max@talent.example", status="active",
           role_id=roles["Operator"], invited_by_user_id=sid("user:cara"), accepted_at=now, verified_at=now)


def seed_engage(conn, now):
    org = sid("org")
    insert(conn, "briefs", id=sid("brief:summer"), org_id=org, branch_id=sid("branch:mum"),
           owner_member_id=sid("member:riya"), title="Summer Cooler Reel Campaign",
           description="Two short videos showing Lumen's new citrus cooler in a real summer routine.",
           budget_amount=10000, budget_cap=20000, currency="INR", deadline=now + timedelta(days=45),
           min_followers=20000, required_creator_count=1, status="open", published_at=now - timedelta(days=5))
    insert(conn, "briefs", id=sid("brief:monsoon"), org_id=org, branch_id=sid("branch:del"),
           owner_member_id=sid("member:aman"), title="Monsoon Launch (draft)",
           description="Draft: creators for the monsoon flavour launch.",
           budget_amount=50000, budget_cap=30000, currency="INR", status="draft")
    for pos, title, plat in ((1, "Reel", "instagram"), (2, "Story set", "instagram")):
        insert(conn, "brief_deliverables", brief_id=sid("brief:summer"), position=pos, title=title,
               platform=plat, quantity=1, due_at=now + timedelta(days=30),
               acceptance_criteria="Product visible in the first 5 seconds" if pos == 1 else "Three frames with link sticker")
    insert(conn, "brief_platforms", brief_id=sid("brief:summer"), platform="instagram")
    for slug in ("food", "lifestyle"):
        conn.execute("INSERT INTO brief_genres(brief_id, genre_id) SELECT %s, id FROM genres WHERE slug = %s",
                     (sid("brief:summer"), slug))

    events = [
        ("launch", "walk_in", "Lumen Launch Party", 50, "mum", "riya", 10),
        ("dinner", "invite_only", "VIP Tasting Dinner", 5, "mum", "riya", 12),
    ]
    for key, mode, title, capacity, branch, owner, days in events:
        start = now + timedelta(days=days)
        insert(conn, "events", id=sid(f"event:{key}"), org_id=org, branch_id=sid(f"branch:{branch}"),
               owner_member_id=sid(f"member:{owner}"), mode=mode, title=title,
               description="Demo event.", venue_name="Lumen Taproom", city="Mumbai", country="IN",
               starts_at=start, ends_at=start + timedelta(hours=3), capacity=capacity,
               status="published", published_at=now - timedelta(days=2))
        insert(conn, "event_deliverables", event_id=sid(f"event:{key}"), position=1, title="Event story",
               platform="instagram")
        insert(conn, "event_platforms", event_id=sid(f"event:{key}"), platform="instagram")
    insert(conn, "event_genres", event_id=sid("event:launch"),
           genre_id=lookup(conn, "SELECT id FROM genres WHERE slug = 'food'"))

    # Walk-in registration by a verified creator, and an inbound application.
    insert(conn, "event_registrations", id=sid("registration:farhan"), org_id=org, event_id=sid("event:launch"),
           creator_id=sid("creator:farhan"), status="confirmed", joined_by_user_id=sid("user:farhan"),
           confirmed_at=now)
    insert(conn, "applications", id=sid("application:dev"), org_id=org, brief_id=sid("brief:summer"),
           creator_id=sid("creator:dev"), submitted_by_user_id=sid("user:dev"),
           pitch="I can shoot a 60 second road-trip reel with the cooler as the hero.",
           proposed_rate=9000, currency="INR")

    # Outreach: Riya claims Cara, invites her, Cara accepts. One brand, one voice.
    granted = conn.execute(
        "SELECT granted FROM fn_claim_creator(%s, %s, %s, %s, %s)",
        (org, sid("creator:cara"), sid("member:riya"), sid("branch:mum"), sid("brief:summer")),
    ).fetchone()[0]
    if not granted:
        raise RuntimeError("seed claim was refused")
    claim = lookup(conn, "SELECT id FROM outreach_claims WHERE org_id = %s AND creator_id = %s AND released_at IS NULL",
                   org, sid("creator:cara"))
    insert(conn, "invitations", id=sid("invitation:cara"), org_id=org, creator_id=sid("creator:cara"),
           target="brief", brief_id=sid("brief:summer"), claim_id=claim, sent_by_member_id=sid("member:riya"),
           status="invited", message="Loved your chai reel. Would you shoot our summer cooler?",
           sent_at=now - timedelta(days=3), expires_at=now + timedelta(days=4))
    update(conn, "invitations", sid("invitation:cara"), status="accepted", responded_at=now - timedelta(days=2),
           responded_by_user_id=sid("user:cara"))


def seed_chat(conn, now):
    org, cara = sid("org"), sid("creator:cara")
    insert(conn, "chat_threads", id=sid("thread:cara"), thread_type="brand_creator", org_id=org, creator_id=cara)
    insert(conn, "chat_thread_origins", thread_id=sid("thread:cara"), origin_type="invitation",
           invitation_id=sid("invitation:cara"))
    participants = [
        ("riya", "riya", "brand", "Lumen Beverages, contact Riya", dict(org_member_id=sid("member:riya"),
            branch_id=sid("branch:mum"), is_primary_contact=True, role_label="Marketing, Mumbai")),
        ("cara", "cara", "creator", "Creator", {}),
        ("max", "max", "creator", "Manager", dict(creator_manager_id=sid("manager:cara:max"))),
    ]
    for key, user, side, label, extra in participants:
        insert(conn, "chat_participants", id=sid(f"participant:{key}"), thread_id=sid("thread:cara"),
               user_id=sid(f"user:{user}"), side=side, label=label, **extra)
    script = [
        ("riya", "self", "Hi Cara, thanks for accepting. Shall we agree on two deliverables?", 90),
        ("cara", "self", "Yes. One reel and a story set works for me.", 75),
        ("max", "manager_on_behalf", "Confirming we can deliver both within three weeks.", 60),
    ]
    sender_capacity = {"riya": "brand_member"}
    for i, (key, capacity, body, minutes_ago) in enumerate(script):
        insert(conn, "chat_messages", id=sid(f"message:{i}"), thread_id=sid("thread:cara"),
               sender_participant_id=sid(f"participant:{key}"), sender_user_id=sid(f"user:{key}"),
               capacity=sender_capacity.get(key, capacity), body=body, created_at=now - timedelta(minutes=minutes_ago))


def seed_creator_network(conn, now):
    people = [
        ("nia", "nia@creators.example", "Nia Banerjee"),
        ("kabir", "kabir@creators.example", "Kabir Mehta"),
    ]
    for key, email, name in people:
        conn.execute(
            """INSERT INTO users(id,email,email_verified_at,full_name,timezone,locale,status,
                                 signup_persona,onboarding_completed_at,mfa_required)
               VALUES (%s,%s,%s,%s,'Asia/Kolkata','en','active','creator',%s,false)
               ON CONFLICT (id) DO NOTHING""",
            (sid(f"user:{key}"), email, now, name, now),
        )

    creators = [
        ("nia", "Nia Banerjee", "niaplantbased", "Plant-forward food and sustainable living", "Pune",
         ["food", "lifestyle"], ("instagram", "niaplantbased", 18500, 5400, 5.7)),
        ("kabir", "Kabir Mehta", "kabirframes", "Travel filmmaking and outdoor storytelling", "Jaipur",
         ["travel", "entertainment"], ("youtube", "kabirframes", 212000, 38000, 4.9)),
    ]
    for key, display, handle, headline, city, genres, platform in creators:
        creator_id = sid(f"creator:{key}")
        conn.execute(
            """INSERT INTO creators(id,owner_user_id,display_name,handle,headline,bio,city,country,languages,
                                    verification_status)
               VALUES (%s,%s,%s,%s,%s,%s,%s,'IN',%s,'not_started')
               ON CONFLICT (id) DO NOTHING""",
            (creator_id, sid(f"user:{key}"), display, handle, headline, f"{headline}. Demo profile.",
             city, ["en", "hi"]),
        )
        for genre in genres:
            genre_id = lookup(conn, "SELECT id FROM genres WHERE slug = %s", genre)
            conn.execute(
                "INSERT INTO creator_genres(creator_id,genre_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                (creator_id, genre_id),
            )
        conn.execute(
            "INSERT INTO creator_private_settings(creator_id,min_rate_floor,min_rate_currency) "
            "VALUES (%s,3000,'INR') ON CONFLICT (creator_id) DO NOTHING",
            (creator_id,),
        )
        platform_name, platform_handle, followers, views, engagement = platform
        conn.execute(
            """INSERT INTO creator_platforms(id,creator_id,platform,handle,profile_url,follower_count,
                                             avg_views,engagement_rate,last_synced_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (id) DO NOTHING""",
            (sid(f"platform:{key}:{platform_name}"), creator_id, platform_name, platform_handle,
             f"https://{platform_name}.example/{platform_handle}", followers, views, engagement, now),
        )
        conn.execute(
            """INSERT INTO creator_rates(id,creator_id,platform,deliverable_type,amount,currency)
               VALUES (%s,%s,%s,'reel',6000,'INR')
               ON CONFLICT (id) DO NOTHING""",
            (sid(f"rate:{key}:{platform_name}:reel"), creator_id, platform_name),
        )

    pairs = [
        ("nia-kabir", "nia", "kabir", [
            ("nia", "I loved your trail film. Want to plan a food-and-travel series together?", 180),
            ("kabir", "Absolutely! We could start with a weekend guide and local plant-based spots.", 125),
            ("nia", "Perfect. I will draft a route and share a few locations.", 55),
        ]),
        ("kabir-maya", "kabir", "maya", [
            ("maya", "Your Jaipur market video was lovely. I would love to collaborate on a local-food guide.", 240),
            ("kabir", "Thanks, Maya! A plant-based tasting route would be a great follow-up.", 165),
            ("maya", "Let's do it. I can send an outline this week.", 80),
        ]),
    ]
    for pair_key, left, right, messages in pairs:
        left_creator, right_creator = sid(f"creator:{left}"), sid(f"creator:{right}")
        left_user, right_user = sid(f"user:{left}"), sid(f"user:{right}")
        request_id = sid(f"collab-request:{pair_key}")
        thread_id = sid(f"thread:network:{pair_key}")
        requested_at = now - timedelta(days=2)
        responded_at = now - timedelta(days=1)
        insert(
            conn, "creator_connections", id=sid(f"connection:{pair_key}"),
            requester_creator_id=left_creator, addressee_creator_id=right_creator,
            status="accepted", requested_by_user_id=left_user, responded_at=responded_at,
            created_at=requested_at,
        )
        insert(
            conn, "collab_requests", id=request_id, from_creator_id=left_creator,
            to_creator_id=right_creator, title="Creator friend collaboration",
            message="Let's plan a sample project together.", status="accepted",
            sent_by_user_id=left_user, responded_by_user_id=right_user,
            responded_at=responded_at, created_at=requested_at,
        )
        insert(
            conn, "chat_threads", id=thread_id, thread_type="creator_creator",
            creator_id=left_creator, other_creator_id=right_creator,
        )
        insert(
            conn, "chat_thread_origins", thread_id=thread_id, origin_type="collab_request",
            collab_request_id=request_id,
        )
        for key in (left, right):
            insert(
                conn, "chat_participants", id=sid(f"participant:network:{pair_key}:{key}"),
                thread_id=thread_id, user_id=sid(f"user:{key}"), side="creator", label="Creator",
            )
        for index, (sender, body, minutes_ago) in enumerate(messages):
            insert(
                conn, "chat_messages", id=sid(f"message:network:{pair_key}:{index}"),
                thread_id=thread_id,
                sender_participant_id=sid(f"participant:network:{pair_key}:{sender}"),
                sender_user_id=sid(f"user:{sender}"), capacity="self", body=body,
                created_at=now - timedelta(minutes=minutes_ago),
            )


def ensure_demo_rbac(conn, now):
    """One demo identity for every seeded company role and creator-manager role."""
    from .seed_roles import create_creator_role, create_org_role

    people = [
        ("branch-manager", "branch.manager@lumen.example", "Meera Iyer", "brand"),
        ("viewer", "viewer@lumen.example", "Sana Khan", "brand"),
        ("scheduler", "scheduler@talent.example", "Tanvi Rao", "creator"),
        ("negotiator", "negotiator@talent.example", "Pranav Kulkarni", "creator"),
    ]
    changed = False
    for key, email, name, persona in people:
        result = conn.execute(
            """INSERT INTO users(id,email,email_verified_at,full_name,timezone,locale,status,
                                 signup_persona,onboarding_completed_at,mfa_required)
               VALUES (%s,%s,%s,%s,'Asia/Kolkata','en','active',%s,%s,false)
               ON CONFLICT (id) DO NOTHING""",
            (sid(f"user:{key}"), email, now, name, persona, now),
        )
        changed |= result.rowcount > 0

    org = sid("org")
    roles = {name: sid(f"role:lumen:{name.lower().replace(' ', '-')}")
             for name in ("Brand Manager", "Branch Manager", "Marketing Employee", "Finance", "Viewer")}
    members = [
        ("branch-manager", "Branch Manager", "Branch Manager, Mumbai", sid("branch:mum")),
        ("viewer", "Viewer", "Read-only reviewer", None),
    ]
    for key, role_name, title, branch in members:
        result = conn.execute(
            """INSERT INTO org_members(id,org_id,user_id,status,job_title,home_branch_id,joined_at,last_active_at)
               VALUES (%s,%s,%s,'active',%s,%s,%s,%s)
               ON CONFLICT (org_id,user_id) DO NOTHING""",
            (sid(f"member:{key}"), org, sid(f"user:{key}"), title, branch, now, now),
        )
        changed |= result.rowcount > 0
        member_id = sid(f"member:{key}")
        role_id = roles[role_name]
        if conn.execute("SELECT NOT EXISTS (SELECT 1 FROM org_roles WHERE id=%s)", (role_id,)).fetchone()[0]:
            create_org_role(conn, org, role_name, role_id=role_id)
            changed = True
        assigned = conn.execute(
            """INSERT INTO org_member_roles(org_id,member_id,role_id,branch_id)
               SELECT %s,%s,%s,%s
               WHERE NOT EXISTS (
                 SELECT 1 FROM org_member_roles
                  WHERE member_id=%s AND role_id=%s
                    AND COALESCE(branch_id,'00000000-0000-0000-0000-000000000000'::uuid)
                        =COALESCE(%s,'00000000-0000-0000-0000-000000000000'::uuid)
                    AND revoked_at IS NULL
               )""",
            (org, member_id, role_id, branch, member_id, role_id, branch),
        )
        changed |= assigned.rowcount > 0
        authority = (False, False, 0, 0, 0, 0) if role_name == "Viewer" else (False, False, 30000, 0, 5000, 0)
        result = conn.execute(
            """INSERT INTO org_member_authority
                 (member_id,org_id,is_authorized_signatory,is_funder,approval_limit,signing_limit,release_limit,spend_limit)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (member_id) DO NOTHING""",
            (member_id, org, *authority),
        )
        changed |= result.rowcount > 0

    creator_id = sid("creator:cara")
    for role_name in ("Scheduler", "Negotiator"):
        role_id = sid(f"creator-role:cara:{role_name.lower()}")
        if conn.execute("SELECT NOT EXISTS (SELECT 1 FROM creator_roles WHERE id=%s)", (role_id,)).fetchone()[0]:
            create_creator_role(conn, creator_id, role_name, role_id=role_id)
            changed = True
        result = conn.execute(
            """INSERT INTO creator_managers
                 (id,creator_id,manager_user_id,invited_email,status,role_id,
                  invited_by_user_id,accepted_at,verified_at)
               VALUES (%s,%s,%s,%s,'active',%s,%s,%s,%s)
               ON CONFLICT (id) DO NOTHING""",
            (sid(f"manager:cara:{role_name.lower()}"), creator_id, sid(f"user:{role_name.lower()}"),
             f"{role_name.lower()}@talent.example", role_id, sid("user:cara"), now, now),
        )
        changed |= result.rowcount > 0

    if seed_talent_desk(conn, now):
        changed = True
    return changed


def seed_talent_desk(conn, now):
    """Talent Desk is an agency company. Its owner (Max) starts with zero roles."""
    from .seed_roles import assign, create_org_role

    org = sid("org:talent-desk")
    if conn.execute("SELECT EXISTS (SELECT 1 FROM organizations WHERE id=%s)", (org,)).fetchone()[0]:
        return False
    owner = sid("user:max")
    insert(conn, "organizations", id=org, name="Talent Desk", slug="talent-desk", kind="agency",
           base_currency="INR", verification_status="verified", hq_country="IN",
           created_by_user_id=owner, owner_user_id=owner)
    insert(conn, "org_settings", org_id=org, manager_contact_lock="strict")
    branch = conn.execute("INSERT INTO org_branches(org_id,name,city,country) VALUES (%s,'Main','Mumbai','IN') RETURNING id",
                           (org,)).fetchone()[0]
    insert(conn, "org_members", id=sid("member:talent:max"), org_id=org, user_id=owner, status="active",
           job_title="Agency owner", home_branch_id=branch, joined_at=now, last_active_at=now)
    roles = {name: create_org_role(conn, org, name, kind="agency",
                                   role_id=sid(f"role:talent:{name.lower().replace(' ', '-')}"))
             for name in ("Agency Administrator", "Talent Manager", "Coordinator")}
    for key, _name, role_name, title in (("scheduler", "Tanvi Rao", "Coordinator", "Coordinator"),
                                        ("negotiator", "Pranav Kulkarni", "Talent Manager", "Talent Manager")):
        insert(conn, "org_members", id=sid(f"member:talent:{key}"), org_id=org, user_id=sid(f"user:{key}"),
               status="active", job_title=title, home_branch_id=branch, joined_at=now, last_active_at=now)
        assign(conn, org, sid(f"member:talent:{key}"), roles[role_name], branch)  # branch-limited keys need a branch
    return True


def seed_deal(conn, now):
    org, cara, deal, ver = sid("org"), sid("creator:cara"), sid("deal:summer"), sid("contract:summer:v1")
    insert(conn, "deals", id=deal, org_id=org, branch_id=sid("branch:mum"), creator_id=cara,
           thread_id=sid("thread:cara"), title="Summer Cooler Reel deal", source="brief",
           source_brief_id=sid("brief:summer"), source_invitation_id=sid("invitation:cara"),
           owner_member_id=sid("member:riya"), currency="INR", created_by_user_id=sid("user:riya"))
    insert(conn, "contract_versions", id=ver, deal_id=deal, creator_id=cara, version_no=1,
           authored_by_user_id=sid("user:riya"), authored_by_party="brand", total_amount=10000, currency="INR",
           payee_payout_account_id=sid("payout:cara"), revision_rounds_included=1)
    insert(conn, "contract_milestones", id=sid("cms:1"), version_id=ver, position=1, title="Reel delivered", amount=6000,
           due_at=now + timedelta(days=14))
    insert(conn, "contract_milestones", id=sid("cms:2"), version_id=ver, position=2, title="Story set delivered", amount=4000,
           due_at=now + timedelta(days=21))
    insert(conn, "contract_deliverables", version_id=ver, position=1, title="Reel",
           acceptance_criteria="30s reel with product in the first 5s", milestone_id=sid("cms:1"),
           due_at=now + timedelta(days=14))
    insert(conn, "contract_deliverables", version_id=ver, position=2, title="Story set",
           acceptance_criteria="3 frames with link sticker", milestone_id=sid("cms:2"),
           due_at=now + timedelta(days=21))
    update(conn, "contract_versions", ver, status="sent")
    update(conn, "contract_versions", ver, status="accepted")
    update(conn, "deals", deal, status="pending_signature")

    # Signing needs a fresh, single-use step-up proof from each signer.
    insert(conn, "auth_factors", id=sid("factor:cara"), user_id=sid("user:cara"), factor_type="webauthn_biometric",
           credential_id="demo-credential-cara", public_key=b"\x01", label="Cara's phone")
    insert(conn, "step_up_events", id=sid("stepup:cara"), user_id=sid("user:cara"), factor_id=sid("factor:cara"),
           purpose="contract_signature", method="biometric", succeeded=True)
    insert(conn, "step_up_events", id=sid("stepup:bela"), user_id=sid("user:bela"),
           purpose="contract_signature", method="totp", succeeded=True)
    content_hash = hashlib.sha256(b"summer-cooler-contract-v1").digest()
    insert(conn, "contract_signatures", deal_id=deal, version_id=ver, signer_user_id=sid("user:cara"),
           party="creator", capacity="creator", creator_id=cara, authority_snapshot="{}",
           content_hash=content_hash, step_up_event_id=sid("stepup:cara"), auth_method="biometric")
    insert(conn, "contract_signatures", deal_id=deal, version_id=ver, signer_user_id=sid("user:bela"),
           party="brand", capacity="authorized_signatory", org_id=org, org_member_id=sid("member:bela"),
           authority_snapshot="{}", content_hash=content_hash, step_up_event_id=sid("stepup:bela"), auth_method="totp")
    update(conn, "contract_versions", ver, status="signed")
    update(conn, "deals", deal, signed_version_id=ver, current_version_id=ver, status="pending_funding")

    # Protected hold funded by Finance, then the deal goes live.
    insert(conn, "payment_holds", id=sid("hold:summer"), deal_id=deal, amount=10000, currency="INR", status="held",
           funder_member_id=sid("member:fiona"), authorized_at=now)
    insert(conn, "payment_ledger", deal_id=deal, hold_id=sid("hold:summer"), entry_type="hold_authorized",
           direction="in", amount=10000, currency="INR")
    update(conn, "deals", deal, funding_status="pending_authorization")
    update(conn, "deals", deal, funding_status="held")
    update(conn, "deals", deal, status="active")

    # First deliverable submitted by the manager, approved by Riya.
    d1 = lookup(conn, "SELECT id FROM deliverables WHERE deal_id = %s AND position = 1", deal)
    update(conn, "deliverables", d1, status="in_progress")
    insert(conn, "deliverable_submissions", id=sid("submission:1"), deliverable_id=d1, submission_no=1,
           submitted_by_user_id=sid("user:max"), submitted_via_manager_id=sid("manager:cara:max"),
           link_url="https://instagram.example/reel/demo-summer")
    update(conn, "deliverables", d1, status="submitted")
    update(conn, "deliverables", d1, status="under_review")
    update(conn, "deliverables", d1, status="approved", approved_by_member_id=sid("member:riya"))

    # 6000 is above Riya's 5000 release limit, so the database requires a second approver.
    milestone = lookup(conn, "SELECT milestone_id FROM deliverables WHERE id = %s", d1)
    insert(conn, "payment_releases", id=sid("release:1"), deal_id=deal, hold_id=sid("hold:summer"),
           milestone_id=milestone, deliverable_id=d1, amount=6000, currency="INR",
           requested_by_member_id=sid("member:riya"), approved_deliverable_by_member_id=sid("member:riya"),
           payee_payout_account_id=sid("payout:cara"))
    update(conn, "payment_releases", sid("release:1"), status="approved", second_approver_member_id=sid("member:fiona"))
    # The payout runs as soon as a release is approved (modules/workspace/payments.settle_release): the ledger,
    # milestone, hold and deal funding must agree with the paid release.
    update(conn, "payment_releases", sid("release:1"), status="paid")
    insert(conn, "payment_ledger", deal_id=deal, hold_id=sid("hold:summer"), release_id=sid("release:1"),
           entry_type="release", direction="out", amount=6000, currency="INR")
    update(conn, "milestones", milestone, status="released", released_at=now)
    update(conn, "payment_holds", sid("hold:summer"), status="partially_released")
    update(conn, "deals", deal, funding_status="partially_released")


def seed_audit(conn, now):
    conn.execute(
        "INSERT INTO audit_log(actor_user_id, actor_capacity, action, entity_type, entity_id) "
        "VALUES (%s, 'brand_member', 'deal.created', 'deal', %s)",
        (sid("user:riya"), sid("deal:summer")),
    )


DEMO_KEYS = ("olivia", "bela", "riya", "aman", "fiona", "cara", "dev", "esha", "farhan", "max", "staff",
             "maya", "arjun", "nisha", "nia", "kabir", "branch-manager", "viewer", "scheduler", "negotiator")


def extra_parts():
    """Demo sections kept in their own modules. Each has KEYS, seeded(conn) and seed(conn, now)."""
    from . import seed_agency, seed_agency_campaigns, seed_creator_admin, seed_creator_team, seed_disputes, seed_staff, seed_team

    return (seed_disputes, seed_team, seed_creator_admin, seed_creator_team, seed_staff, seed_agency,
            seed_agency_campaigns)


def ensure_demo_identities(conn) -> bool:
    """Give each seeded user a demo subject. Leaves any subject already set (for example by tests)."""
    changed = 0
    for key in DEMO_KEYS + tuple(key for part in extra_parts() for key in part.KEYS):
        changed += conn.execute(
            "UPDATE users SET neon_auth_subject=%s WHERE id=%s AND neon_auth_subject IS NULL",
            (f"demo:{key}", sid(f"user:{key}"))).rowcount
    return changed > 0


def extras_seeded(conn) -> bool:
    return conn.execute("SELECT EXISTS (SELECT 1 FROM briefs WHERE id = %s)", (sid("brief:winter"),)).fetchone()[0]


def claim_and_invite(conn, now, key, creator, member, branch, *, brief=None, event=None, message, sent_days_ago=1):
    org = sid("org")
    granted = conn.execute("SELECT granted FROM fn_claim_creator(%s,%s,%s,%s,%s,%s)",
                           (org, sid(f"creator:{creator}"), sid(f"member:{member}"), sid(f"branch:{branch}"),
                            sid(f"brief:{brief}") if brief else None,
                            sid(f"event:{event}") if event else None)).fetchone()[0]
    if not granted:
        raise RuntimeError(f"seed claim for {creator} was refused")
    claim = lookup(conn, "SELECT id FROM outreach_claims WHERE org_id=%s AND creator_id=%s AND released_at IS NULL",
                   org, sid(f"creator:{creator}"))
    insert(conn, "invitations", id=sid(f"invitation:{key}"), org_id=org, creator_id=sid(f"creator:{creator}"),
           target="brief" if brief else "event", brief_id=sid(f"brief:{brief}") if brief else None,
           event_id=sid(f"event:{event}") if event else None, claim_id=claim,
           sent_by_member_id=sid(f"member:{member}"), status="invited", message=message,
           sent_at=now - timedelta(days=sent_days_ago), expires_at=now + timedelta(days=7 - sent_days_ago))


def seed_demo_extras(conn, now):
    """More campaigns, requests and a deal in negotiation, so every demo page has live data."""
    org = sid("org")
    update(conn, "organizations", org, industry="Beverages", tagline="Sparkling water and citrus drinks, made in small batches.",
           description="We work with creators who keep full editorial control and say what they actually think. "
                       "Mumbai runs launches and food partnerships; Delhi runs street food series and community events.")
    briefs = [
        ("winter", "mum", "riya", "Winter Citrus Launch", "Introduce the new citrus line to a winter audience. "
         "Honest tasting, clear product shots and a link in the description.", 40000, 50000, 24, "open", ["food"],
         [("Long-form review", "youtube"), ("Three shorts", "instagram")]),
        ("street", "del", "aman", "Delhi Street Food Series", "A four-part street food series with Lumen sparkling "
         "water on the table. The creator keeps full editorial control.", 30000, 40000, 30, "open", ["food", "travel"],
         [("Episode reel", "instagram")]),
        ("diwali", "mum", "riya", "Diwali Gifting Series", "Gift box unboxings across three creators. Needs approval "
         "because the budget is above the drafter's cap.", 80000, 50000, 50, "draft", ["lifestyle"],
         [("Unboxing reel", "instagram")]),
    ]
    for key, branch, owner, title, description, budget, cap, days, status, genres, items in briefs:
        brief_id = sid(f"brief:{key}")
        insert(conn, "briefs", id=brief_id, org_id=org, branch_id=sid(f"branch:{branch}"),
               owner_member_id=sid(f"member:{owner}"), title=title, description=description,
               budget_amount=budget, budget_cap=cap, currency="INR", deadline=now + timedelta(days=days),
               required_creator_count=1, status=status,
               published_at=now - timedelta(days=3) if status == "open" else None)
        for position, (item, platform) in enumerate(items, 1):
            insert(conn, "brief_deliverables", brief_id=brief_id, position=position, title=item, platform=platform,
                   quantity=1, due_at=now + timedelta(days=days - 5), acceptance_criteria="Product clearly shown, link present")
        for platform in {platform for _item, platform in items}:
            insert(conn, "brief_platforms", brief_id=brief_id, platform=platform)
        for slug in genres:
            conn.execute("INSERT INTO brief_genres(brief_id, genre_id) SELECT %s, id FROM genres WHERE slug = %s",
                         (brief_id, slug))
    insert(conn, "approval_requests", id=sid("approval:diwali"), org_id=org, branch_id=sid("branch:mum"),
           approval_type="brief_publish", subject_type="brief", subject_id=sid("brief:diwali"),
           requested_by_member_id=sid("member:riya"), amount=80000, currency="INR",
           reason="Budget is above the drafter's cap",
           required_permission=k.ORG_APPROVALS_BRIEF_PUBLISH_DECIDE,
           created_at=now - timedelta(days=1))
    update(conn, "briefs", sid("brief:diwali"), approval_request_id=sid("approval:diwali"))

    start = now + timedelta(days=18)
    insert(conn, "events", id=sid("event:mixer"), org_id=org, branch_id=sid("branch:del"),
           owner_member_id=sid("member:aman"), mode="walk_in", title="Creator Mixer Delhi",
           description="Open evening for verified creators to meet the Delhi team.", venue_name="Hauz Khas Social",
           city="New Delhi", country="IN", starts_at=start, ends_at=start + timedelta(hours=3), capacity=30,
           requires_approval=True, status="published", published_at=now - timedelta(days=1))
    insert(conn, "event_platforms", event_id=sid("event:mixer"), platform="instagram")
    insert(conn, "event_registrations", id=sid("registration:nisha"), org_id=org, event_id=sid("event:mixer"),
           creator_id=sid("creator:nisha"), status="pending_approval", joined_by_user_id=sid("user:nisha"))

    insert(conn, "applications", id=sid("application:maya"), org_id=org, brief_id=sid("brief:winter"),
           creator_id=sid("creator:maya"), submitted_by_user_id=sid("user:maya"),
           pitch="Winter citrus fits my slow-living kitchen series. One long-form tasting and three shorts.",
           proposed_rate=38000, currency="INR")
    insert(conn, "applications", id=sid("application:nisha"), org_id=org, brief_id=sid("brief:street"),
           creator_id=sid("creator:nisha"), submitted_by_user_id=sid("user:nisha"),
           pitch="I can shoot two Old Delhi episodes on my January trip.", proposed_rate=24000, currency="INR")

    claim_and_invite(conn, now, "arjun", "arjun", "aman", "del", brief="street",
                     message="Your travel films are lovely. Would you shoot an episode of our street food series?")
    claim_and_invite(conn, now, "esha", "esha", "riya", "mum", event="dinner",
                     message="We would love to host you at our VIP tasting dinner.")
    claim_and_invite(conn, now, "dev", "dev", "aman", "del", brief="street", sent_days_ago=4,
                     message="Would you film our Delhi street food series?")
    update(conn, "invitations", sid("invitation:dev"), status="declined", responded_at=now - timedelta(days=3),
           responded_by_user_id=sid("user:dev"), decline_reason="Fully booked this month")

    # Farhan accepts Aman's invite, chat opens and a contract version is out for review.
    claim_and_invite(conn, now, "farhan", "farhan", "aman", "del", brief="street", sent_days_ago=3,
                     message="Fitness and street food is a fun mix. Want to join the series?")
    update(conn, "invitations", sid("invitation:farhan"), status="accepted", responded_at=now - timedelta(days=2),
           responded_by_user_id=sid("user:farhan"))
    thread = sid("thread:farhan")
    insert(conn, "chat_threads", id=thread, thread_type="brand_creator", org_id=org, creator_id=sid("creator:farhan"))
    insert(conn, "chat_thread_origins", thread_id=thread, origin_type="invitation", invitation_id=sid("invitation:farhan"))
    insert(conn, "chat_participants", id=sid("participant:farhan:aman"), thread_id=thread, user_id=sid("user:aman"),
           side="brand", label="Lumen Beverages, contact Aman", org_member_id=sid("member:aman"),
           branch_id=sid("branch:del"), is_primary_contact=True, role_label="Marketing, Delhi")
    insert(conn, "chat_participants", id=sid("participant:farhan:farhan"), thread_id=thread,
           user_id=sid("user:farhan"), side="creator", label="Creator")
    for index, (who, capacity, body, minutes) in enumerate((
            ("aman", "brand_member", "Thanks for joining! Sharing a first contract version shortly.", 240),
            ("farhan", "self", "Great, I will review it tonight.", 200))):
        insert(conn, "chat_messages", id=sid(f"message:farhan:{index}"), thread_id=thread,
               sender_participant_id=sid(f"participant:farhan:{who}"), sender_user_id=sid(f"user:{who}"),
               capacity=capacity, body=body, created_at=now - timedelta(minutes=minutes))
    created = now - timedelta(days=5)
    insert(conn, "creator_payout_accounts", id=sid("payout:farhan"), creator_id=sid("creator:farhan"),
           provider="demo_psp", provider_ref="acct_demo_farhan", holder_name="Farhan Ali", account_mask="****1881",
           country="IN", currency="INR", status="active", is_primary=True, created_by_user_id=sid("user:farhan"),
           created_at=created, usable_from=created + timedelta(hours=48))
    deal = sid("deal:street")
    insert(conn, "deals", id=deal, org_id=org, branch_id=sid("branch:del"), creator_id=sid("creator:farhan"),
           thread_id=thread, title="Delhi Street Food Series: Farhan", source="brief",
           source_brief_id=sid("brief:street"), source_invitation_id=sid("invitation:farhan"),
           owner_member_id=sid("member:aman"), currency="INR", created_by_user_id=sid("user:aman"))
    insert(conn, "deal_participants", deal_id=deal, user_id=sid("user:aman"), party="brand", participant_role="owner",
           org_member_id=sid("member:aman"), added_by_user_id=sid("user:aman"))
    insert(conn, "deal_participants", deal_id=deal, user_id=sid("user:farhan"), party="creator",
           participant_role="creator", added_by_user_id=sid("user:aman"))
    version = sid("contract:street:v1")
    insert(conn, "contract_versions", id=version, deal_id=deal, creator_id=sid("creator:farhan"), version_no=1,
           authored_by_user_id=sid("user:aman"), authored_by_party="brand", total_amount=30000, currency="INR",
           payee_payout_account_id=sid("payout:farhan"), revision_rounds_included=2)
    insert(conn, "contract_milestones", id=sid("cms:street:1"), version_id=version, position=1,
           title="Episode reel approved", amount=30000, due_at=now + timedelta(days=25))
    insert(conn, "contract_deliverables", version_id=version, position=1, title="Episode reel", platform="instagram",
           acceptance_criteria="60 second reel, Lumen on the table in the first 10 seconds",
           due_at=now + timedelta(days=25), milestone_id=sid("cms:street:1"))
    update(conn, "deals", deal, current_version_id=version, status="negotiating")
    update(conn, "contract_versions", version, status="sent")

    insert(conn, "calendar_entries", party="brand", org_id=org, branch_id=sid("branch:mum"), kind="manual",
           title="Shortlist winter creators", starts_at=now + timedelta(days=2), all_day=True,
           created_by_user_id=sid("user:riya"))
    insert(conn, "calendar_entries", party="creator", creator_id=sid("creator:cara"), kind="manual",
           title="Shoot story set", starts_at=now + timedelta(days=5), all_day=True, created_by_user_id=sid("user:cara"))
    for actor, capacity, action, entity, entity_id, deal_id in (
            ("aman", "brand_member", "invitation.sent", "invitation", sid("invitation:arjun"), None),
            ("aman", "brand_member", "contract.sent", "contract_version", version, deal),
            ("max", "manager_on_behalf", "deliverable.submitted", "deliverable", None, sid("deal:summer"))):
        conn.execute("""
            INSERT INTO audit_log(actor_user_id,actor_capacity,action,entity_type,entity_id,deal_id,
                creator_manager_id,on_behalf_of_party,on_behalf_of_creator_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (sid(f"user:{actor}"), capacity, action, entity, entity_id, deal_id,
                  sid("manager:cara:max") if capacity == "manager_on_behalf" else None,
                  "creator" if capacity == "manager_on_behalf" else None,
                  sid("creator:cara") if capacity == "manager_on_behalf" else None))


def run(url: str, allow_production: bool = False, extras: bool = False) -> str:
    """Load the demo data. Returns 'seeded' or 'skipped'.

    The baseline is what the rule tests assert against. `extras` adds the richer demo workspace
    (more briefs, events, requests and a second deal) that the CLI loads for manual testing.
    """
    if os.getenv("APP_ENV", "").lower() == "production" and not allow_production:
        raise SystemExit("APP_ENV=production: refusing to load demo data. Pass --production-ok to override.")
    now = datetime.now(timezone.utc).replace(microsecond=0)
    with psycopg.connect(url, connect_timeout=15) as conn:
        if not schema_ready(conn):
            raise SystemExit("Schema not installed. Run `python -m db.migrate up` first.")
        conn.execute("SELECT pg_advisory_xact_lock(7201842002)")
        seeded = False
        if not already_seeded(conn):
            for step in (seed_users, seed_brand, seed_creators, seed_engage, seed_chat, seed_deal, seed_audit):
                step(conn, now)
            seeded = True
        if ensure_demo_rbac(conn, now):
            seeded = True
        if not network_seeded(conn):
            seed_creator_network(conn, now)
            seeded = True
        if extras and not extras_seeded(conn):
            seed_demo_extras(conn, now)
            seeded = True
        if extras:
            for part in extra_parts():
                if not part.seeded(conn):
                    part.seed(conn, now)
                    seeded = True
        if ensure_demo_identities(conn):
            seeded = True
    return "seeded" if seeded else "skipped"


def main(argv: list[str]) -> int:
    flags = set(argv)
    if flags - {"--production-ok", "--test", "--baseline"}:
        print(__doc__)
        return 2
    url = test_database_url() if "--test" in flags else database_url()
    if url is None:
        raise SystemExit("--test needs TEST_DATABASE_URL (your Neon test branch) in .env or the environment.")
    print(f"database: {describe(url)}")
    print(run(url, allow_production="--production-ok" in flags, extras="--baseline" not in flags))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

