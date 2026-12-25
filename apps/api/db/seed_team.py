"""Demo brand team administration data, loaded with the extras by db.seed (python -m db.seed).

A custom "Social Lead" role, a pending invite, and a former Mumbai marketer (Neha Joshi) who was offboarded
while she owned an engaged relationship with Vikram Sen. Her claim waits in the reassignment queue, so the
Roster shows it as unassigned and an Owner or Brand Manager can reassign it.
"""
import hashlib
import secrets
from datetime import timedelta

from psycopg.types.json import Jsonb

from .seed import insert, lookup, sid

KEYS: tuple[str, ...] = ("vikram", "neha")  # demo sign-in keys of the users this module creates
SOCIAL_LEAD = ("brand.creators.discover", "brand.briefs.draft", "brand.events.draft", "brand.chat.participate",
               "brand.chat.view")
# Same rule as the custom role endpoint: copy the Brand Manager's condition, flag and limit (else the Owner's).
COPY_GRANTS = """
INSERT INTO org_role_permissions(role_id, permission_id, scope, condition_key, requires_flag, limit_kind)
SELECT %s, p.id, 'organization', src.condition_key, src.requires_flag, src.limit_kind FROM permissions p
LEFT JOIN LATERAL (
    SELECT rp.condition_key, rp.requires_flag, rp.limit_kind FROM org_role_permissions rp
    JOIN org_roles r ON r.id = rp.role_id AND r.is_system
    WHERE rp.permission_id = p.id
    ORDER BY (r.system_key = 'brand_manager') DESC, (r.system_key = 'owner') DESC, r.rank DESC LIMIT 1) src ON true
WHERE p.side = 'org' AND p.module IS NULL AND p.key = ANY(%s)"""


def seeded(conn) -> bool:
    return conn.execute("SELECT EXISTS (SELECT 1 FROM org_roles WHERE id = %s)", (sid("role:social-lead"),)).fetchone()[0]


def seed(conn, now) -> None:
    org = sid("org")
    seed_social_lead(conn, now, org)
    insert(conn, "org_member_invites", id=sid("invite:kiran"), org_id=org, email="kiran@lumen.example",
           role_id=lookup(conn, "SELECT id FROM org_roles WHERE system_key = 'marketing'"), branch_id=sid("branch:del"),
           invited_by_member_id=sid("member:bela"), token_hash=hashlib.sha256(secrets.token_bytes(32)).digest(),
           created_at=now - timedelta(days=1), expires_at=now + timedelta(days=6))
    seed_vikram(conn, now)
    seed_neha(conn, now, org)
    for actor, action, entity, entity_id, days_ago, metadata in (
            ("olivia", "role.created", "org_role", sid("role:social-lead"), 6,
             {"name": "Social Lead", "permissions": list(SOCIAL_LEAD)}),
            ("branch-manager", "member.suspended", "org_member", sid("member:neha"), 2, {"queued": 1}),
            ("bela", "member.invited", "org_member_invite", sid("invite:kiran"), 1,
             {"role_key": "marketing", "branch_id": str(sid("branch:del"))})):
        conn.execute(
            """INSERT INTO audit_log(occurred_at, actor_user_id, actor_capacity, on_behalf_of_party, on_behalf_of_org_id,
                                     action, entity_type, entity_id, metadata)
               VALUES (%s, %s, 'brand_member', 'brand', %s, %s, %s, %s, %s)""",
            (now - timedelta(days=days_ago), sid(f"user:{actor}"), org, action, entity, entity_id, Jsonb(metadata)))


def seed_social_lead(conn, now, org):
    role = sid("role:social-lead")
    insert(conn, "org_roles", id=role, org_id=org, name="Social Lead",
           description="Finds creators, drafts briefs and events, and chats with creators. Cannot publish, sign or pay.",
           scope_rule="either", rank=30, is_system=False, created_by_member_id=sid("member:olivia"),
           created_at=now - timedelta(days=6))
    conn.execute(COPY_GRANTS, (role, list(SOCIAL_LEAD)))


def seed_vikram(conn, now):
    creator = sid("creator:vikram")
    insert(conn, "users", id=sid("user:vikram"), email="vikram@creators.example", email_verified_at=now,
           full_name="Vikram Sen", timezone="Asia/Kolkata", locale="en", status="active", signup_persona="creator",
           onboarding_completed_at=now, mfa_required=False)
    insert(conn, "creators", id=creator, owner_user_id=sid("user:vikram"), display_name="Vikram Sen", handle="vikramsen",
           headline="Craft drinks and the food that goes with them",
           bio="Craft drinks and the food that goes with them, filmed around Bengaluru. Demo profile.",
           city="Bengaluru", country="IN", languages=["en", "kn"], verification_status="verified")
    insert(conn, "verification_records", subject_type="creator", subject_id=creator, kind="identity",
           status="verified", provider="demo", badge_label="Verified creator", verified_at=now)
    for slug in ("food", "lifestyle"):
        conn.execute("INSERT INTO creator_genres(creator_id, genre_id) SELECT %s, id FROM genres WHERE slug = %s",
                     (creator, slug))
    insert(conn, "creator_platforms", id=sid("platform:vikram:youtube"), creator_id=creator, platform="youtube",
           handle="vikramsen", profile_url="https://youtube.example/vikramsen", follower_count=86000, avg_views=21000,
           engagement_rate=5.3, is_verified=True, last_synced_at=now)
    insert(conn, "creator_rates", id=sid("rate:vikram:youtube:video"), creator_id=creator, platform="youtube",
           deliverable_type="video", amount=24000, currency="INR")
    insert(conn, "creator_private_settings", creator_id=creator, min_rate_floor=8000, min_rate_currency="INR")


def seed_neha(conn, now, org):
    """Neha claimed and engaged Vikram, then was offboarded. Her claim stays live and waits in the queue."""
    member, mumbai, creator = sid("member:neha"), sid("branch:mum"), sid("creator:vikram")
    insert(conn, "users", id=sid("user:neha"), email="neha@lumen.example", email_verified_at=now,
           full_name="Neha Joshi", timezone="Asia/Kolkata", locale="en", status="active", signup_persona="brand",
           onboarding_completed_at=now, mfa_required=False)
    insert(conn, "org_members", id=member, org_id=org, user_id=sid("user:neha"), status="active",
           job_title="Marketing Associate, Mumbai", home_branch_id=mumbai, invited_by_member_id=sid("member:olivia"),
           joined_at=now - timedelta(days=150), last_active_at=now - timedelta(days=3))
    conn.execute(
        "INSERT INTO org_member_roles(id, org_id, member_id, role_id, branch_id, valid_from) "
        "SELECT %s, %s, %s, id, %s, %s FROM org_roles WHERE system_key = 'marketing'",
        (sid("member-role:neha:marketing"), org, member, mumbai, now - timedelta(days=150)))
    insert(conn, "org_member_authority", member_id=member, org_id=org, is_authorized_signatory=False, is_funder=False,
           approval_limit=50000, signing_limit=0, release_limit=5000, spend_limit=0)

    granted = conn.execute("SELECT granted FROM fn_claim_creator(%s, %s, %s, %s)",
                           (org, creator, member, mumbai)).fetchone()[0]
    if not granted:
        raise RuntimeError("seed claim for vikram was refused")
    claim = lookup(conn, "SELECT id FROM outreach_claims WHERE org_id = %s AND creator_id = %s AND released_at IS NULL",
                   org, creator)
    claimed, engaged = now - timedelta(days=21), now - timedelta(days=20)
    conn.execute(
        "UPDATE outreach_claims SET state = 'engaged', engaged_at = %s, claimed_at = %s, claim_expires_at = %s, "
        "last_owner_activity_at = %s WHERE id = %s",
        (engaged, claimed, claimed + timedelta(minutes=30), now - timedelta(days=3), claim))
    insert(conn, "brand_creator_relationships", org_id=org, creator_id=creator, first_engaged_at=engaged,
           last_engaged_at=now - timedelta(days=3))

    offboarded = now - timedelta(days=2)
    conn.execute("UPDATE org_members SET status = 'suspended', suspended_at = %s WHERE id = %s", (offboarded, member))
    insert(conn, "reassignment_queue", id=sid("reassignment:neha:vikram"), org_id=org, branch_id=mumbai,
           subject_type="outreach_claim", subject_id=claim, from_member_id=member, reason="offboarding",
           created_at=offboarded)
