"""Custom role fixtures for the demo seed.

The old system-role matrix is kept as data here so the seeded demo behaves the same after 0006.
Grants are written as new catalog keys: the role builder and the permission engine see exactly the
same roles the UI edits.
"""
from modules.rbac.legacy import LEGACY

SCOPE_ORDER = ("own", "branch", "organization")


def _grant(key, scope="organization", condition=None, flag=None, limit=None):
    return (key, scope, condition, flag, limit)


# The old brand role definitions (docs/design/sql/16_seed_roles_permissions.sql), expressed as
# (old key, scope, condition, flag, limit). The owner is no longer a role.
OLD_ROLE_GRANTS = {
    "Brand Manager": [
        _grant("brand.members.manage", condition="cannot_touch_owners_or_grant_above_own_role"),
        *(_grant(k) for k in (
            "brand.team.view", "brand.budgets.set", "brand.portfolio.edit", "brand.creators.discover",
            "brand.outreach.claim_invite", "brand.outreach.reassign", "brand.briefs.draft", "brand.events.draft",
            "brand.briefs.publish", "brand.events.publish", "brand.applications.decide", "brand.chat.participate",
            "brand.chat.view", "brand.deals.view", "brand.contracts.draft_send", "brand.payments.refund",
            "brand.payments.view_amounts", "brand.payments.view_summary", "brand.deliverables.approve",
            "brand.disputes.raise", "brand.disputes.decide_outcome", "brand.reviews.write", "brand.audit.view",
            "brand.approvals.view_queue", "brand.approvals.decide", "brand.access_requests.decide")),
        _grant("brand.contracts.sign", condition="within_signing_limit", flag="authorized_signatory", limit="signing"),
        _grant("brand.payments.hold", flag="funder"),
        _grant("brand.payments.release", condition="above_limit_needs_second_approver", limit="release"),
        _grant("brand.data.export_roster", condition="logged_and_rate_limited"),
    ],
    "Branch Manager": [
        _grant("brand.members.manage", "branch", "marketing_and_viewer_members_of_own_branch_only"),
        _grant("brand.budgets.set", "branch", "inside_assigned_branch_budget", None, "budget"),
        _grant("brand.portfolio.edit", "branch", "own_branch_section"),
        *(_grant(k, "branch") for k in (
            "brand.team.view", "brand.creators.discover", "brand.outreach.claim_invite", "brand.briefs.draft",
            "brand.events.draft", "brand.briefs.publish", "brand.events.publish", "brand.applications.decide",
            "brand.chat.participate", "brand.chat.view", "brand.deals.view", "brand.contracts.draft_send",
            "brand.payments.view_summary", "brand.deliverables.approve", "brand.reviews.write",
            "brand.approvals.view_queue", "brand.approvals.decide", "brand.access_requests.decide")),
        _grant("brand.contracts.sign", "branch", "within_signing_limit", "authorized_signatory", "signing"),
        _grant("brand.payments.release", "branch", "above_limit_needs_second_approver", None, "release"),
        _grant("brand.payments.view_amounts", "branch", "own_branch"),
        _grant("brand.disputes.raise", "branch", "request_then_confirm"),
        _grant("brand.disputes.decide_outcome", "branch", "within_branch_limit", None, "budget"),
        _grant("brand.audit.view", "branch", "own_branch"),
    ],
    "Marketing Employee": [
        _grant("brand.creators.discover", "branch"),
        _grant("brand.outreach.claim_invite", "own"),
        _grant("brand.briefs.draft", "branch"),
        _grant("brand.events.draft", "branch"),
        _grant("brand.briefs.publish", "own", "within_brief_budget_cap"),
        _grant("brand.applications.decide", "own", "own_briefs"),
        _grant("brand.chat.participate", "own", "own_engagements"),
        _grant("brand.chat.view", "own", "own_engagements"),
        _grant("brand.deals.view", "own", "own_deals"),
        _grant("brand.contracts.draft_send", "own", "up_to_approval_limit_else_internal_approval", None, "approval"),
        _grant("brand.deliverables.approve", "own", "own_deals"),
        _grant("brand.payments.release", "own", "above_limit_needs_second_approver", None, "release"),
        _grant("brand.disputes.request", "own", "request_only"),
        _grant("brand.reviews.write", "own", "only_if_deal_owner"),
        _grant("brand.payments.view_amounts", "own", "own_deals"),
        _grant("brand.payments.view_summary", "own", "own_deals"),
    ],
    "Finance": [
        *(_grant(k) for k in (
            "brand.deals.view", "brand.payments.hold", "brand.payments.refund", "brand.payments.view_amounts",
            "brand.payments.view_summary", "brand.approvals.view_queue")),
        _grant("brand.payments.release", "organization", "second_approver", None, "release"),
        _grant("brand.audit.view", "organization", "payments_only"),
        _grant("brand.approvals.decide", "organization", "payment_related_only"),
    ],
    "Viewer": [
        _grant("brand.creators.discover", "organization", "view_only"),
        _grant("brand.chat.view", "organization", "view_only"),
        _grant("brand.deals.view", "organization", "view_only"),
        _grant("brand.payments.view_summary", "organization", "summary_only"),
        _grant("brand.audit.view", "organization", "view_only"),
    ],
}

# Additional catalog modules per role, added only where the old matrix has no equivalent.
ROLE_MODULES = {
    "Brand Manager": ("organization", ("dashboard", "team", "branches", "settings", "audit", "calendar",
                                       "portfolio", "roster", "discover", "outreach", "briefs", "events",
                                       "inbox", "deals", "contracts", "deliverables", "payments", "approvals",
                                       "disputes", "reviews", "talent"), False),
    "Branch Manager": ("branch", ("dashboard", "team", "branches", "settings", "audit", "calendar", "portfolio",
                                  "roster", "discover", "briefs", "events", "inbox", "deals",
                                  "contracts", "deliverables", "payments", "approvals", "disputes", "reviews",
                                  "talent"), False),
    "Marketing Employee": ("branch", ("dashboard", "calendar", "roster", "portfolio", "discover"), False),
    "Finance": ("organization", ("dashboard", "calendar", "branches", "audit", "payments", "approvals"), False),
    "Viewer": ("organization", ("dashboard", "calendar", "roster", "portfolio", "team", "branches", "audit"), True),
    "Social Lead": ("branch", ("dashboard", "calendar", "roster"), False),
    "Agency Administrator": ("organization", ("dashboard", "team", "branches", "settings", "audit", "talent",
                                             "opportunities", "brands", "pitches", "campaigns", "inbox"), False),
    "Talent Manager": ("organization", ("dashboard", "talent", "campaigns", "inbox", "opportunities", "brands",
                                        "pitches"), False),
    "Coordinator": ("organization", ("dashboard", "talent", "opportunities", "pitches", "campaigns"), True),
}

# Old creator manager presets, also converted to new keys.
CREATOR_ROLE_GRANTS = {
    "Scheduler": [
        "creator.calendar.view", "creator.invites.view", "creator.calendar.add_manual",
        "creator.replies.suggest", "creator.activity.view_own",
    ],
    "Negotiator": [
        "creator.calendar.view", "creator.invites.view", "creator.calendar.add_manual",
        "creator.replies.suggest", "creator.activity.view_own", "creator.chat.read", "creator.chat.send",
        "creator.contracts.view_terms", "creator.briefs.apply", "creator.contracts.propose",
    ],
    "Operator": [
        "creator.calendar.view", "creator.invites.view", "creator.calendar.add_manual",
        "creator.replies.suggest", "creator.activity.view_own", "creator.chat.read", "creator.chat.send",
        "creator.contracts.view_terms", "creator.briefs.apply", "creator.contracts.propose",
        "creator.invites.respond", "creator.events.join", "creator.collab.draft", "creator.deliverables.submit",
        "creator.mediakit.edit", "creator.payments.view_status", "creator.disputes.prepare", "creator.reviews.draft",
    ],
}


def _clamp(scope, allowed):
    if not allowed or scope in allowed:
        return scope
    narrower = [s for s in allowed if SCOPE_ORDER.index(s) <= SCOPE_ORDER.index(scope)]
    return max(narrower, key=SCOPE_ORDER.index) if narrower else None


def _expanded_old(grants):
    """old grant -> every new catalog key that grant covers through the legacy map.

    Several old keys can map to one new key. The engine considers all of them and uses the least
    restrictive grant first, so keep the unconditioned/unlimited candidate at the widest scope.
    """
    def score(value):
        scope, condition, flag, limit, _legacy = value
        return (condition is not None, flag is not None, limit is not None, -SCOPE_ORDER.index(scope))

    out = {}
    for old_key, scope, condition, flag, limit in grants:
        for new_key, sources in LEGACY.items():
            for source, cap in sources:
                if source == old_key:
                    candidate = ("own" if cap == "own" else scope, condition, flag, limit, True)
                    if new_key not in out or score(candidate) < score(out[new_key]):
                        out[new_key] = candidate
    return out


def _module_grants(conn, side, kind, modules, scope, read_only):
    rows = conn.execute("""
        SELECT key, allowed_scopes::text[] AS scopes FROM permissions
        WHERE side = %s::perm_side AND module = ANY(%s) AND module IS NOT NULL AND NOT owner_only
          AND (%s::text IS NULL OR %s::text = ANY(org_kinds)) AND (%s = false OR risk = 0)
        """, (side, list(modules), kind, kind, read_only)).fetchall()
    out = {}
    for row in rows:
        chosen = _clamp(scope, tuple(row[1]))
        if chosen:
            out[row[0]] = (chosen, None, None, None, False)
    return out


def create_role(conn, org_id, name, description, *, branch_id=None, scope_rule="either", grants=None, role_id=None):
    if role_id is None:
        role_id = conn.execute("""
            INSERT INTO org_roles(org_id, name, description, scope_rule, branch_id)
            VALUES (%s, %s, %s, %s, %s) RETURNING id
            """, (org_id, name, description, scope_rule, branch_id)).fetchone()[0]
    else:
        conn.execute("""
            INSERT INTO org_roles(id, org_id, name, description, scope_rule, branch_id)
            VALUES (%s, %s, %s, %s, %s, %s)
            """, (role_id, org_id, name, description, scope_rule, branch_id))
    for key, (scope, condition, flag, limit, legacy) in (grants or {}).items():
        conn.execute("""
            INSERT INTO org_role_permissions(role_id, permission_id, scope, condition_key, requires_flag, limit_kind,
                                             legacy)
            SELECT %s, id, %s, %s, %s, %s, %s FROM permissions
            WHERE key = %s AND module IS NOT NULL AND NOT owner_only
            ON CONFLICT DO NOTHING
            """, (role_id, scope, condition, flag, limit, legacy, key))
    return role_id


def create_org_role(conn, org_id, role_name, *, kind="brand", branch_id=None, role_id=None):
    grants = _expanded_old(OLD_ROLE_GRANTS.get(role_name, []))
    modules = ROLE_MODULES.get(role_name)
    if modules:
        scope, names, read_only = modules
        for key, value in _module_grants(conn, "org", kind, names, scope, read_only).items():
            grants.setdefault(key, value)
    if role_name == "Social Lead":
        grants = _expanded_old([
            _grant("brand.creators.discover"), _grant("brand.briefs.draft"), _grant("brand.events.draft"),
            _grant("brand.chat.participate"), _grant("brand.chat.view")])
        for key, value in _module_grants(conn, "org", kind, ROLE_MODULES["Social Lead"][1],
                                         "branch", False).items():
            grants.setdefault(key, value)
    description = {
        "Brand Manager": "Runs every branch. Signing and funding still need the right flags.",
        "Branch Manager": "Runs one branch: team, briefs, events and deals.",
        "Marketing Employee": "Discovers creators, drafts briefs, chats and reviews deliverables.",
        "Finance": "Protected holds, second approvals and refunds. No creator contact.",
        "Viewer": "Read-only access.",
        "Social Lead": "Finds creators, drafts briefs and events, and chats with creators.",
        "Agency Administrator": "Runs the agency team, roles and talent overview.",
        "Talent Manager": "Finds creators, sends requests and can be proposed as a manager.",
        "Coordinator": "Views talent and request status.",
    }.get(role_name, role_name)
    return create_role(conn, org_id, role_name, description, branch_id=branch_id, grants=grants, role_id=role_id)


def create_creator_role(conn, creator_id, role_name, *, role_id=None):
    grants = {}
    for old_key in CREATOR_ROLE_GRANTS[role_name]:
        for new_key, sources in LEGACY.items():
            if any(source == old_key for source, _cap in sources):
                grants[new_key] = (None, None, None, None)
    if role_id is None:
        role_id = conn.execute("""
            INSERT INTO creator_roles(creator_id, name, description) VALUES (%s, %s, %s) RETURNING id
            """, (creator_id, role_name, f"Custom manager role: {role_name}")).fetchone()[0]
    else:
        conn.execute("INSERT INTO creator_roles(id, creator_id, name, description) VALUES (%s, %s, %s, %s)",
                     (role_id, creator_id, role_name, f"Custom manager role: {role_name}"))
    for key in grants:
        conn.execute("""
            INSERT INTO creator_role_permissions(role_id, permission_id)
            SELECT %s, id FROM permissions WHERE key = %s AND module IS NOT NULL AND is_delegable
            ON CONFLICT DO NOTHING
            """, (role_id, key))
    return role_id


def assign(conn, org_id, member_id, role_id, branch_id=None, *, valid_from=None, valid_until=None,
           granted_by=None):
    conn.execute("""
        INSERT INTO org_member_roles(org_id, member_id, role_id, branch_id, valid_from, valid_until,
                                     granted_by_member_id)
        VALUES (%s, %s, %s, %s, COALESCE(%s, now()), %s, %s)
        ON CONFLICT DO NOTHING
        """, (org_id, member_id, role_id, branch_id, valid_from, valid_until, granted_by))

