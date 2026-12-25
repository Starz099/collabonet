-- 0007  Staff accounts, branch administration and expiring access (Phase 5).
--
-- * users gains account_kind, username, contact_email and managed_by_org_id. email becomes
--   optional because a company staff account signs in by username, not email.
--   No password columns are added here: staff password sign-in is a later step.
-- * A staff account can never own a company (the company controls the account).
-- * branch_budgets can be archived instead of deleted, so history stays.
-- * fn_end_expired_access() ends role assignments, overrides, manager access and approved
--   access requests whose end date has passed. The scheduled job calls it.

-- ---------- staff identity ------------------------------------------------------------
ALTER TABLE users ALTER COLUMN email DROP NOT NULL;
ALTER TABLE users
  ADD COLUMN account_kind text NOT NULL DEFAULT 'self_serve'
    CHECK (account_kind IN ('self_serve', 'company_staff')),
  ADD COLUMN username citext UNIQUE
    CHECK (username IS NULL OR username ~ '^[a-z0-9._-]{3,40}$'),
  ADD COLUMN contact_email citext
    CHECK (contact_email IS NULL OR contact_email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
  ADD COLUMN managed_by_org_id uuid REFERENCES organizations(id);

ALTER TABLE users ADD CONSTRAINT users_identity CHECK (
  (account_kind = 'self_serve' AND email IS NOT NULL AND managed_by_org_id IS NULL) OR
  (account_kind = 'company_staff' AND username IS NOT NULL AND contact_email IS NOT NULL
     AND managed_by_org_id IS NOT NULL));
CREATE INDEX idx_users_managed_by ON users(managed_by_org_id) WHERE managed_by_org_id IS NOT NULL;

-- A staff account belongs to exactly one company and cannot own any company.
CREATE FUNCTION fn_reject_staff_owner() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.owner_user_id IS NOT NULL AND EXISTS (
       SELECT 1 FROM users WHERE id = NEW.owner_user_id AND account_kind = 'company_staff') THEN
    RAISE EXCEPTION 'A company staff account cannot own a company' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER ctrg_reject_staff_owner BEFORE INSERT OR UPDATE OF owner_user_id ON organizations
  FOR EACH ROW EXECUTE FUNCTION fn_reject_staff_owner();

-- A staff account can only be a member of the company that manages it.
CREATE FUNCTION fn_staff_single_company() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM users WHERE id = NEW.user_id AND account_kind = 'company_staff'
               AND managed_by_org_id IS DISTINCT FROM NEW.org_id) THEN
    RAISE EXCEPTION 'A staff account can only join the company that manages it' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER ctrg_staff_single_company BEFORE INSERT OR UPDATE OF user_id, org_id ON org_members
  FOR EACH ROW EXECUTE FUNCTION fn_staff_single_company();

-- ---------- branches and budgets -------------------------------------------------------
ALTER TABLE org_branches ADD COLUMN archived_at timestamptz;
ALTER TABLE org_branches ADD CONSTRAINT org_branches_archived
  CHECK ((status = 'archived') = (archived_at IS NOT NULL));

ALTER TABLE branch_budgets
  ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN archived_at timestamptz;
CREATE INDEX idx_branch_budgets_live ON branch_budgets(org_id, branch_id) WHERE archived_at IS NULL;

-- ---------- per-person overrides --------------------------------------------------------
ALTER TABLE org_member_permission_overrides
  ADD COLUMN revoked_at timestamptz,
  ADD COLUMN reason text;
CREATE INDEX idx_overrides_live ON org_member_permission_overrides(member_id) WHERE revoked_at IS NULL;

-- Creator side: per-deal and per-item overrides end instead of being deleted, and a manager's
-- whole access can carry an end date.
ALTER TABLE creator_manager_overrides
  ADD COLUMN revoked_at timestamptz,
  ADD COLUMN granted_by_user_id uuid REFERENCES users(id);
ALTER TABLE creator_managers ADD COLUMN access_ends_at timestamptz;

-- ---------- scheduled job ---------------------------------------------------------------
-- Returns one row per kind with the number of rows ended. Safe to run as often as needed.
CREATE FUNCTION fn_end_expired_access()
RETURNS TABLE(kind text, ended integer) LANGUAGE plpgsql AS $$
DECLARE n integer;
BEGIN
  UPDATE org_member_roles SET revoked_at = now()
   WHERE revoked_at IS NULL AND valid_until IS NOT NULL AND valid_until <= now();
  GET DIAGNOSTICS n = ROW_COUNT; kind := 'org_role_assignment'; ended := n; RETURN NEXT;

  UPDATE org_member_permission_overrides SET revoked_at = now()
   WHERE revoked_at IS NULL AND valid_until IS NOT NULL AND valid_until <= now();
  GET DIAGNOSTICS n = ROW_COUNT; kind := 'org_override'; ended := n; RETURN NEXT;

  UPDATE access_requests SET status = 'expired'
   WHERE status = 'approved' AND valid_until IS NOT NULL AND valid_until <= now();
  GET DIAGNOSTICS n = ROW_COUNT; kind := 'access_request'; ended := n; RETURN NEXT;

  UPDATE creator_manager_overrides SET revoked_at = now()
   WHERE revoked_at IS NULL AND valid_until IS NOT NULL AND valid_until <= now();
  GET DIAGNOSTICS n = ROW_COUNT; kind := 'creator_override'; ended := n; RETURN NEXT;

  UPDATE creator_managers SET status = 'revoked', revoked_at = now(), revoked_reason = 'Access end date reached'
   WHERE revoked_at IS NULL AND access_ends_at IS NOT NULL AND access_ends_at <= now();
  GET DIAGNOSTICS n = ROW_COUNT; kind := 'creator_manager'; ended := n; RETURN NEXT;
END $$;
