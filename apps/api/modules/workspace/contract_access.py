"""Confidential contracts: the one rule for who on the brand side may see terms, amounts and the PDF.

A deal is confidential while its current or signed contract version has is_confidential set. Then, on the brand
side, only these people see the terms, amounts, holds, releases and the PDF:
  - the deal owner and the backup owner,
  - people listed on the deal (deal_participants),
  - authorized signatories,
  - holders of a contracts view permission with company-wide scope (the company owner included).
The creator side is a party to the contract and is not limited here. Every read path that returns contract terms or
amounts calls `can_view_confidential_contract` (directly or through `hidden_deal_ids`).
"""
from fastapi import HTTPException

from modules.rbac import keys as k
from modules.rbac.engine import org_grant, org_member

RESTRICTED_MESSAGE = ("This contract is confidential. Only the deal owner, backup owner, people on the deal, "
                      "authorized signatories and company-wide contract viewers can open its terms and amounts.")
VIEW_KEYS = (k.ORG_CONTRACTS_TERMS_VIEW, k.ORG_CONTRACTS_AMOUNTS_VIEW)
CONFIDENTIAL = """EXISTS (SELECT 1 FROM contract_versions v WHERE v.is_confidential
                           AND v.id IN (d.current_version_id, d.signed_version_id))"""


def is_confidential(conn, deal_id):
    return conn.execute(f"SELECT {CONFIDENTIAL} AS c FROM deals d WHERE d.id=%s", (deal_id,)).fetchone()["c"]


def has_access(conn, uid, deal):
    """Brand-side exceptions from the module docstring for one deal row (needs id, org_id and both owner ids)."""
    me = org_member(conn, uid, deal["org_id"])
    if me is None:
        return False
    if me["member_id"] in (deal["owner_member_id"], deal["backup_owner_member_id"]) or me["is_authorized_signatory"]:
        return True
    if conn.execute("""
            SELECT 1 FROM deal_participants WHERE deal_id=%s AND user_id=%s AND party='brand' AND removed_at IS NULL
            """, (deal["id"], uid)).fetchone():
        return True
    for key in VIEW_KEYS:
        grant = org_grant(conn, uid, deal["org_id"], key, conditions=("view_only",))
        if grant is not None and grant["scope"] == "organization":
            return True
    return False


def can_view_confidential_contract(conn, uid, deal):
    """True when `uid` may see the contract details of `deal` (a dict with at least `id`).

    Not confidential: True. Not a member of the deal's company (the creator side): True, because the creator is a
    party and the caller has already been authorised for the deal by its own permission checks.
    """
    row = conn.execute(f"""
        SELECT d.id,d.org_id,d.owner_member_id,d.backup_owner_member_id,{CONFIDENTIAL} AS confidential
        FROM deals d WHERE d.id=%s
        """, (deal["id"],)).fetchone()
    if row is None or not row["confidential"]:
        return True
    if org_member(conn, uid, row["org_id"]) is None:
        return True
    return has_access(conn, uid, row)


def require_contract_access(conn, uid, deal):
    if not can_view_confidential_contract(conn, uid, deal):
        raise HTTPException(403, RESTRICTED_MESSAGE)


def hidden_deal_ids(conn, uid, org_id):
    """Ids of the company's confidential deals whose details `uid` may not see. Use it to filter lists and sums."""
    rows = conn.execute(f"""
        SELECT d.id,d.org_id,d.owner_member_id,d.backup_owner_member_id FROM deals d
        WHERE d.org_id=%s AND {CONFIDENTIAL}
        """, (org_id,)).fetchall()
    return [r["id"] for r in rows if not has_access(conn, uid, r)]
