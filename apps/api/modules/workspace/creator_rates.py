"""Rate suggestions: a manager suggests a rate, the creator accepts or rejects it (design 11, profile rates).

Only the creator edits rates (creator.profile.rates.edit is creator-only). A manager holding
creator.profile.rates.suggest adds a suggestion; accepting it writes the rate on the creator's rate card.
The private minimum rate is never read here.
"""
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field

from modules.notify import notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, require_creator
from .common import audit
from .creator_profile import limit
from .schemas import Currency, Input, Name, Note

router = APIRouter(prefix="/api/v1/creators/{creator_id}/rate-suggestions", tags=["creator rates"])
SUGGESTION = """
SELECT s.id,s.creator_id,s.manager_id,u.full_name AS manager_name,s.platform::text AS platform,s.deliverable_type,
    s.currency,s.amount,s.note,s.status,s.decided_at,s.decision_note,s.created_at,
    (SELECT r.amount FROM creator_rates r WHERE r.creator_id=s.creator_id AND r.deliverable_type=s.deliverable_type
        AND r.currency=s.currency AND r.platform IS NOT DISTINCT FROM s.platform AND r.is_public) AS current_amount
FROM creator_rate_suggestions s JOIN creator_managers cm ON cm.id=s.manager_id
JOIN users u ON u.id=s.suggested_by_user_id"""


class Suggestion(Input):
    platform: str | None = Field(default=None, max_length=40)
    deliverable_type: Name
    amount: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
    currency: Currency
    note: Note | None = None


class Decision(Input):
    decision: Literal["accepted", "rejected"]
    note: Note | None = None


def _read(conn, suggestion_id):
    return conn.execute(SUGGESTION + " WHERE s.id=%s", (suggestion_id,)).fetchone()


def _is_manager(conn, uid, creator_id):
    return conn.execute("SELECT 1 FROM creators WHERE id=%s AND owner_user_id=%s", (creator_id, uid)).fetchone() is None


@router.get("")
def list_suggestions(creator_id: UUID, ctx: Context):
    """The creator sees every suggestion. A manager sees their own."""
    conn, uid = ctx
    key = k.CREATOR_PROFILE_RATES_SUGGEST if _is_manager(conn, uid, creator_id) else k.CREATOR_PROFILE_MEDIAKIT_VIEW
    mine = require_creator(conn, uid, creator_id, key)["manager_id"]
    return {"suggestions": conn.execute(SUGGESTION + """
        WHERE s.creator_id=%s AND (%s::uuid IS NULL OR s.manager_id=%s)
        ORDER BY (s.status='pending') DESC,s.created_at DESC,s.id LIMIT 200
        """, (creator_id, mine, mine)).fetchall()}


@router.post("", status_code=201)
def suggest(creator_id: UUID, data: Suggestion, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_RATES_SUGGEST)
    if actor["manager_id"] is None:
        raise HTTPException(403, "Only a manager suggests rates. You can edit them directly.")
    if data.platform is not None and not conn.execute(
            "SELECT 1 FROM creator_platform_options WHERE code=%s AND is_active", (data.platform,)).fetchone():
        raise HTTPException(422, "Unknown platform")
    # A newer suggestion for the same rate line replaces the open one.
    conn.execute("""
        UPDATE creator_rate_suggestions SET status='withdrawn'
        WHERE manager_id=%s AND status='pending' AND platform IS NOT DISTINCT FROM %s::social_platform
          AND lower(deliverable_type)=lower(%s) AND currency=%s
        """, (actor["manager_id"], data.platform, data.deliverable_type, data.currency))
    open_count = conn.execute("SELECT count(*) AS n FROM creator_rate_suggestions WHERE manager_id=%s AND status='pending'",
                              (actor["manager_id"],)).fetchone()["n"]
    if open_count >= limit(conn, "max_pending_rate_suggestions"):
        raise conflict("Too many open suggestions. Wait for the creator to answer some.")
    row = conn.execute("""
        INSERT INTO creator_rate_suggestions(creator_id,manager_id,platform,deliverable_type,currency,amount,note,
            suggested_by_user_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (creator_id, actor["manager_id"], data.platform, data.deliverable_type, data.currency, data.amount,
              data.note, uid)).fetchone()
    name = conn.execute("SELECT full_name FROM users WHERE id=%s", (uid,)).fetchone()["full_name"]
    notify(conn, [actor["owner_user_id"]], "rate_suggestion.created", "New rate suggestion",
           body=f"{name} suggests {data.amount:g} {data.currency} for {data.deliverable_type}.", creator_id=creator_id,
           entity_type="creator_rate_suggestion", entity_id=row["id"], deep_link="/creator/profile")
    audit(conn, uid, "rate_suggestion.created", "creator_rate_suggestion", row["id"], creator_id=creator_id,
          manager_id=actor["manager_id"])
    return _read(conn, row["id"])


@router.post("/{suggestion_id}/withdraw")
def withdraw(creator_id: UUID, suggestion_id: UUID, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_RATES_SUGGEST)
    row = conn.execute("""
        SELECT status FROM creator_rate_suggestions WHERE id=%s AND creator_id=%s AND manager_id IS NOT DISTINCT FROM %s
        FOR UPDATE""", (suggestion_id, creator_id, actor["manager_id"])).fetchone()
    if row is None:
        raise missing()
    if row["status"] != "pending":
        raise conflict("This suggestion was already answered or withdrawn")
    conn.execute("UPDATE creator_rate_suggestions SET status='withdrawn' WHERE id=%s", (suggestion_id,))
    audit(conn, uid, "rate_suggestion.withdrawn", "creator_rate_suggestion", suggestion_id, creator_id=creator_id,
          manager_id=actor["manager_id"])
    return _read(conn, suggestion_id)


@router.post("/{suggestion_id}/decision")
def decide(creator_id: UUID, suggestion_id: UUID, data: Decision, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_RATES_EDIT)  # creator-only: a manager gets 403
    row = conn.execute("""
        SELECT s.*,cm.manager_user_id FROM creator_rate_suggestions s JOIN creator_managers cm ON cm.id=s.manager_id
        WHERE s.id=%s AND s.creator_id=%s FOR UPDATE OF s""", (suggestion_id, creator_id)).fetchone()
    if row is None:
        raise missing()
    if row["status"] != "pending":
        raise conflict("This suggestion was already answered or withdrawn")
    conn.execute("""
        UPDATE creator_rate_suggestions SET status=%s,decided_by_user_id=%s,decided_at=now(),decision_note=%s WHERE id=%s
        """, (data.decision, uid, data.note, suggestion_id))
    if data.decision == "accepted":
        conn.execute("SELECT id FROM creators WHERE id=%s FOR UPDATE", (creator_id,))
        updated = conn.execute("""
            UPDATE creator_rates SET amount=%s,updated_at=now()
            WHERE creator_id=%s AND platform IS NOT DISTINCT FROM %s AND lower(deliverable_type)=lower(%s) AND currency=%s
            """, (row["amount"], creator_id, row["platform"], row["deliverable_type"], row["currency"])).rowcount
        if not updated:
            conn.execute("""
                INSERT INTO creator_rates(creator_id,platform,deliverable_type,amount,currency) VALUES (%s,%s,%s,%s,%s)
                """, (creator_id, row["platform"], row["deliverable_type"], row["amount"], row["currency"]))
    notify(conn, [row["manager_user_id"]], f"rate_suggestion.{data.decision}",
           "Rate suggestion " + ("accepted" if data.decision == "accepted" else "declined"),
           body=f"{row['deliverable_type']}: {row['amount']:g} {row['currency']}", creator_id=creator_id,
           entity_type="creator_rate_suggestion", entity_id=suggestion_id, deep_link="/creator/profile")
    audit(conn, uid, f"rate_suggestion.{data.decision}", "creator_rate_suggestion", suggestion_id,
          creator_id=creator_id)
    return _read(conn, suggestion_id)
