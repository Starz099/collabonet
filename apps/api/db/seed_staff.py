"""Demo staff account, budgets and expiring access, loaded with the extras by db.seed (python -m db.seed).

Kiran Rao is a company staff account of Lumen Beverages (username kiran.lumen, no email login). Her
Marketing Employee role in Delhi ends in a few days, and she holds a two-week override to see the Delhi
budget. Every branch of Lumen has a budget for this year, plus one company-wide budget.
"""
from datetime import timedelta

from psycopg.types.json import Jsonb

from .seed import insert, sid

USERNAME = "kiran.lumen"
KEYS: tuple[str, ...] = (USERNAME,)  # demo subject demo:kiran.lumen, user id sid("user:kiran.lumen")


def seeded(conn) -> bool:
    return conn.execute("SELECT EXISTS (SELECT 1 FROM users WHERE id = %s)", (sid(f"user:{USERNAME}"),)).fetchone()[0]


def seed(conn, now) -> None:
    org, delhi = sid("org"), sid("branch:del")
    user, member = sid(f"user:{USERNAME}"), sid(f"member:{USERNAME}")
    insert(conn, "users", id=user, account_kind="company_staff", username=USERNAME, email=None,
           contact_email="kiran.rao@example.com", full_name="Kiran Rao", timezone="Asia/Kolkata", locale="en",
           status="active", managed_by_org_id=org, onboarding_completed_at=now - timedelta(days=10),
           mfa_required=False)
    insert(conn, "org_members", id=member, org_id=org, user_id=user, status="active",
           job_title="Marketing Associate, Delhi", home_branch_id=delhi, invited_by_member_id=sid("member:bela"),
           joined_at=now - timedelta(days=10), last_active_at=now - timedelta(days=1))
    insert(conn, "org_member_authority", member_id=member, org_id=org, is_authorized_signatory=False,
           is_funder=False, approval_limit=20000, signing_limit=0, release_limit=0, spend_limit=0,
           updated_by_member_id=sid("member:bela"))
    # A time-boxed role: the expire-access job ends it once valid_until passes.
    insert(conn, "org_member_roles", id=sid(f"member-role:{USERNAME}:marketing"), org_id=org, member_id=member,
           role_id=sid("role:lumen:marketing-employee"), branch_id=delhi, granted_by_member_id=sid("member:bela"),
           valid_from=now - timedelta(days=10), valid_until=now + timedelta(days=5))
    conn.execute("""
        INSERT INTO org_member_permission_overrides(id,org_id,member_id,permission_id,effect,branch_id,scope,
                                                    granted_by_member_id,valid_until,reason)
        SELECT %s,%s,%s,id,'allow',%s,'branch',%s,%s,%s FROM permissions WHERE key='org.branches.budgets.view'
        """, (sid(f"override:{USERNAME}:budgets"), org, member, delhi, sid("member:bela"), now + timedelta(days=14),
              "Planning the Delhi street food launch"))

    year_start, year_end = now.date().replace(month=1, day=1), now.date().replace(month=12, day=31)
    for key, branch, amount, currency in (("ny", sid("branch:ny"), 25000, "USD"),
                                          ("africa", sid("branch:africa"), 1500000, "KES"),
                                          ("company", None, 2000000, "INR")):
        insert(conn, "branch_budgets", id=sid(f"budget:{key}"), org_id=org, branch_id=branch,
               period_start=year_start, period_end=year_end, amount=amount, currency=currency,
               assigned_by_member_id=sid("member:olivia"))

    conn.execute(
        """INSERT INTO audit_log(occurred_at, actor_user_id, actor_capacity, on_behalf_of_party, on_behalf_of_org_id,
                                 action, entity_type, entity_id, metadata)
           VALUES (%s, %s, 'brand_member', 'brand', %s, 'member.staff_created', 'org_member', %s, %s)""",
        (now - timedelta(days=10), sid("user:bela"), org, member,
         Jsonb({"username": USERNAME, "home_branch_id": str(delhi)})))
