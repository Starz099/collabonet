"""Branches and budgets (flow v3, section 7): create, edit, archive with a move target, and branch budgets."""
from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BeforeValidator, Field, StringConstraints

from modules.rbac import keys as k
from modules.rbac.engine import org_member

from .access import Context, conflict, missing, org_grant, require_org
from .common import audit, consume_step_up, membership
from .dates import day_not_past
from .schemas import Currency, Input, Name, Patch
from .team_admin import lock_team, require_proof

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["branches and budgets"])
Country = Annotated[str, BeforeValidator(lambda v: v.strip().upper() if isinstance(v, str) else v),
                    StringConstraints(pattern=r"^[A-Z]{2}$")]
TimeZone = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Amount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
BRANCH = """
SELECT b.id,b.name,b.city,b.country,b.timezone,b.status::text AS status,b.created_at,b.updated_at,b.archived_at,
    (SELECT count(*) FROM org_members m WHERE m.home_branch_id=b.id AND m.status='active') AS member_count,
    (SELECT count(DISTINCT mr.member_id) FROM org_member_roles mr JOIN org_members m ON m.id=mr.member_id
     WHERE mr.branch_id=b.id AND m.status='active' AND mr.revoked_at IS NULL AND mr.valid_from<=now()
       AND (mr.valid_until IS NULL OR mr.valid_until>now())) AS assigned_member_count
FROM org_branches b"""
BUDGET = """
SELECT g.id,g.branch_id,b.name AS branch,g.period_start,g.period_end,g.amount,g.currency,
    g.assigned_by_member_id,u.full_name AS assigned_by_name,g.created_at,g.updated_at,g.archived_at
FROM branch_budgets g LEFT JOIN org_branches b ON b.id=g.branch_id
LEFT JOIN org_members m ON m.id=g.assigned_by_member_id LEFT JOIN users u ON u.id=m.user_id"""


class BranchInput(Input):
    name: Name
    city: Name | None = None
    country: Country
    timezone: TimeZone


class BranchPatch(Patch):
    name: Name = None
    city: Name | None = None
    country: Country = None
    timezone: TimeZone = None


class BranchArchive(Input):
    move_to_branch_id: UUID
    step_up_event_id: UUID | None = None


class BudgetInput(Input):
    branch_id: UUID | None = None
    period_start: date
    period_end: date
    amount: Amount
    currency: Currency | None = None
    step_up_event_id: UUID | None = None


class BudgetPatch(Input):
    period_start: date | None = None
    period_end: date | None = None
    amount: Amount | None = None
    currency: Currency | None = None
    step_up_event_id: UUID | None = None


class BudgetArchive(Input):
    step_up_event_id: UUID | None = None


# ------------------------------------------------------------------------------------------- branches
def read_branch(conn, org_id, branch_id):
    row = conn.execute(BRANCH + " WHERE b.org_id=%s AND b.id=%s", (org_id, branch_id)).fetchone()
    if row is None:
        raise missing()
    return row


def check_timezone(conn, tz):
    if tz is not None and not conn.execute("SELECT 1 FROM pg_timezone_names WHERE name=%s", (tz,)).fetchone():
        raise HTTPException(422, "Use an IANA time zone, for example Asia/Kolkata.")


def check_name_free(conn, org_id, name, branch_id=None):
    if conn.execute("""
        SELECT 1 FROM org_branches WHERE org_id=%s AND lower(name)=lower(%s) AND id IS DISTINCT FROM %s
        """, (org_id, name, branch_id)).fetchone():
        raise conflict("A branch with this name already exists.")


def list_branches(conn, uid, org_id, include_archived):
    """Branches the caller can see: all with a company-wide assignment, otherwise their own branches."""
    member = membership(conn, uid, org_id)
    me = org_member(conn, uid, org_id)
    everywhere = me["is_owner"] or conn.execute("""
        SELECT 1 FROM org_member_roles mr WHERE mr.member_id=%s AND mr.branch_id IS NULL AND mr.revoked_at IS NULL
          AND mr.valid_from<=now() AND (mr.valid_until IS NULL OR mr.valid_until>now())
        """, (member["id"],)).fetchone() is not None
    everywhere = everywhere or org_grant(conn, uid, org_id, k.ORG_BRANCHES_LIST_VIEW) is not None
    return conn.execute(BRANCH + """
        WHERE b.org_id=%s AND (%s OR b.status='active')
          AND (%s OR b.id=%s OR b.id IN (SELECT mr.branch_id FROM org_member_roles mr WHERE mr.member_id=%s
               AND mr.revoked_at IS NULL AND mr.valid_from<=now() AND (mr.valid_until IS NULL OR mr.valid_until>now())))
        ORDER BY b.status, b.name, b.id
        """, (org_id, include_archived, everywhere, member["home_branch_id"], member["id"])).fetchall()


@router.post("/branches", status_code=201)
def create_branch(org_id: UUID, data: BranchInput, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_BRANCHES_BRANCH_CREATE)
    check_timezone(conn, data.timezone)
    check_name_free(conn, org_id, data.name)
    branch_id = conn.execute("""
        INSERT INTO org_branches(org_id,name,city,country,timezone) VALUES (%s,%s,%s,%s,%s) RETURNING id
        """, (org_id, data.name, data.city, data.country, data.timezone)).fetchone()["id"]
    audit(conn, uid, "branch.created", "org_branch", branch_id, org_id=org_id, metadata=data.model_dump())
    return read_branch(conn, org_id, branch_id)


@router.patch("/branches/{branch_id}")
def edit_branch(org_id: UUID, branch_id: UUID, data: BranchPatch, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_BRANCHES_BRANCH_EDIT, branch=branch_id)
    branch = read_branch(conn, org_id, branch_id)
    if branch["status"] != "active":
        raise conflict("This branch is archived.")
    changes = data.changes()
    if "name" in changes:
        check_name_free(conn, org_id, changes["name"], branch_id)
    check_timezone(conn, changes.get("timezone"))
    if changes:
        from psycopg import sql
        conn.execute(sql.SQL("UPDATE org_branches SET {}, updated_at=now() WHERE id=%s").format(
            sql.SQL(", ").join(sql.SQL("{}=%s").format(sql.Identifier(key)) for key in changes)),
            (*changes.values(), branch_id))
        audit(conn, uid, "branch.updated", "org_branch", branch_id, org_id=org_id,
              metadata={key: [branch[key], value] for key, value in changes.items()})
    return read_branch(conn, org_id, branch_id)


@router.post("/branches/{branch_id}/archive")
def archive_branch(org_id: UUID, branch_id: UUID, data: BranchArchive, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_BRANCHES_BRANCH_ARCHIVE, step_up=True)
    require_proof(data)
    lock_team(conn, org_id)
    branch = conn.execute("SELECT id,name,status::text AS status FROM org_branches WHERE org_id=%s AND id=%s FOR UPDATE",
                          (org_id, branch_id)).fetchone()
    if branch is None:
        raise missing()
    if branch["status"] != "active":
        raise conflict("This branch is already archived.")
    others = conn.execute("SELECT count(*) AS n FROM org_branches WHERE org_id=%s AND status='active' AND id<>%s",
                          (org_id, branch_id)).fetchone()["n"]
    if others == 0:
        raise conflict("The last active branch cannot be archived.")
    if data.move_to_branch_id == branch_id:
        raise HTTPException(422, "Move the branch's people and work to a different branch.")
    target = conn.execute("SELECT id,name FROM org_branches WHERE org_id=%s AND id=%s AND status='active'",
                          (org_id, data.move_to_branch_id)).fetchone()
    if target is None:
        raise missing()
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    moved = {
        "members": conn.execute("UPDATE org_members SET home_branch_id=%s WHERE org_id=%s AND home_branch_id=%s",
                                (target["id"], org_id, branch_id)).rowcount,
        "briefs": conn.execute("""
            UPDATE briefs SET branch_id=%s WHERE org_id=%s AND branch_id=%s AND status IN ('draft','open','filled')
            """, (target["id"], org_id, branch_id)).rowcount,
        "events": conn.execute("""
            UPDATE events SET branch_id=%s WHERE org_id=%s AND branch_id=%s
              AND status IN ('draft','published','full','live')
            """, (target["id"], org_id, branch_id)).rowcount,
        "budgets_archived": conn.execute("""
            UPDATE branch_budgets SET archived_at=now(),updated_at=now()
            WHERE org_id=%s AND branch_id=%s AND archived_at IS NULL
            """, (org_id, branch_id)).rowcount,
    }
    # Live deals keep their branch and stay readable. Role assignments at this branch stop counting: they end
    # here, and the people who lose access are returned so an admin can give them a role at another branch.
    ended_roles = conn.execute("""
        UPDATE org_member_roles mr SET revoked_at=now() FROM org_members m, users u, org_roles r
        WHERE mr.org_id=%s AND mr.branch_id=%s AND mr.revoked_at IS NULL
          AND m.id=mr.member_id AND u.id=m.user_id AND r.id=mr.role_id
        RETURNING m.id AS member_id, u.full_name AS name, r.name AS role
        """, (org_id, branch_id)).fetchall()
    moved["role_assignments_ended"] = len(ended_roles)
    conn.execute("UPDATE org_branches SET status='archived',archived_at=now(),updated_at=now() WHERE id=%s",
                 (branch_id,))
    audit(conn, uid, "branch.archived", "org_branch", branch_id, org_id=org_id,
          metadata={"name": branch["name"], "moved_to": str(target["id"]), **moved})
    return {"branch": read_branch(conn, org_id, branch_id), "moved_to": read_branch(conn, org_id, target["id"]),
            "moved": moved, "needs_new_role": ended_roles}


# -------------------------------------------------------------------------------------------- budgets
def read_budget(conn, org_id, budget_id):
    row = conn.execute(BUDGET + " WHERE g.org_id=%s AND g.id=%s", (org_id, budget_id)).fetchone()
    if row is None:
        raise missing()
    return row


def budget_grant(conn, uid, org_id, branch_id):
    """org.branches.budgets.set at the budget's branch (None: company-wide), counting budget-limited grants."""
    grant = org_grant(conn, uid, org_id, k.ORG_BRANCHES_BUDGETS_SET, branch=branch_id, step_up=True, limit="budget")
    if grant is None:
        raise missing()
    return grant


def check_spend_limit(grant, amount):
    """Nobody sets a budget above their own spend limit. NULL is unlimited; the owner is unlimited."""
    if grant["owner"] or grant["spend_limit"] is None:
        return
    if amount > grant["spend_limit"]:
        raise conflict(f"This budget is above your spend limit of {grant['spend_limit']}.")


def check_period(start, end, *, old_start=None, old_end=None):
    if end < start:
        raise HTTPException(422, "The period must end on or after its start.")
    # Only a date the caller is setting is checked, so a running budget keeps its start when its amount changes.
    if start != old_start:
        day_not_past(start, "The period cannot start in the past.")
    if end != old_end:
        day_not_past(end, "The period cannot end in the past.")


@router.get("/budgets")
def budgets(org_id: UUID, ctx: Context, branch_id: UUID | None = None, include_archived: bool = False):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_BRANCHES_BUDGETS_VIEW, collection=True)
    rows = conn.execute(BUDGET + """
        WHERE g.org_id=%s AND (%s OR g.archived_at IS NULL) AND (%s::uuid IS NULL OR g.branch_id=%s)
        ORDER BY g.period_start DESC, b.name NULLS FIRST, g.id
        """, (org_id, include_archived, branch_id, branch_id)).fetchall()
    visible = [r for r in rows if org_grant(conn, uid, org_id, k.ORG_BRANCHES_BUDGETS_VIEW, branch=r["branch_id"])]
    base = conn.execute("SELECT base_currency FROM organizations WHERE id=%s", (org_id,)).fetchone()["base_currency"]
    me = org_member(conn, uid, org_id)
    return {"budgets": visible, "base_currency": base,
            "my_spend_limit": None if me["is_owner"] else me["spend_limit"]}


@router.post("/budgets", status_code=201)
def create_budget(org_id: UUID, data: BudgetInput, ctx: Context):
    conn, uid = ctx
    caller = membership(conn, uid, org_id)
    grant = budget_grant(conn, uid, org_id, data.branch_id)
    require_proof(data)
    if data.branch_id is not None and not conn.execute(
            "SELECT 1 FROM org_branches WHERE id=%s AND org_id=%s AND status='active'", (data.branch_id, org_id)).fetchone():
        raise missing()
    check_period(data.period_start, data.period_end)
    check_spend_limit(grant, data.amount)
    currency = data.currency or conn.execute("SELECT base_currency FROM organizations WHERE id=%s",
                                             (org_id,)).fetchone()["base_currency"]
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    budget_id = conn.execute("""
        INSERT INTO branch_budgets(org_id,branch_id,period_start,period_end,amount,currency,assigned_by_member_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (org_id, data.branch_id, data.period_start, data.period_end, data.amount, currency,
              caller["id"])).fetchone()["id"]
    audit(conn, uid, "budget.set", "branch_budget", budget_id, org_id=org_id,
          metadata={"branch_id": str(data.branch_id) if data.branch_id else None, "amount": str(data.amount),
                    "currency": currency, "period": [str(data.period_start), str(data.period_end)]})
    return read_budget(conn, org_id, budget_id)


@router.patch("/budgets/{budget_id}")
def edit_budget(org_id: UUID, budget_id: UUID, data: BudgetPatch, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    budget = read_budget(conn, org_id, budget_id)
    grant = budget_grant(conn, uid, org_id, budget["branch_id"])
    require_proof(data)
    if budget["archived_at"] is not None:
        raise conflict("This budget is archived.")
    changes = data.model_dump(exclude_unset=True, exclude={"step_up_event_id"})
    if any(value is None for value in changes.values()):
        raise HTTPException(422, "Leave out a field to keep it; it cannot be cleared.")
    check_period(changes.get("period_start", budget["period_start"]), changes.get("period_end", budget["period_end"]),
                 old_start=budget["period_start"], old_end=budget["period_end"])
    check_spend_limit(grant, changes.get("amount", budget["amount"]))
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    if changes:
        from psycopg import sql
        conn.execute(sql.SQL("UPDATE branch_budgets SET {}, updated_at=now() WHERE id=%s").format(
            sql.SQL(", ").join(sql.SQL("{}=%s").format(sql.Identifier(key)) for key in changes)),
            (*changes.values(), budget_id))
    audit(conn, uid, "budget.updated", "branch_budget", budget_id, org_id=org_id,
          metadata={key: [str(budget[key]), str(value)] for key, value in changes.items()})
    return read_budget(conn, org_id, budget_id)


@router.post("/budgets/{budget_id}/archive")
def archive_budget(org_id: UUID, budget_id: UUID, data: BudgetArchive, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    budget = read_budget(conn, org_id, budget_id)
    budget_grant(conn, uid, org_id, budget["branch_id"])
    require_proof(data)
    if budget["archived_at"] is not None:
        raise conflict("This budget is already archived.")
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    conn.execute("UPDATE branch_budgets SET archived_at=now(),updated_at=now() WHERE id=%s", (budget_id,))
    audit(conn, uid, "budget.archived", "branch_budget", budget_id, org_id=org_id,
          metadata={"amount": str(budget["amount"]), "currency": budget["currency"]})
    return read_budget(conn, org_id, budget_id)
