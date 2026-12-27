"""Editing company calendar entries (flow v3 sections 10.14 and 19.10).

An entry linked to a deal appears only to members who can open that deal. Times are stored in UTC.
Which kinds a person may edit is data (calendar_kind_settings).
"""
from uuid import UUID

from fastapi import APIRouter
from pydantic import AwareDatetime

from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_org
from .common import audit, membership
from .dates import changed_not_past, not_past
from .deals import load_deal, org_deal_grant
from .schemas import Name, Note, Patch

router = APIRouter(prefix="/api/v1/organizations/{org_id}/calendar", tags=["company calendar"])

ENTRY = """
SELECT e.id,e.kind::text AS kind,s.label AS kind_label,s.user_editable,e.title,e.description,e.starts_at,e.ends_at,
    e.all_day,e.branch_id,b.name AS branch,e.deal_id,e.event_id,e.brief_id,e.deliverable_id,e.created_by_user_id,
    u.full_name AS created_by_name,m.id AS created_by_member_id,e.created_at,e.updated_at
FROM calendar_entries e JOIN calendar_kind_settings s ON s.kind=e.kind
LEFT JOIN org_branches b ON b.id=e.branch_id LEFT JOIN users u ON u.id=e.created_by_user_id
LEFT JOIN org_members m ON m.org_id=e.org_id AND m.user_id=e.created_by_user_id"""


class EntryChanges(Patch):
    title: Name | None = None
    description: Note | None = None
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    all_day: bool | None = None
    branch_id: UUID | None = None


def entry_grant(conn, uid, org_id, key, row):
    owners = (row["created_by_member_id"],) if row["created_by_member_id"] else ()
    return org_grant(conn, uid, org_id, key, branch=row["branch_id"], owners=owners)


def visible(conn, uid, org_id, row):
    if not entry_grant(conn, uid, org_id, k.ORG_CALENDAR_ENTRIES_VIEW, row):
        return False
    if row["deal_id"]:
        deal = load_deal(conn, row["deal_id"])
        return org_deal_grant(conn, uid, deal, conditions=("own_deals", "view_only")) is not None
    return True


def present(conn, uid, org_id, row):
    row["can_edit"] = bool(row["user_editable"] and entry_grant(conn, uid, org_id, k.ORG_CALENDAR_ENTRIES_EDIT, row))
    row.pop("created_by_member_id")
    return row


def load_entry(conn, org_id, entry_id, *, lock=False):
    row = conn.execute(ENTRY + " WHERE e.id=%s AND e.party='brand' AND e.org_id=%s" + (" FOR UPDATE OF e" if lock else ""),
                       (entry_id, org_id)).fetchone()
    if row is None:
        raise missing()
    return row


def kinds(conn):
    return conn.execute("SELECT kind::text AS kind,label,user_editable FROM calendar_kind_settings ORDER BY sort_order"
                        ).fetchall()


@router.get("/kinds")
def calendar_kinds(org_id: UUID, ctx: Context):
    """Kinds of entry and what the caller may do. Listing and adding tasks live in team.py (private tasks)."""
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    return {"kinds": kinds(conn),
            "can_create": org_grant(conn, uid, org_id, k.ORG_CALENDAR_ENTRIES_CREATE, branch=member["home_branch_id"],
                                    owners=(member["id"],)) is not None,
            "can_edit": org_grant(conn, uid, org_id, k.ORG_CALENDAR_ENTRIES_EDIT, branch=member["home_branch_id"],
                                  owners=(member["id"],)) is not None}


def editable_kind(conn, kind):
    row = conn.execute("SELECT user_editable FROM calendar_kind_settings WHERE kind::text=%s", (kind,)).fetchone()
    if row is None:
        raise missing()
    if not row["user_editable"]:
        raise conflict("This kind of entry follows its deal, brief or event and cannot be edited by hand.")

@router.patch("/{entry_id}")
def edit_entry(org_id: UUID, entry_id: UUID, data: EntryChanges, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    row = load_entry(conn, org_id, entry_id, lock=True)
    if not visible(conn, uid, org_id, row) or not entry_grant(conn, uid, org_id, k.ORG_CALENDAR_ENTRIES_EDIT, row):
        raise missing()
    editable_kind(conn, row["kind"])
    changes = data.changes()
    if "branch_id" in changes and changes["branch_id"] != row["branch_id"]:
        # Moving an entry needs the right to edit in the branch it moves to as well.
        owners = (row["created_by_member_id"],) if row["created_by_member_id"] else ()
        require_org(conn, uid, org_id, k.ORG_CALENDAR_ENTRIES_EDIT, branch=changes["branch_id"], owners=owners)
        if changes["branch_id"] and not conn.execute("SELECT 1 FROM org_branches WHERE id=%s AND org_id=%s",
                                                     (changes["branch_id"], org_id)).fetchone():
            raise missing()
    for required in ("title", "starts_at", "all_day"):
        if required in changes and changes[required] is None:
            raise conflict(f"{required} cannot be empty")
    starts, ends = changes.get("starts_at", row["starts_at"]), changes.get("ends_at", row["ends_at"])
    if ends is not None and ends < starts:
        raise conflict("The entry cannot end before it starts")
    all_day = bool(changes.get("all_day", row["all_day"]))
    if "starts_at" in changes:
        changed_not_past(changes["starts_at"], row["starts_at"], "The entry cannot start in the past.", all_day=all_day)
    if changes.get("ends_at") is not None and changes["ends_at"] != row["ends_at"]:
        not_past(changes["ends_at"], "The entry cannot end in the past.", all_day=all_day)
    if changes:
        assignments = ",".join(f"{column}=%s" for column in changes)
        conn.execute(f"UPDATE calendar_entries SET {assignments},updated_at=now(),updated_by_user_id=%s WHERE id=%s",
                     (*changes.values(), uid, entry_id))
        audit(conn, uid, "calendar.entry_edited", "calendar_entry", entry_id, org_id=org_id,
              metadata={"fields": sorted(changes)})
    return present(conn, uid, org_id, load_entry(conn, org_id, entry_id))
