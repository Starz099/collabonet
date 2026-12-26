"""Approval policy: which requests need approval, above what amount, and who may decide them.

The types, their deciding permission and the defaults are rows in approval_policy_types. A company overrides them in
org_approval_policies. org_settings.approvals_enabled stays the master switch (a solo company is not forced through
approvals). Routing by permission and amount:
  * a request needs approval only above the type's threshold amount;
  * the deciders are the members holding the type's permission in the request's branch;
  * above the escalation amount only a company-wide grant (or the owner) may decide.
Other routers call needs_approval() and approvers() when they open a request.
"""
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field, model_validator

from modules.notify import holders, notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_org
from .common import audit, consume_step_up, membership
from .schemas import Input

router = APIRouter(prefix="/api/v1/organizations/{org_id}/approval-policy", tags=["approval policy"])
STEP_UP = "A fresh verification for this action is required"
Amount = Field(default=None, ge=0, max_digits=14, decimal_places=2)

POLICY = """
SELECT t.approval_type::text AS approval_type,t.label,t.decide_permission,t.amount_based,t.configurable,
    COALESCE(p.enabled,t.default_enabled) AS enabled,
    CASE WHEN t.amount_based THEN CASE WHEN p.org_id IS NULL THEN t.default_threshold ELSE p.threshold_amount END END AS threshold_amount,
    CASE WHEN t.amount_based THEN CASE WHEN p.org_id IS NULL THEN t.default_escalation ELSE p.escalation_amount END END AS escalation_amount,
    t.default_enabled,t.default_threshold,t.default_escalation,(p.org_id IS NOT NULL) AS customized,p.updated_at
FROM approval_policy_types t LEFT JOIN org_approval_policies p ON p.approval_type=t.approval_type AND p.org_id=%s"""


class TypePolicy(Input):
    approval_type: str
    enabled: bool
    threshold_amount: Decimal | None = Amount
    escalation_amount: Decimal | None = Amount

    @model_validator(mode="after")
    def ordered(self):
        if None not in (self.threshold_amount, self.escalation_amount) and self.escalation_amount < self.threshold_amount:
            raise ValueError("The escalation amount cannot be below the approval threshold")
        return self


class PolicyUpdate(Input):
    approvals_enabled: bool | None = None
    types: list[TypePolicy] = Field(default_factory=list, max_length=20)
    step_up_event_id: UUID | None = None


# ---------------------------------------------------------------- helpers for other routers
def master_switch(conn, org_id):
    conn.execute("INSERT INTO org_settings(org_id) VALUES (%s) ON CONFLICT DO NOTHING", (org_id,))
    return conn.execute("SELECT approvals_enabled FROM org_settings WHERE org_id=%s", (org_id,)).fetchone()[
        "approvals_enabled"]


def effective_policy(conn, org_id, approval_type):
    """The policy that applies to one request type, or None for a type without a policy (decided by its own screen)."""
    return conn.execute(POLICY + " WHERE t.approval_type=%s", (org_id, approval_type)).fetchone()


def needs_approval(conn, org_id, approval_type, amount=None):
    """True when the master switch, the type and the amount all call for an approval."""
    policy = effective_policy(conn, org_id, approval_type)
    if policy is None or not policy["enabled"] or not master_switch(conn, org_id):
        return False
    if not policy["amount_based"] or amount is None or policy["threshold_amount"] is None:
        return True
    return Decimal(amount) > policy["threshold_amount"]


def waived(conn, org_id, approval_type, amount=None):
    """True when the company's policy says this request needs nobody's approval: the type is off, or the amount
    is within the threshold. The defaults (on, threshold 0) waive nothing."""
    policy = effective_policy(conn, org_id, approval_type)
    if policy is None or not policy["configurable"]:
        return False
    if not policy["enabled"]:
        return True
    threshold = policy["threshold_amount"]
    return bool(policy["amount_based"] and amount is not None and threshold and Decimal(amount) <= threshold)


def escalated(policy, amount):
    return bool(policy and policy["escalation_amount"] is not None and amount is not None
                and Decimal(amount) > policy["escalation_amount"])


def may_decide(policy, grant, amount):
    """Above the escalation amount the grant must reach the whole company (or be the owner's)."""
    return grant is not None and (not escalated(policy, amount) or grant.get("owner") or grant["scope"] == "organization")


def approvers(conn, org_id, approval_type, amount=None, *, branch=None, exclude=()):
    """User ids who may decide a request of this type and amount, for notifications."""
    policy = effective_policy(conn, org_id, approval_type)
    if policy is None:
        return []
    out = []
    for user_id in holders(conn, org_id, policy["decide_permission"], branch=branch):
        if user_id in exclude:
            continue
        if may_decide(policy, org_grant(conn, user_id, org_id, policy["decide_permission"], branch=branch,
                                        step_up_gap=True), amount):
            out.append(user_id)
    return out


# ---------------------------------------------------------------- endpoints
def read(conn, org_id):
    return {"approvals_enabled": master_switch(conn, org_id),
            "types": conn.execute(POLICY + " ORDER BY t.sort_order,t.approval_type", (org_id,)).fetchall()}


@router.get("")
def get_policy(org_id: UUID, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    editor = org_grant(conn, uid, org_id, k.ORG_APPROVALS_POLICY_EDIT, step_up_gap=True)
    if editor is None:
        require_org(conn, uid, org_id, k.ORG_APPROVALS_QUEUE_VIEW, collection=True)
    return {**read(conn, org_id), "can_edit": editor is not None}


@router.put("")
def update_policy(org_id: UUID, data: PolicyUpdate, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_APPROVALS_POLICY_EDIT, step_up=True)
    if data.step_up_event_id is None:
        raise HTTPException(403, STEP_UP)
    known = {t["approval_type"]: t for t in conn.execute(
        "SELECT approval_type::text AS approval_type,amount_based,configurable,default_threshold FROM approval_policy_types").fetchall()}
    if len({t.approval_type for t in data.types}) != len(data.types):
        raise conflict("Each request type can appear once")
    for item in data.types:
        kind = known.get(item.approval_type)
        if kind is None:
            raise missing()
        if not kind["amount_based"] and (item.threshold_amount is not None or item.escalation_amount is not None):
            raise conflict("This request type has no amounts")
        if not kind["configurable"]:
            if not item.enabled:
                raise conflict("This approval is a safeguard and cannot be switched off")
            item.threshold_amount = kind["default_threshold"]
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    if data.approvals_enabled is not None:
        master_switch(conn, org_id)
        conn.execute("UPDATE org_settings SET approvals_enabled=%s,updated_at=now() WHERE org_id=%s",
                     (data.approvals_enabled, org_id))
    for item in data.types:
        conn.execute("""
            INSERT INTO org_approval_policies(org_id,approval_type,enabled,threshold_amount,escalation_amount,updated_by_member_id)
            VALUES (%s,%s,%s,%s,%s,%s)
            ON CONFLICT (org_id,approval_type) DO UPDATE SET enabled=excluded.enabled,
                threshold_amount=excluded.threshold_amount,escalation_amount=excluded.escalation_amount,
                updated_by_member_id=excluded.updated_by_member_id,updated_at=now()
            """, (org_id, item.approval_type, item.enabled, item.threshold_amount, item.escalation_amount, member["id"]))
    audit(conn, uid, "approvals.policy_changed", "organization", org_id, org_id=org_id,
          metadata={"types": [t.approval_type for t in data.types], "approvals_enabled": data.approvals_enabled})
    others = [u for u in holders(conn, org_id, k.ORG_APPROVALS_POLICY_EDIT) if u != uid]
    notify(conn, others, "approvals.policy_changed", "The approval policy was changed", org_id=org_id,
           entity_type="organization", entity_id=org_id, deep_link="/brand/approvals", reason="policy_editor")
    return {**read(conn, org_id), "can_edit": True}
