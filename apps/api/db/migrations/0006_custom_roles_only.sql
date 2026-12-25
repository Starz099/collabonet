-- 0006  Zero roles: the owner is a field, every role is a custom role.
--
-- * organizations.kind (brand | agency) and organizations.owner_user_id. The owner can do
--   everything without holding a role; a new company starts with zero roles.
-- * org_roles loses system_key/rank/is_system and belongs to exactly one company.
-- * creator_roles loses presets and belongs to exactly one creator.
-- * approval_requests names the permission that may decide it, not role keys.
-- * Existing system-role and preset grants become ordinary custom roles so a live database
--   keeps its access; the owner's role is replaced by owner_user_id.

-- Views and the old owner triggers depend on columns that are about to disappear.
DROP VIEW IF EXISTS v_org_approval_queue;
DROP VIEW IF EXISTS v_org_owner_health;
DROP VIEW IF EXISTS v_org_member_permissions;
DROP TRIGGER IF EXISTS ctrg_owner_remains_roles ON org_member_roles;
DROP TRIGGER IF EXISTS ctrg_owner_remains_members ON org_members;
DROP FUNCTION IF EXISTS fn_assert_owner_remains();

-- ---------- owner and company kind -------------------------------------------------
ALTER TYPE signup_persona ADD VALUE IF NOT EXISTS 'agency';
CREATE TYPE org_kind AS ENUM ('brand', 'agency');
ALTER TABLE organizations ADD COLUMN kind org_kind NOT NULL DEFAULT 'brand';
ALTER TABLE organizations ADD COLUMN owner_user_id uuid REFERENCES users(id);

UPDATE organizations SET owner_user_id = created_by_user_id WHERE owner_user_id IS NULL;

-- Keep the person who held the system Owner role, when there is one.
UPDATE organizations o SET owner_user_id = picked.user_id
FROM (
  SELECT DISTINCT ON (mr.org_id) mr.org_id, m.user_id
  FROM org_member_roles mr
  JOIN org_roles r ON r.id = mr.role_id AND r.system_key = 'owner'
  JOIN org_members m ON m.id = mr.member_id
  WHERE mr.revoked_at IS NULL AND mr.valid_from <= now()
    AND (mr.valid_until IS NULL OR mr.valid_until > now())
  ORDER BY mr.org_id, mr.valid_from, mr.id
) picked
WHERE picked.org_id = o.id;

ALTER TABLE organizations ALTER COLUMN owner_user_id SET NOT NULL;

-- ---------- approval by permission -------------------------------------------------
ALTER TABLE approval_requests ADD COLUMN required_permission text;
-- Grants copied from the old catalog keep their historical scope behaviour (the legacy engine only
-- clamped old keys to own). New grants made through the role builder are clamped to the catalog.
ALTER TABLE org_role_permissions ADD COLUMN legacy boolean NOT NULL DEFAULT false;
UPDATE org_role_permissions SET legacy = true;
UPDATE approval_requests SET required_permission = CASE approval_type
  WHEN 'contract_send' THEN 'org.approvals.contract_send.decide'
  WHEN 'brief_publish' THEN 'org.approvals.brief_publish.decide'
  WHEN 'event_publish' THEN 'org.approvals.event_publish.decide'
  WHEN 'release_second_approval' THEN 'org.approvals.release.decide'
  WHEN 'role_change' THEN 'org.team.members.assign_role'
  WHEN 'member_invite' THEN 'org.team.staff.create'
  WHEN 'export' THEN 'org.audit.log.export'
  ELSE 'org.approvals.queue.view'
END;
ALTER TABLE approval_requests ALTER COLUMN required_permission SET NOT NULL;
ALTER TABLE approval_requests DROP COLUMN required_role_keys;

-- ---------- retire system-role objects ---------------------------------------------
-- Copy each used company system role into the company as a custom role, keep its grants,
-- then repoint assignments and invites. Owner assignments are discarded: the field replaces them.
CREATE TEMP TABLE _org_role_map ON COMMIT DROP AS
SELECT DISTINCT r.id AS old_role_id, used.org_id, gen_random_uuid() AS new_role_id
FROM org_roles r
JOIN (
  SELECT org_id, role_id FROM org_member_roles
  UNION
  SELECT org_id, role_id FROM org_member_invites
) used ON used.role_id = r.id
WHERE r.org_id IS NULL AND r.system_key IS NOT NULL AND r.system_key <> 'owner';

INSERT INTO org_roles (id, org_id, name, description, scope_rule, created_by_member_id)
SELECT m.new_role_id, m.org_id,
       CASE WHEN EXISTS (SELECT 1 FROM org_roles x WHERE x.org_id = m.org_id AND lower(x.name) = lower(r.name))
            THEN r.name || ' (migrated)' ELSE r.name END,
       r.description, r.scope_rule, NULL
FROM _org_role_map m JOIN org_roles r ON r.id = m.old_role_id;

INSERT INTO org_role_permissions (role_id, permission_id, side, scope, condition_key, requires_flag, limit_kind, legacy)
SELECT m.new_role_id, rp.permission_id, rp.side, rp.scope, rp.condition_key, rp.requires_flag, rp.limit_kind, rp.legacy
FROM _org_role_map m JOIN org_role_permissions rp ON rp.role_id = m.old_role_id;

UPDATE org_member_roles mr SET role_id = m.new_role_id
FROM _org_role_map m WHERE mr.role_id = m.old_role_id AND mr.org_id = m.org_id;
UPDATE org_member_invites i SET role_id = m.new_role_id
FROM _org_role_map m WHERE i.role_id = m.old_role_id AND i.org_id = m.org_id;
DELETE FROM org_member_roles WHERE role_id IN (SELECT id FROM org_roles WHERE org_id IS NULL);
DELETE FROM org_member_invites WHERE role_id IN (SELECT id FROM org_roles WHERE org_id IS NULL);
DELETE FROM org_roles WHERE org_id IS NULL;

-- ---------- creator presets become creator-owned custom roles -----------------------
CREATE TEMP TABLE _creator_role_map ON COMMIT DROP AS
SELECT DISTINCT r.id AS old_role_id, cm.creator_id, gen_random_uuid() AS new_role_id
FROM creator_roles r JOIN creator_managers cm ON cm.role_id = r.id
WHERE r.creator_id IS NULL;

INSERT INTO creator_roles (id, creator_id, name, description)
SELECT m.new_role_id, m.creator_id,
       CASE WHEN EXISTS (SELECT 1 FROM creator_roles x WHERE x.creator_id = m.creator_id AND lower(x.name) = lower(r.name))
            THEN r.name || ' (migrated)' ELSE r.name END,
       r.description
FROM _creator_role_map m JOIN creator_roles r ON r.id = m.old_role_id;

INSERT INTO creator_role_permissions (role_id, permission_id, is_delegable, side)
SELECT m.new_role_id, rp.permission_id, rp.is_delegable, rp.side
FROM _creator_role_map m JOIN creator_role_permissions rp ON rp.role_id = m.old_role_id;

UPDATE creator_managers cm SET role_id = m.new_role_id
FROM _creator_role_map m WHERE cm.role_id = m.old_role_id AND cm.creator_id = m.creator_id;
DELETE FROM creator_roles WHERE creator_id IS NULL;

-- ---------- drop the old role shape -------------------------------------------------
ALTER TABLE org_roles DROP COLUMN system_key CASCADE;
ALTER TABLE org_roles DROP COLUMN rank CASCADE;
ALTER TABLE org_roles DROP COLUMN is_system CASCADE;
ALTER TABLE org_roles ALTER COLUMN org_id SET NOT NULL;
ALTER TABLE org_roles ADD COLUMN branch_id uuid;
ALTER TABLE org_roles ADD CONSTRAINT org_roles_branch_fk
  FOREIGN KEY (org_id, branch_id) REFERENCES org_branches(org_id, id);

ALTER TABLE creator_roles DROP COLUMN system_key CASCADE;
ALTER TABLE creator_roles DROP COLUMN is_system CASCADE;
ALTER TABLE creator_roles ALTER COLUMN creator_id SET NOT NULL;

ALTER TABLE creator_managers DROP COLUMN preset;
ALTER TABLE creator_managers DROP COLUMN agency_name;
DROP TYPE IF EXISTS manager_preset;

-- ---------- role integrity -----------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_org_member_role_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r org_roles%ROWTYPE; m org_members%ROWTYPE;
BEGIN
  SELECT * INTO r FROM org_roles WHERE id = NEW.role_id;
  IF r.id IS NULL THEN
    RAISE EXCEPTION 'Role does not exist' USING ERRCODE = 'check_violation';
  END IF;
  IF r.org_id <> NEW.org_id THEN
    RAISE EXCEPTION 'Role % belongs to another organization', r.name USING ERRCODE = 'check_violation';
  END IF;
  IF r.archived_at IS NOT NULL AND TG_OP = 'INSERT' THEN
    RAISE EXCEPTION 'Role % is archived', r.name USING ERRCODE = 'check_violation';
  END IF;
  IF r.scope_rule = 'organization_only' AND NEW.branch_id IS NOT NULL THEN
    RAISE EXCEPTION 'Role % is organization-wide and cannot be tied to a branch', r.name USING ERRCODE = 'check_violation';
  ELSIF r.scope_rule = 'branch_only' AND NEW.branch_id IS NULL THEN
    RAISE EXCEPTION 'Role % must be assigned to a branch', r.name USING ERRCODE = 'check_violation';
  END IF;
  SELECT * INTO m FROM org_members WHERE id = NEW.member_id AND org_id = NEW.org_id;
  IF m.id IS NULL THEN
    RAISE EXCEPTION 'Member does not belong to this organization' USING ERRCODE = 'check_violation';
  END IF;
  IF TG_OP = 'INSERT' AND m.status = 'removed' THEN
    RAISE EXCEPTION 'Cannot assign a role to a removed member' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION fn_creator_manager_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c creators%ROWTYPE; r creator_roles%ROWTYPE;
BEGIN
  SELECT * INTO c FROM creators WHERE id = NEW.creator_id;
  IF NEW.manager_user_id IS NOT NULL AND NEW.manager_user_id = c.owner_user_id THEN
    RAISE EXCEPTION 'A creator cannot be their own manager' USING ERRCODE = 'check_violation';
  END IF;
  SELECT * INTO r FROM creator_roles WHERE id = NEW.role_id;
  IF r.id IS NULL OR r.creator_id <> NEW.creator_id THEN
    RAISE EXCEPTION 'Role belongs to another creator' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

-- The owner is a field. They must keep an active membership, and the membership cannot be
-- suspended, removed or reassigned to another user except by transferring ownership.
CREATE OR REPLACE FUNCTION fn_org_owner_membership() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status = 'active' AND NOT EXISTS (
    SELECT 1 FROM org_members m WHERE m.org_id = NEW.id AND m.user_id = NEW.owner_user_id AND m.status = 'active'
  ) THEN
    RAISE EXCEPTION 'The company owner must be an active member' USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER ctrg_owner_membership
  AFTER INSERT OR UPDATE OF owner_user_id ON organizations
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION fn_org_owner_membership();

CREATE OR REPLACE FUNCTION fn_org_member_owner_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_owner uuid;
BEGIN
  SELECT owner_user_id INTO v_owner FROM organizations WHERE id = OLD.org_id AND status = 'active';
  IF v_owner IS NULL OR OLD.user_id <> v_owner THEN
    RETURN COALESCE(NEW, OLD);
  END IF;
  IF TG_OP = 'DELETE' OR NEW.user_id <> OLD.user_id OR NEW.status <> 'active' THEN
    RAISE EXCEPTION 'Transfer ownership before removing or suspending the owner' USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_org_members_owner_guard BEFORE UPDATE OF user_id, status OR DELETE ON org_members
  FOR EACH ROW EXECUTE FUNCTION fn_org_member_owner_guard();

-- ---------- read models --------------------------------------------------------------
CREATE VIEW v_org_approval_queue AS
SELECT a.org_id, a.branch_id, 'approval'::text AS queue_kind, a.id AS item_id, a.approval_type::text AS item_type,
       a.requested_by_member_id, a.amount, a.currency, a.required_permission, a.created_at, a.expires_at
  FROM approval_requests a WHERE a.status = 'pending'
UNION ALL
SELECT h.org_id, NULL, 'handoff', h.id, h.kind::text, h.requested_by_member_id, NULL, NULL,
       'org.outreach.handoff.escalate_decide'::text, h.created_at, h.due_at
  FROM outreach_handoff_requests h WHERE h.status IN ('pending','escalated');

CREATE VIEW v_org_owner_health AS
SELECT o.id AS org_id,
       count(DISTINCT m.id) FILTER (WHERE m.status = 'active') AS active_members,
       o.owner_user_id,
       om.id AS owner_member_id,
       (om.status = 'active') AS owner_active,
       (om.id IS NULL OR om.status <> 'active') AS needs_owner_recovery
  FROM organizations o
  LEFT JOIN org_members m ON m.org_id = o.id
  LEFT JOIN org_members om ON om.org_id = o.id AND om.user_id = o.owner_user_id
 WHERE o.status = 'active'
 GROUP BY o.id, o.owner_user_id, om.id, om.status;

CREATE VIEW v_org_member_permissions AS
SELECT m.org_id, m.id AS member_id, m.user_id, mr.branch_id AS role_branch_id, r.id AS role_id, r.name AS role_name,
       p.key AS permission_key, rp.scope, rp.condition_key, rp.requires_flag, rp.limit_kind, p.requires_step_up,
       rp.legacy
  FROM org_members m
  JOIN org_member_roles mr ON mr.member_id = m.id AND mr.revoked_at IS NULL
       AND mr.valid_from <= now() AND (mr.valid_until IS NULL OR mr.valid_until > now())
  JOIN org_roles r ON r.id = mr.role_id AND r.archived_at IS NULL
  JOIN org_role_permissions rp ON rp.role_id = r.id
  JOIN permissions p ON p.id = rp.permission_id
 WHERE m.status = 'active';