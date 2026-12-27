from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import AnyHttpUrl, Field

from modules.rbac import keys as k

from .access import Context, missing, org_grant, require_creator, require_org
from .creator_profile import language_codes
from .schemas import Currency, Input, Name, Note, Patch, Platform, ShortText, patch_row

router = APIRouter(prefix="/api/v1", tags=["creators"])
Amount = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
Country = Annotated[str, Field(pattern=r"^[A-Z]{2}$")]
PROFILE = """SELECT c.id, c.display_name, c.handle, c.bio, c.headline, c.city, c.country,
    c.languages, c.verification_status, c.is_discoverable,
    ARRAY(SELECT g.name FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id
          WHERE cg.creator_id=c.id ORDER BY g.name) AS genres,
    COALESCE((SELECT jsonb_agg(jsonb_build_object('platform', p.platform, 'handle', p.handle,
        'followers', p.follower_count, 'average_views', p.avg_views, 'engagement_rate', p.engagement_rate,
        'verified', p.is_verified) ORDER BY p.platform,p.id)
        FROM creator_platforms p WHERE p.creator_id=c.id), '[]') AS platforms,
    r.avg_rating AS rating, COALESCE(r.review_count,0) AS review_count
    FROM creators c JOIN users u ON u.id=c.owner_user_id AND u.status='active' AND u.deleted_at IS NULL
    LEFT JOIN v_creator_rating_summary r ON r.creator_id=c.id"""


class PortfolioLink(Input):
    id: UUID | None = None
    title: Name
    url: AnyHttpUrl


class MediaKitPatch(Patch):
    display_name: Name = None
    bio: Note | None = None
    headline: ShortText | None = None
    city: Name | None = None
    country: Country | None = None
    languages: list[Name] = Field(default_factory=list, max_length=25)
    genre_ids: list[int] = Field(default_factory=list, max_length=25)
    portfolio: list[PortfolioLink] = Field(default_factory=list, max_length=50)
    is_discoverable: bool = None


class Rate(Input):
    platform: Platform | None = None
    deliverable_type: Name
    amount: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
    currency: Currency
    is_public: bool = True


class Floor(Input):
    amount: Amount
    currency: Currency


class RatePatch(Patch):
    rates: list[Rate] = Field(default_factory=list, max_length=50)
    floor: Floor | None = None


def public_profile(conn, creator_id, *, discoverable=False, private=False):
    row = conn.execute(PROFILE + """
        WHERE c.id=%s AND c.status='active' AND (NOT %s OR c.is_discoverable)
        """, (creator_id, discoverable)).fetchone()
    if row is None:
        raise missing()
    row["portfolio"] = conn.execute("""
        SELECT id,title,description,platform,brand_name,external_url,(file_id IS NOT NULL) AS has_file
        FROM creator_portfolio_items
        WHERE creator_id=%s ORDER BY sort_order,id
        """, (creator_id,)).fetchall()
    if not discoverable:
        row["rates"] = profile_rates(conn, creator_id, private=private)
    if private:
        row["floor"] = conn.execute("""
            SELECT min_rate_floor AS amount,min_rate_currency AS currency FROM creator_private_settings
            WHERE creator_id=%s AND min_rate_floor IS NOT NULL
            """, (creator_id,)).fetchone()
    return row


def profile_rates(conn, creator_id, *, private=False):
    return conn.execute("""
        SELECT platform,deliverable_type,amount,currency,is_public FROM creator_rates
        WHERE creator_id=%s AND (%s OR is_public) ORDER BY deliverable_type,platform,currency
        """, (creator_id, private)).fetchall()


@router.get("/creators/genres")
def genres(ctx: Context):
    conn, _ = ctx
    return {"genres": conn.execute("SELECT id,slug,name FROM genres ORDER BY name,id").fetchall()}


@router.get("/creators/{creator_id}/profile")
def profile(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_MEDIAKIT_VIEW)
    return public_profile(conn, creator_id, private=actor["manager_id"] is None)


@router.patch("/creators/{creator_id}/profile")
def update_profile(creator_id: UUID, data: MediaKitPatch, ctx: Context):
    conn, uid = ctx
    changes = data.changes()
    # Each part of the Media Kit has its own key: bio and languages, portfolio items, discoverability (creator-only).
    parts = {k.CREATOR_PROFILE_MEDIAKIT_EDIT_BIO: bool(set(changes) - {"portfolio", "is_discoverable"}) or not changes,
             k.CREATOR_PROFILE_MEDIAKIT_EDIT_PORTFOLIO: "portfolio" in changes,
             k.CREATOR_PROFILE_DISCOVERABLE_TOGGLE: "is_discoverable" in changes}
    actor = None
    for key, needed in parts.items():
        if needed:
            actor = require_creator(conn, uid, creator_id, key)
    if "languages" in changes:
        changes["languages"] = language_codes(conn, changes["languages"])
    genre_ids = changes.pop("genre_ids", None)
    portfolio = changes.pop("portfolio", None)
    conn.execute("SELECT id FROM creators WHERE id=%s FOR UPDATE", (creator_id,))
    patch_row(conn, "creators", creator_id, changes, "id")
    if genre_ids is not None:
        ids = set(genre_ids)
        known = conn.execute("SELECT id FROM genres WHERE id=ANY(%s::int[])", (list(ids),)).fetchall()
        if len(known) != len(ids):
            raise HTTPException(422, "Unknown genre")
        conn.execute("DELETE FROM creator_genres WHERE creator_id=%s", (creator_id,))
        for genre in known:
            conn.execute("INSERT INTO creator_genres VALUES (%s,%s)", (creator_id, genre["id"]))
    if portfolio is not None:
        links = [link["id"] for link in portfolio if link.get("id")]
        if len(set(links)) != len(links):
            raise HTTPException(422, "Duplicate portfolio item")
        conn.execute("""
            DELETE FROM creator_portfolio_items
            WHERE creator_id=%s AND file_id IS NULL AND NOT id=ANY(%s::uuid[])
            """, (creator_id, links))
        for position, link in enumerate(portfolio):
            values = (link["title"], str(link["url"]), position)
            if link.get("id"):
                updated = conn.execute("""
                    UPDATE creator_portfolio_items SET title=%s,external_url=%s,sort_order=%s
                    WHERE creator_id=%s AND id=%s AND file_id IS NULL
                    """, (*values, creator_id, link["id"])).rowcount
                if not updated:
                    raise HTTPException(422, "Unknown portfolio link")
            else:
                conn.execute("""
                    INSERT INTO creator_portfolio_items(title,external_url,sort_order,creator_id)
                    VALUES (%s,%s,%s,%s)
                    """, (*values, creator_id))
    return public_profile(conn, creator_id, private=actor["manager_id"] is None)


@router.patch("/creators/{creator_id}/rates")
def update_rates(creator_id: UUID, data: RatePatch, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_RATES_EDIT)  # creator-only: a manager gets 403
    conn.execute("SELECT id FROM creators WHERE id=%s FOR UPDATE", (creator_id,))
    if "rates" in data.model_fields_set:
        keys = {(r.platform, r.deliverable_type, r.currency) for r in data.rates}
        if len(keys) != len(data.rates):
            raise HTTPException(422, "Duplicate rate")
        current = {(r["platform"], r["deliverable_type"], r["currency"]): r["id"]
                   for r in conn.execute("""
                       SELECT id,platform,deliverable_type,currency FROM creator_rates WHERE creator_id=%s
                       """, (creator_id,))}
        removed = [row_id for key, row_id in current.items() if key not in keys]
        conn.execute("DELETE FROM creator_rates WHERE id=ANY(%s::uuid[])", (removed,))
        for rate in data.rates:
            existing = current.get((rate.platform, rate.deliverable_type, rate.currency))
            if existing:
                conn.execute("UPDATE creator_rates SET amount=%s,is_public=%s,updated_at=now() WHERE id=%s",
                             (rate.amount, rate.is_public, existing))
            else:
                conn.execute("""
                    INSERT INTO creator_rates(creator_id,platform,deliverable_type,amount,currency,is_public)
                    VALUES (%s,%s,%s,%s,%s,%s)
                    """, (creator_id, rate.platform, rate.deliverable_type, rate.amount, rate.currency, rate.is_public))
    if "floor" in data.model_fields_set:
        floor = data.floor
        conn.execute("""
            INSERT INTO creator_private_settings(creator_id,min_rate_floor,min_rate_currency) VALUES (%s,%s,%s)
            ON CONFLICT (creator_id) DO UPDATE SET min_rate_floor=excluded.min_rate_floor,
                min_rate_currency=excluded.min_rate_currency,updated_at=now()
            """, (creator_id, floor.amount if floor else None, floor.currency if floor else None))
    return public_profile(conn, creator_id, private=True)


# GET /organizations/{org_id}/creators (Discover search) lives in discover_search.py.


@router.get("/organizations/{org_id}/creators/{creator_id}")
def media_kit(org_id: UUID, creator_id: UUID, ctx: Context):
    conn, uid = ctx
    row = read_kit(conn, uid, org_id, creator_id)
    # Every open is logged (design 5.5): who opened which kit and when.
    conn.execute("""
        INSERT INTO creator_kit_views(org_id,creator_id,member_id)
        SELECT %s,%s,m.id FROM org_members m WHERE m.org_id=%s AND m.user_id=%s AND m.status='active'
        """, (org_id, creator_id, org_id, uid))
    return row


def read_kit(conn, uid, org_id, creator_id):
    """The media kit as this member may see it. Opening it is logged by `media_kit`, comparing is not."""
    require_org(conn, uid, org_id, k.ORG_DISCOVER_MEDIAKIT_VIEW, collection=True, conditions=("view_only",))
    row = public_profile(conn, creator_id, discoverable=True)
    rate_grant = org_grant(conn, uid, org_id, k.ORG_DISCOVER_MEDIAKIT_VIEW_RATES, collection=True)
    if rate_grant:
        row["rate_bands"] = conn.execute("""
            WITH starting AS (
                SELECT currency,min(amount) AS amount FROM creator_rates
                WHERE creator_id=%s AND is_public GROUP BY currency
            ), bands AS (
                SELECT currency,amount, power(10::numeric,greatest(1,floor(log(greatest(1,amount))))) AS width
                FROM starting
            )
            SELECT currency,floor(amount/width)*width AS lower,(floor(amount/width)+1)*width AS upper
            FROM bands ORDER BY currency
            """, (creator_id,)).fetchall()
        engagement = conn.execute("""
            SELECT branch_id,owner_member_id FROM outreach_claims WHERE org_id=%s AND creator_id=%s
              AND state='engaged' AND released_at IS NULL
            """, (org_id, creator_id)).fetchone()
        if engagement:
            # The relationship owner, or anyone whose outreach reaches beyond their own relationships.
            if org_grant(conn, uid, org_id, k.ORG_DISCOVER_MEDIAKIT_VIEW_HISTORY, branch=engagement["branch_id"],
                         owners=(engagement["owner_member_id"],)):
                row["rates"] = profile_rates(conn, creator_id)
    return row
