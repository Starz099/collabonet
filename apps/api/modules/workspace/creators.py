from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import AnyHttpUrl, Field

from .access import Context, brand_grant, missing, require_brand, require_creator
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
    amount: Amount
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
    actor = require_creator(conn, uid, creator_id, "creator.mediakit.edit")
    return public_profile(conn, creator_id, private=actor["manager_id"] is None)


@router.patch("/creators/{creator_id}/profile")
def update_profile(creator_id: UUID, data: MediaKitPatch, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, "creator.mediakit.edit")
    changes = data.changes()
    if "is_discoverable" in changes and actor["manager_id"]:
        raise HTTPException(403, "Only the creator can change profile visibility")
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
    actor = require_creator(conn, uid, creator_id, "creator.mediakit.edit")
    if actor["manager_id"]:
        raise HTTPException(403, "Only the creator can edit rates")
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


@router.get("/organizations/{org_id}/creators")
def discover(org_id: UUID, ctx: Context, q: str = Query("", max_length=120),
             genre: str = Query("", max_length=120), platform: Platform | None = None,
             city: str = Query("", max_length=120), min_followers: int = Query(0, ge=0, le=2147483647),
             limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)):
    conn, uid = ctx
    require_brand(conn, uid, org_id, "brand.creators.discover", collection=True, conditions=("view_only",))
    rows = conn.execute("SELECT result.*,COALESCE(chip.chip,'available') AS outreach_status FROM (" + PROFILE + """
        WHERE c.status='active' AND c.is_discoverable
          AND (%s='' OR position(lower(%s) in lower(concat_ws(' ',c.display_name,c.handle,c.headline,c.city,c.bio)))>0)
          AND (%s='' OR lower(c.city)=lower(%s))
          AND (%s='' OR EXISTS (
              SELECT 1 FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id
              WHERE cg.creator_id=c.id AND (g.slug=%s OR lower(g.name)=lower(%s))))
          AND ((%s::social_platform IS NULL AND %s=0) OR EXISTS (
              SELECT 1 FROM creator_platforms p WHERE p.creator_id=c.id
              AND (%s::social_platform IS NULL OR p.platform=%s)
              AND (%s=0 OR p.follower_count >= %s)))
        ORDER BY c.display_name,c.id LIMIT %s OFFSET %s
        ) result LEFT JOIN v_outreach_chip chip ON chip.org_id=%s AND chip.creator_id=result.id
        ORDER BY result.display_name,result.id
        """, (q.strip(), q.strip(), city.strip(), city.strip(), genre, genre, genre, platform,
              min_followers, platform, platform, min_followers, min_followers, limit + 1, offset, org_id)).fetchall()
    return {"creators": rows[:limit], "next_offset": offset + limit if len(rows) > limit else None}


@router.get("/organizations/{org_id}/creators/{creator_id}")
def media_kit(org_id: UUID, creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_brand(conn, uid, org_id, "brand.creators.discover", collection=True, conditions=("view_only",))
    row = public_profile(conn, creator_id, discoverable=True)
    rate_grant = brand_grant(conn, uid, org_id, "brand.creators.discover", collection=True)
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
            grant = brand_grant(conn, uid, org_id, "brand.creators.discover", branch=engagement["branch_id"])
            if grant and (grant["system_key"] in ("owner", "brand_manager", "branch_manager")
                          or grant["member_id"] == engagement["owner_member_id"]):
                row["rates"] = profile_rates(conn, creator_id)
    return row
