"""Company settings (flow v3, 10.17): general, notification routing and retention.

Which settings exist, their limits and the key that edits each live in company_setting_definitions and
notification_types (migrations 0020 and 0021). This module only validates against them.
"""
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb

from modules.rbac import keys as k
from modules.workspace.access import Context, org_grant, require_org
from modules.workspace.common import audit, consume_step_up
from modules.workspace.schemas import Input
from modules.workspace.team_admin import require_proof

from .common import setting_values

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["company settings"])


class SettingsPatch(Input):
    values: dict[str, Any]
    step_up_event_id: UUID | None = None


class NotificationRules(Input):
    rules: dict[str, bool]


def timezone_options(conn):
    return [{"value": r["name"], "label": r["name"]} for r in conn.execute(
        "SELECT name FROM pg_timezone_names WHERE name !~ '^(posix|right)/' AND name NOT LIKE 'Etc/%' ORDER BY name")]


def read_settings(conn, uid, org_id):
    values = setting_values(conn, org_id)
    zones = None
    groups = []
    for group in conn.execute("SELECT * FROM company_setting_groups ORDER BY sort_order").fetchall():
        if org_grant(conn, uid, org_id, group["view_permission"]) is None:
            continue
        items = []
        for d in conn.execute("SELECT * FROM company_setting_definitions WHERE group_key=%s ORDER BY sort_order",
                              (group["key"],)).fetchall():
            options = d["options"]
            if d["kind"] == "timezone":
                zones = zones or timezone_options(conn)
                options = zones
            items.append({"key": d["key"], "label": d["label"], "description": d["description"], "kind": d["kind"],
                          "options": options, "min": d["min_value"], "max": d["max_value"], "value": values[d["key"]],
                          "default": d["default_value"], "requires_step_up": d["requires_step_up"],
                          "editable": org_grant(conn, uid, org_id, d["edit_permission"], step_up_gap=True) is not None})
        groups.append({"key": group["key"], "label": group["label"], "description": group["description"],
                       "settings": items})
    rules = conn.execute("""
        SELECT t.type, t.label, t.routed_reason, t.can_disable, COALESCE(r.enabled, t.default_enabled) AS enabled
        FROM notification_types t LEFT JOIN org_notification_rules r ON r.org_id=%s AND r.type=t.type
        WHERE t.side='brand' ORDER BY t.sort_order
        """, (org_id,)).fetchall()
    editable = org_grant(conn, uid, org_id, k.ORG_SETTINGS_NOTIFICATIONS_EDIT) is not None
    return {"groups": groups, "notifications": {"editable": editable, "rules": rules}}


def clean_value(d, value):
    kind = d["kind"]
    bad = HTTPException(422, f"{d['label']}: enter a valid value.")
    if kind == "bool":
        if not isinstance(value, bool):
            raise bad
    elif kind == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise bad
        if (d["min_value"] is not None and value < d["min_value"]) or (d["max_value"] is not None and value > d["max_value"]):
            raise HTTPException(422, f"{d['label']}: use a number from {d['min_value']} to {d['max_value']}.")
    elif kind == "choice":
        if value not in [o["value"] for o in d["options"]]:
            raise bad
    elif kind == "text":
        if not isinstance(value, str) or len(value) > 200:
            raise bad
        value = value.strip()
    return value


@router.get("/settings")
def get_settings(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_SETTINGS_GENERAL_VIEW)
    return read_settings(conn, uid, org_id)


@router.patch("/settings")
def update_settings(org_id: UUID, data: SettingsPatch, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_SETTINGS_GENERAL_VIEW)
    if not data.values:
        raise HTTPException(422, "Nothing to change.")
    definitions = {d["key"]: d for d in conn.execute(
        "SELECT * FROM company_setting_definitions WHERE key=ANY(%s)", (list(data.values),)).fetchall()}
    unknown = [key for key in data.values if key not in definitions]
    if unknown:
        raise HTTPException(422, f"Unknown setting: {unknown[0]}.")
    needs_proof = any(d["requires_step_up"] for d in definitions.values())
    for d in definitions.values():
        require_org(conn, uid, org_id, d["edit_permission"], step_up_gap=True)
    if needs_proof:
        require_proof(data)
    cleaned = {key: clean_value(definitions[key], value) for key, value in data.values.items()}
    if "timezone" in cleaned and not conn.execute("SELECT 1 FROM pg_timezone_names WHERE name=%s",
                                                  (cleaned["timezone"],)).fetchone():
        raise HTTPException(422, "Use an IANA time zone, for example Asia/Kolkata.")
    before = setting_values(conn, org_id)
    changed = {key: value for key, value in cleaned.items() if before[key] != value}
    if changed:
        if needs_proof:
            consume_step_up(conn, uid, data.step_up_event_id, "security_change", "organization", org_id)
        for key, value in changed.items():
            conn.execute("""
                INSERT INTO company_setting_values(org_id,key,value,updated_by_user_id) VALUES (%s,%s,%s,%s)
                ON CONFLICT (org_id,key) DO UPDATE SET value=EXCLUDED.value,updated_by_user_id=EXCLUDED.updated_by_user_id,
                    updated_at=now()
                """, (org_id, key, Jsonb(value), uid))
        audit(conn, uid, "settings.updated", "organization", org_id, org_id=org_id,
              metadata={key: [before[key], value] for key, value in changed.items()})
    return read_settings(conn, uid, org_id)


@router.put("/settings/notifications")
def update_notification_rules(org_id: UUID, data: NotificationRules, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_SETTINGS_GENERAL_VIEW)
    require_org(conn, uid, org_id, k.ORG_SETTINGS_NOTIFICATIONS_EDIT)
    types = {t["type"]: t for t in conn.execute("""
        SELECT t.type, t.can_disable, COALESCE(r.enabled, t.default_enabled) AS enabled FROM notification_types t
        LEFT JOIN org_notification_rules r ON r.org_id=%s AND r.type=t.type WHERE t.side='brand'
        """, (org_id,)).fetchall()}
    for kind, enabled in data.rules.items():
        if kind not in types:
            raise HTTPException(422, f"Unknown notification type: {kind}.")
        if not enabled and not types[kind]["can_disable"]:
            raise HTTPException(422, "This notification is required for security and cannot be switched off.")
    changed = {kind: enabled for kind, enabled in data.rules.items() if types[kind]["enabled"] != enabled}
    for kind, enabled in changed.items():
        conn.execute("""
            INSERT INTO org_notification_rules(org_id,type,enabled,updated_by_user_id) VALUES (%s,%s,%s,%s)
            ON CONFLICT (org_id,type) DO UPDATE SET enabled=EXCLUDED.enabled,updated_by_user_id=EXCLUDED.updated_by_user_id,
                updated_at=now()
            """, (org_id, kind, enabled, uid))
    if changed:
        audit(conn, uid, "settings.notifications_updated", "organization", org_id, org_id=org_id, metadata=changed)
    return read_settings(conn, uid, org_id)
