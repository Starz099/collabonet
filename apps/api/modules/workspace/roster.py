"""Roster: creators a company has saved or worked with. Notes, tags, ending a relationship, export.

Sub-permissions: org.roster.list.view, notes.write, tags.edit, relationship.end, list.export. A row is visible
when the viewer's grant reaches the relationship owner's branch (or the viewer owns it). Rates and terms are
never part of the roster.
"""
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field

from modules.notify import member_users, notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_org
from .common import audit, consume_step_up, membership
from .discover_lists import limits
from .outreach import lock_pair
from .schemas import Input, Note, ShortText

router = APIRouter(prefix="/api/v1", tags=["roster"])
# The Brand Manager grant carries this condition; the export below is both logged and rate limited.
EXPORT_CONDITIONS = ("logged_and_rate_limited",)
OPEN_DEAL_STATUSES = ("negotiating", "pending_signature", "pending_funding", "active", "disputed")

ROW = """
SELECT r.creator_id,c.display_name AS creator_name,c.handle,c.city,r.is_saved,r.first_engaged_at,r.last_engaged_at,
    r.ended_at,r.end_reason,r.preferred_contact_until,
    COALESCE(oc.owner_member_id,r.last_owner_member_id) AS owner_member_id,
    COALESCE(oc.branch_id,r.last_owner_branch_id) AS branch_id,
    ou.full_name AS owner_name,ob.name AS branch_name,oc.state::text AS claim_state,
    pu.full_name AS preferred_contact_name,
    ARRAY(SELECT t.tag FROM roster_tags t WHERE t.org_id=r.org_id AND t.creator_id=r.creator_id ORDER BY t.tag) AS tags,
    (SELECT count(*) FROM roster_notes n WHERE n.org_id=r.org_id AND n.creator_id=r.creator_id) AS note_count,
    (SELECT count(*) FROM deals d WHERE d.org_id=r.org_id AND d.creator_id=r.creator_id) AS deal_count,
    (SELECT t.id FROM chat_threads t WHERE t.org_id=r.org_id AND t.creator_id=r.creator_id
        AND t.thread_type='brand_creator' LIMIT 1) AS thread_id
FROM brand_creator_relationships r JOIN creators c ON c.id=r.creator_id
LEFT JOIN outreach_claims oc ON oc.org_id=r.org_id AND oc.creator_id=r.creator_id AND oc.released_at IS NULL
LEFT JOIN org_members om ON om.id=COALESCE(oc.owner_member_id,r.last_owner_member_id)
LEFT JOIN users ou ON ou.id=om.user_id
LEFT JOIN org_branches ob ON ob.id=COALESCE(oc.branch_id,r.last_owner_branch_id)
LEFT JOIN org_members pm ON pm.id=r.preferred_contact_member_id
LEFT JOIN users pu ON pu.id=pm.user_id"""
IN_ROSTER = """r.org_id=%s AND (r.first_engaged_at IS NOT NULL OR r.is_saved OR r.ended_at IS NOT NULL
    OR EXISTS (SELECT 1 FROM deals d WHERE d.org_id=r.org_id AND d.creator_id=r.creator_id))"""


class NoteIn(Input):
    body: Note


class TagsIn(Input):
    tags: list[str] = Field(max_length=20)


class EndIn(Input):
    reason: str
    note: ShortText | None = None


class ExportIn(Input):
    step_up_event_id: UUID


def relationship(conn, org_id, creator_id, *, lock=False):
    row = conn.execute(ROW + " WHERE " + IN_ROSTER + " AND r.creator_id=%s" + (" FOR UPDATE OF r" if lock else ""),
                       (org_id, creator_id)).fetchone()
    if row is None:
        raise missing()
    return row


def visible(conn, uid, org_id, row):
    return org_grant(conn, uid, org_id, k.ORG_ROSTER_LIST_VIEW, branch=row["branch_id"],
                     owners=(row["owner_member_id"],))


def allowed_relationship(conn, uid, org_id, creator_id, key, *, lock=False):
    row = relationship(conn, org_id, creator_id, lock=lock)
    if not visible(conn, uid, org_id, row):
        raise missing()
    require_org(conn, uid, org_id, key, branch=row["branch_id"], owners=(row["owner_member_id"],))
    return row


def public(row, member):
    return {key: value for key, value in row.items() if key != "owner_member_id"} | {
        "mine": row["owner_member_id"] == member["id"]}


def options(conn):
    return {"tags": conn.execute("SELECT code,label FROM roster_tag_options ORDER BY position").fetchall(),
            "end_reasons": conn.execute("SELECT code,label FROM relationship_end_reasons ORDER BY position").fetchall()}


def daily_roster_export(conn, org_id, member_id):
    limit = conn.execute("SELECT roster_export_daily_limit AS n FROM org_settings WHERE org_id=%s", (org_id,)).fetchone()
    limit = limit["n"] if limit else 3
    used = conn.execute("""
        SELECT count(*) AS n FROM creator_exports WHERE org_id=%s AND member_id=%s AND kind='roster'
          AND created_at>=date_trunc('day', now())
        """, (org_id, member_id)).fetchone()["n"]
    return {"daily_limit": limit, "used_today": used, "remaining": max(limit - used, 0)}


@router.get("/organizations/{org_id}/roster")
def roster(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_ROSTER_LIST_VIEW, collection=True)
    member = membership(conn, uid, org_id)
    rows = [public(r, member) for r in conn.execute(ROW + " WHERE " + IN_ROSTER + " ORDER BY c.display_name,c.id",
                                                    (org_id,)).fetchall() if visible(conn, uid, org_id, r)]
    can = {name: bool(org_grant(conn, uid, org_id, key, collection=True, step_up_gap=True, conditions=EXPORT_CONDITIONS))
           for name, key in (("notes", k.ORG_ROSTER_NOTES_WRITE), ("tags", k.ORG_ROSTER_TAGS_EDIT),
                             ("end", k.ORG_ROSTER_RELATIONSHIP_END), ("export", k.ORG_ROSTER_LIST_EXPORT))}
    return {"roster": rows, "options": options(conn), "can": can, "export": daily_roster_export(conn, org_id, member["id"]),
            "note_max_chars": limits(conn, "roster")["roster_note_max_chars"]}


@router.get("/organizations/{org_id}/roster/{creator_id}/notes")
def notes(org_id: UUID, creator_id: UUID, ctx: Context):
    conn, uid = ctx
    allowed_relationship(conn, uid, org_id, creator_id, k.ORG_ROSTER_LIST_VIEW)
    return {"notes": conn.execute("""
        SELECT n.id,n.body,n.created_at,u.full_name AS author FROM roster_notes n
        JOIN org_members m ON m.id=n.author_member_id JOIN users u ON u.id=m.user_id
        WHERE n.org_id=%s AND n.creator_id=%s ORDER BY n.created_at DESC,n.id LIMIT 200
        """, (org_id, creator_id)).fetchall()}


@router.post("/organizations/{org_id}/roster/{creator_id}/notes", status_code=201)
def add_note(org_id: UUID, creator_id: UUID, data: NoteIn, ctx: Context):
    conn, uid = ctx
    allowed_relationship(conn, uid, org_id, creator_id, k.ORG_ROSTER_NOTES_WRITE)
    cap = limits(conn, "roster")["roster_note_max_chars"]
    if len(data.body) > cap:
        raise HTTPException(422, f"A note holds at most {cap} characters")
    member = membership(conn, uid, org_id)
    note = conn.execute("""
        INSERT INTO roster_notes(org_id,creator_id,author_member_id,body) VALUES (%s,%s,%s,%s) RETURNING id,body,created_at
        """, (org_id, creator_id, member["id"], data.body)).fetchone()
    audit(conn, uid, "roster.note_added", "creator", creator_id, org_id=org_id)
    return note


@router.put("/organizations/{org_id}/roster/{creator_id}/tags")
def set_tags(org_id: UUID, creator_id: UUID, data: TagsIn, ctx: Context):
    conn, uid = ctx
    allowed_relationship(conn, uid, org_id, creator_id, k.ORG_ROSTER_TAGS_EDIT)
    tags = list(dict.fromkeys(data.tags))
    known = {r["code"] for r in conn.execute("SELECT code FROM roster_tag_options").fetchall()}
    if not set(tags) <= known:
        raise HTTPException(422, "Unknown tag")
    member = membership(conn, uid, org_id)
    conn.execute("DELETE FROM roster_tags WHERE org_id=%s AND creator_id=%s AND NOT (tag=ANY(%s))",
                 (org_id, creator_id, tags))
    for tag in tags:
        conn.execute("""
            INSERT INTO roster_tags(org_id,creator_id,tag,added_by_member_id) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING
            """, (org_id, creator_id, tag, member["id"]))
    return {"tags": sorted(tags)}


@router.post("/organizations/{org_id}/roster/{creator_id}/end")
def end_relationship(org_id: UUID, creator_id: UUID, data: EndIn, ctx: Context):
    """Release the claim and start the preferred-contact period set in org_settings.preferred_contact_days."""
    conn, uid = ctx
    lock_pair(conn, org_id, creator_id)
    row = allowed_relationship(conn, uid, org_id, creator_id, k.ORG_ROSTER_RELATIONSHIP_END, lock=True)
    if row["ended_at"] is not None:
        raise conflict("This relationship has already ended")
    if not conn.execute("SELECT 1 FROM relationship_end_reasons WHERE code=%s", (data.reason,)).fetchone():
        raise HTTPException(422, "Unknown reason")
    if conn.execute("SELECT 1 FROM deals WHERE org_id=%s AND creator_id=%s AND status::text=ANY(%s) LIMIT 1",
                    (org_id, creator_id, list(OPEN_DEAL_STATUSES))).fetchone():
        raise conflict("Finish or cancel the open deals before ending the relationship")
    member = membership(conn, uid, org_id)
    claim = conn.execute("""
        SELECT id FROM outreach_claims WHERE org_id=%s AND creator_id=%s AND released_at IS NULL FOR UPDATE
        """, (org_id, creator_id)).fetchone()
    if claim:
        conn.execute("""
            UPDATE invitations SET status='withdrawn',withdrawn_at=now() WHERE claim_id=%s AND status='invited'
            """, (claim["id"],))
        conn.execute("SELECT fn_release_claim_if_idle(%s,'relationship_ended',true)", (claim["id"],))
        conn.execute("UPDATE outreach_claims SET released_by_member_id=%s WHERE id=%s", (member["id"], claim["id"]))
    owner = row["owner_member_id"]
    conn.execute("""
        UPDATE brand_creator_relationships SET ended_at=now(),end_reason=%s,ended_by_member_id=%s,is_saved=false,
            last_owner_member_id=COALESCE(%s::uuid,last_owner_member_id),
            last_owner_branch_id=COALESCE(%s::uuid,last_owner_branch_id),
            preferred_contact_member_id=COALESCE(%s::uuid,preferred_contact_member_id),
            preferred_contact_until=CASE WHEN COALESCE(%s::uuid,preferred_contact_member_id) IS NULL THEN NULL ELSE
                now()+make_interval(days=>(SELECT preferred_contact_days FROM org_settings WHERE org_id=%s)) END
        WHERE org_id=%s AND creator_id=%s
        """, (data.reason, member["id"], owner, row["branch_id"], owner, owner, org_id, org_id, creator_id))
    if data.note:
        conn.execute("INSERT INTO roster_notes(org_id,creator_id,author_member_id,body) VALUES (%s,%s,%s,%s)",
                     (org_id, creator_id, member["id"], f"Relationship ended: {data.note}"))
    if owner and owner != member["id"]:
        notify(conn, member_users(conn, [owner]), "roster.relationship_ended", f"{row['creator_name']} was ended from the roster",
               org_id=org_id, entity_type="creator", entity_id=creator_id)
    audit(conn, uid, "roster.relationship_ended", "creator", creator_id, org_id=org_id, metadata={"reason": data.reason})
    return relationship(conn, org_id, creator_id)


@router.post("/organizations/{org_id}/roster/export")
def export_roster(org_id: UUID, data: ExportIn, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_ROSTER_LIST_EXPORT, collection=True, step_up=True,
                conditions=EXPORT_CONDITIONS)
    member = membership(conn, uid, org_id)
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"export:{org_id}:{member['id']}",))
    quota = daily_roster_export(conn, org_id, member["id"])
    if quota["remaining"] <= 0:
        raise HTTPException(429, f"Export limit reached: {quota['daily_limit']} per day")
    consume_step_up(conn, uid, data.step_up_event_id, "export_data", "organization", org_id)
    rows = [r for r in conn.execute(ROW + " WHERE " + IN_ROSTER + " ORDER BY c.display_name,c.id", (org_id,)).fetchall()
            if visible(conn, uid, org_id, r)]
    out = [{"name": r["creator_name"], "handle": r["handle"], "city": r["city"], "owner": r["owner_name"],
            "branch": r["branch_name"], "state": "ended" if r["ended_at"] else (r["claim_state"] or "past"),
            "tags": "; ".join(r["tags"]), "deals": r["deal_count"], "first_engaged_at": r["first_engaged_at"],
            "last_engaged_at": r["last_engaged_at"]} for r in rows]
    conn.execute("INSERT INTO creator_exports(org_id,member_id,kind,item_count) VALUES (%s,%s,'roster',%s)",
                 (org_id, member["id"], len(out)))
    audit(conn, uid, "roster.exported", "organization", org_id, org_id=org_id, metadata={"rows": len(out)})
    return {"columns": list(out[0]) if out else ["name", "handle", "city", "owner", "branch", "state", "tags", "deals",
                                                "first_engaged_at", "last_engaged_at"],
            "rows": out, "export": daily_roster_export(conn, org_id, member["id"])}
