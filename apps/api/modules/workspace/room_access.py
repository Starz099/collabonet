"""Deal room permissions in one place: every endpoint and the capability list the UI reads use this map."""
from fastapi import HTTPException

from modules.rbac import keys as k

from .access import creator_grant, missing
from .contract_access import can_view_confidential_contract
from .deals import org_deal_grant

VIEW = ("own_deals", "view_only")
OWN = ("own_deals",)
DRAFT = ("up_to_approval_limit_else_internal_approval", "within_approval_limit")

# action -> (permission key, allowed conditions, extra org_grant options)
ORG_ACTIONS = {
    "people_view": (k.ORG_DEALS_PEOPLE_VIEW, VIEW, {}),
    "activity_view": (k.ORG_DEALS_ACTIVITY_VIEW, VIEW, {}),
    "owner_change": (k.ORG_DEALS_OWNER_CHANGE, OWN, {}),
    "participants_edit": (k.ORG_DEALS_PARTICIPANTS_EDIT, OWN, {}),
    "deal_cancel": (k.ORG_DEALS_DEAL_CANCEL, OWN, {}),
    "deal_complete": (k.ORG_DEALS_DEAL_COMPLETE, OWN, {}),
    "terms_view": (k.ORG_CONTRACTS_TERMS_VIEW, VIEW, {}),
    "amounts_view": (k.ORG_CONTRACTS_AMOUNTS_VIEW, VIEW, {}),
    "draft_create": (k.ORG_CONTRACTS_DRAFT_CREATE, DRAFT, {"limit": "approval"}),
    "changes_resolve": (k.ORG_CONTRACTS_CHANGES_RESOLVE, DRAFT, {"limit": "approval"}),
    "countersign": (k.ORG_CONTRACTS_SIGNATURE_COUNTERSIGN, ("within_signing_limit",),
                    {"flag": "authorized_signatory", "limit": "signing"}),
    "snapshot_download": (k.ORG_CONTRACTS_SNAPSHOT_DOWNLOAD, VIEW, {}),
    "deliverables_view": (k.ORG_DELIVERABLES_LIST_VIEW, VIEW, {}),
    "files_view": (k.ORG_DELIVERABLES_FILES_VIEW, VIEW, {}),
    "review_approve": (k.ORG_DELIVERABLES_REVIEW_APPROVE, OWN, {}),
    "review_request_changes": (k.ORG_DELIVERABLES_REVIEW_REQUEST_CHANGES, OWN, {}),
    "review_reject": (k.ORG_DELIVERABLES_REVIEW_REJECT, OWN, {}),
    "dates_extend": (k.ORG_DELIVERABLES_DATES_EXTEND, OWN, {}),
    "payments_status_view": (k.ORG_PAYMENTS_STATUS_VIEW, VIEW, {}),
    "payments_amounts_view": (k.ORG_PAYMENTS_AMOUNTS_VIEW, VIEW, {}),
    "ledger_view": (k.ORG_PAYMENTS_LEDGER_VIEW, VIEW, {}),
    "hold_place": (k.ORG_PAYMENTS_HOLD_PLACE, (), {"flag": "funder"}),
    "release_execute": (k.ORG_PAYMENTS_RELEASE_EXECUTE, ("above_limit_needs_second_approver",), {"limit": "release"}),
    "release_second_approve": (k.ORG_PAYMENTS_RELEASE_SECOND_APPROVE, ("payment_related_only",), {}),
    "refund_request": (k.ORG_PAYMENTS_REFUND_REQUEST, OWN, {}),
    "refund_approve": (k.ORG_PAYMENTS_REFUND_APPROVE, (), {}),
    "invoices_download": (k.ORG_PAYMENTS_INVOICES_DOWNLOAD, (), {}),
}
CREATOR_ACTIONS = {
    "activity_view": k.CREATOR_DEALS_ACTIVITY_VIEW,
    "terms_view": k.CREATOR_CONTRACTS_TERMS_VIEW,
    "snapshot_download": k.CREATOR_CONTRACTS_SNAPSHOT_DOWNLOAD,
    "deliverables_view": k.CREATOR_DELIVERABLES_LIST_VIEW,
    "draft_upload": k.CREATOR_DELIVERABLES_DRAFT_UPLOAD,
    "work_submit": k.CREATOR_DELIVERABLES_WORK_SUBMIT,
    "extension_request": k.CREATOR_DELIVERABLES_DATES_REQUEST_EXTENSION,
    "payments_status_view": k.CREATOR_MONEY_STATUS_VIEW,
    "payments_amounts_view": k.CREATOR_MONEY_AMOUNTS_VIEW,
    "invoices_download": k.CREATOR_MONEY_INVOICES_DOWNLOAD,
    "earnings_view": k.CREATOR_MONEY_EARNINGS_VIEW,
    "contract_counter": k.CREATOR_CONTRACTS_VERSION_PROPOSE,
    "changes_request": k.CREATOR_CONTRACTS_CHANGES_REQUEST,
    "changes_resolve": k.CREATOR_CONTRACTS_VERSION_PROPOSE,
    "work_resubmit": k.CREATOR_DELIVERABLES_WORK_RESUBMIT,
}


# Actions that show or change contract terms or amounts. On a confidential contract they need
# can_view_confidential_contract on top of the permission.
CONFIDENTIAL_ACTIONS = frozenset({
    "terms_view", "amounts_view", "draft_create", "changes_resolve", "countersign", "snapshot_download",
    "payments_amounts_view", "ledger_view", "hold_place", "release_execute", "release_second_approve",
    "refund_request", "refund_approve", "invoices_download"})


def org_action(conn, uid, deal, action, *, gap=False):
    """The caller's company grant for `action`, or None. `gap` skips the fresh-verification check (UI hints only)."""
    key, conditions, options = ORG_ACTIONS[action]
    grant = org_deal_grant(conn, uid, deal, key, conditions=conditions, step_up=not gap, step_up_gap=gap, **options)
    if grant is not None and action in CONFIDENTIAL_ACTIONS and not can_view_confidential_contract(conn, uid, deal):
        return None
    return grant


def creator_action(conn, uid, deal, action):
    return creator_grant(conn, uid, deal["creator_id"], CREATOR_ACTIONS[action], deal_id=deal["id"])


def need_org(conn, uid, deal, action):
    grant = org_action(conn, uid, deal, action)
    if grant is None:
        raise missing()
    return grant


def need_creator(conn, uid, deal, action):
    grant = creator_action(conn, uid, deal, action)
    if grant is None:
        raise missing()
    return grant


def side_grant(conn, uid, deal, action):
    """('brand'|'creator', grant) for whichever side holds `action`; 404 when neither does."""
    if (grant := org_action(conn, uid, deal, action)) is not None:
        return "brand", grant
    if action in CREATOR_ACTIONS and (grant := creator_action(conn, uid, deal, action)) is not None:
        return "creator", grant
    raise missing()


def is_deal_reviewer(conn, uid, deal, grant):
    """Only the deal owner or an approver added to the deal may review deliverables, whatever the role grants."""
    return grant is not None and (grant["member_id"] == deal["owner_member_id"] or conn.execute("""
        SELECT 1 FROM deal_participants WHERE deal_id=%s AND org_member_id=%s AND user_id=%s
        AND party='brand' AND participant_role='approver' AND removed_at IS NULL
        """, (deal["id"], grant["member_id"], uid)).fetchone() is not None)


def capabilities(conn, uid, deal):
    """What the caller may do in this deal's room, by action name. The UI hides or disables buttons from this."""
    grants = {a: org_action(conn, uid, deal, a, gap=True) for a in ORG_ACTIONS}
    brand = {a: grant is not None for a, grant in grants.items()}
    for action in ("review_approve", "review_request_changes"):
        brand[action] = brand[action] and is_deal_reviewer(conn, uid, deal, grants[action])
    if any(brand.values()):
        return "brand", brand
    creator = {a: creator_action(conn, uid, deal, a) is not None for a in CREATOR_ACTIONS}
    if any(creator.values()):
        return "creator", creator
    raise missing()


def require_reason(settings, text):
    if text is None or len(text.strip()) < settings["min_reason_length"]:
        raise HTTPException(422, f"Give a reason of at least {settings['min_reason_length']} characters")
    return text.strip()


def room_settings(conn):
    return conn.execute("SELECT * FROM deal_room_settings WHERE singleton").fetchone()
