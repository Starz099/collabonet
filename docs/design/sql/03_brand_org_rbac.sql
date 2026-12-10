-- =====================================================================
-- 03  Brand organization, branches, customizable RBAC, limits, approvals
-- Covers: sections 3, 4, 6 (B1-B9, X2, X3, X5), principles 8, 10, 12
-- Rule: deals belong to the ORGANIZATION, never to one employee.
-- =====================================================================

-- ---------- permission catalog (shared by brand and creator sides) -----
CREATE TABLE permissions (
  id                 integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  key                text NOT NULL UNIQUE,              -- e.g. 'brand.contracts.sign', 'creator.payout.change'
  side               perm_side NOT NULL,
  category           text NOT NULL,
  description        text NOT NULL,
  -- Creator side: FALSE = creator-only, never grantable to a manager (section 6 C7 and
  -- "never visible to a manager"). Brand side: not used (TRUE).
  is_delegable       boolean NOT NULL DEFAULT true,
  requires_step_up   boolean NOT NULL DEFAULT false,    -- 2FA/biometric needed (principle 13, B5)
  UNIQUE (id, side),
  UNIQUE (id, is_delegable),
  CHECK (side = 'creator' OR is_delegable)
);
COMMENT ON TABLE permissions IS 'Catalog of every server-checked action. Anything not granted is denied (X2).';

-- ---------- organization ----------------------------------------------
CREATE TABLE organizations (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name                text NOT NULL,
  legal_name          text,
  slug                citext NOT NULL UNIQUE,
  base_currency       currency_code NOT NULL DEFAULT 'INR',
  status              org_status NOT NULL DEFAULT 'active',
  verification_status verification_status NOT NULL DEFAULT 'not_started',
  -- Company Portfolio (public profile, section 18)
  tagline             text,
  description         text,
  industry            text,
  company_size        text,
  founded_year        smallint CHECK (founded_year IS NULL OR founded_year BETWEEN 1800 AND 2200),
  website_url         text,
  hq_country          char(2),
  logo_file_id        uuid REFERENCES files(id),
  cover_file_id       uuid REFERENCES files(id),
  created_by_user_id  uuid NOT NULL REFERENCES users(id),
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  closed_at           timestamptz
);

CREATE TABLE org_branches (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id        uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  name          text NOT NULL,
  city          text,
  country       char(2),
  timezone      text NOT NULL DEFAULT 'UTC',
  status        branch_status NOT NULL DEFAULT 'active',
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  UNIQUE (org_id, id),
  UNIQUE (org_id, name)
);

-- Defaults the Brand Manager can tune ("All times and limits above are defaults", section 5)
CREATE TABLE org_settings (
  org_id                       uuid PRIMARY KEY REFERENCES organizations(id) ON DELETE CASCADE,
  claim_lock_minutes           integer NOT NULL DEFAULT 30  CHECK (claim_lock_minutes > 0),
  handoff_escalation_hours     integer NOT NULL DEFAULT 24  CHECK (handoff_escalation_hours > 0),
  owner_inactive_days          integer NOT NULL DEFAULT 7   CHECK (owner_inactive_days > 0),
  owner_inactive_warning_days  integer NOT NULL DEFAULT 5,
  decline_cooldown_days        integer NOT NULL DEFAULT 30  CHECK (decline_cooldown_days >= 0),
  preferred_contact_days       integer NOT NULL DEFAULT 90  CHECK (preferred_contact_days >= 0),
  -- X5: a solo brand is not forced through approvals. Owners switch this on when ready.
  approvals_enabled            boolean NOT NULL DEFAULT false,
  require_2fa_privileged       boolean NOT NULL DEFAULT true,
  roster_export_daily_limit    integer NOT NULL DEFAULT 3 CHECK (roster_export_daily_limit >= 0),
  review_window_days           integer NOT NULL DEFAULT 14 CHECK (review_window_days > 0),
  updated_at                   timestamptz NOT NULL DEFAULT now(),
  CHECK (owner_inactive_warning_days < owner_inactive_days)
);

-- ---------- members, roles -------------------------------------------
CREATE TABLE org_members (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id              uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  user_id             uuid NOT NULL REFERENCES users(id),
  status              org_member_status NOT NULL DEFAULT 'invited',
  job_title           text,
  work_email          citext,                         -- B8: work-email verification
  work_email_verified_at timestamptz,
  home_branch_id      uuid,
  invited_by_member_id uuid,
  joined_at           timestamptz,
  last_active_at      timestamptz,                    -- feeds "owner inactive for 7 days"
  suspended_at        timestamptz,
  removed_at          timestamptz,
  removal_reason      text,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  UNIQUE (org_id, id),
  UNIQUE (org_id, user_id),                           -- named seats: one seat per person per org (B8)
  FOREIGN KEY (org_id, home_branch_id) REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, invited_by_member_id) REFERENCES org_members(org_id, id),
  CHECK (status <> 'active' OR joined_at IS NOT NULL),
  CHECK (status <> 'suspended' OR suspended_at IS NOT NULL),
  CHECK (status <> 'removed' OR removed_at IS NOT NULL)
);
CREATE INDEX idx_org_members_user ON org_members(user_id);

-- System roles have org_id NULL (seeded once). Custom roles belong to one org (principle 12).
CREATE TABLE org_roles (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id         uuid REFERENCES organizations(id) ON DELETE CASCADE,
  system_key     text CHECK (system_key IN ('owner','brand_manager','branch_manager','marketing','finance','viewer')),
  name           text NOT NULL,
  description    text,
  scope_rule     role_scope_rule NOT NULL,
  -- Hierarchy used for "nobody grants above their own role" (B5). Custom roles pick a rank
  -- when created, and the creator of the role cannot choose one above their own.
  rank           smallint NOT NULL CHECK (rank BETWEEN 0 AND 100),
  is_system      boolean NOT NULL DEFAULT false,
  created_by_member_id uuid,
  created_at     timestamptz NOT NULL DEFAULT now(),
  archived_at    timestamptz,
  UNIQUE (org_id, id),
  CHECK ((org_id IS NULL) = is_system),
  CHECK (is_system = (system_key IS NOT NULL)),
  FOREIGN KEY (org_id, created_by_member_id) REFERENCES org_members(org_id, id)
);
CREATE UNIQUE INDEX uq_org_roles_system_key ON org_roles(system_key) WHERE system_key IS NOT NULL;
CREATE UNIQUE INDEX uq_org_roles_custom_name ON org_roles(org_id, lower(name)) WHERE org_id IS NOT NULL;

CREATE TABLE org_role_permissions (
  role_id        uuid NOT NULL REFERENCES org_roles(id) ON DELETE CASCADE,
  permission_id  integer NOT NULL,
  side           perm_side NOT NULL DEFAULT 'brand' CHECK (side = 'brand'),
  scope          grant_scope NOT NULL DEFAULT 'organization',   -- organization | branch | own (engagement/deal/brief)
  -- 🟡 conditional cells of the permission matrix:
  condition_key  text,        -- 'own_briefs','own_deals','own_engagements','within_brief_budget_cap','request_then_confirm','payments_only','summary_only','logged_rate_limited'
  requires_flag  member_flag, -- 'authorized_signatory' (signing), 'funder' (protected hold)
  limit_kind     limit_kind,  -- 'approval' | 'signing' | 'release' | 'budget': amount above the person's limit needs a 2nd person
  PRIMARY KEY (role_id, permission_id),
  FOREIGN KEY (permission_id, side) REFERENCES permissions(id, side)
);

CREATE TABLE org_member_roles (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id         uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  member_id      uuid NOT NULL,
  role_id        uuid NOT NULL REFERENCES org_roles(id),
  branch_id      uuid,        -- NULL = org-wide; a person can hold different roles in different branches
  granted_by_member_id uuid,
  step_up_event_id uuid REFERENCES step_up_events(id),   -- role changes need 2FA (B5)
  valid_from     timestamptz NOT NULL DEFAULT now(),
  valid_until    timestamptz,                             -- time-boxed elevated access (B5)
  revoked_at     timestamptz,
  created_at     timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, member_id)  REFERENCES org_members(org_id, id) ON DELETE CASCADE,
  FOREIGN KEY (org_id, branch_id)  REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, granted_by_member_id) REFERENCES org_members(org_id, id),
  CHECK (valid_until IS NULL OR valid_until > valid_from)
);
CREATE UNIQUE INDEX uq_member_role_active
  ON org_member_roles(member_id, role_id, COALESCE(branch_id, '00000000-0000-0000-0000-000000000000'::uuid))
  WHERE revoked_at IS NULL;
CREATE INDEX idx_member_roles_member ON org_member_roles(member_id) WHERE revoked_at IS NULL;

-- Per-person flags and limits (section 3 "Permission flags and limits"). One row per member.
-- NULL limit = unlimited (Owners). 0 = no authority. Amounts are in organizations.base_currency.
CREATE TABLE org_member_authority (
  member_id               uuid PRIMARY KEY,
  org_id                  uuid NOT NULL,
  is_authorized_signatory boolean NOT NULL DEFAULT false,
  is_funder               boolean NOT NULL DEFAULT false,
  approval_limit          money_amount DEFAULT 0,    -- max contract value a drafter may send without internal approval
  signing_limit           money_amount DEFAULT 0,    -- above it a second signatory is required
  release_limit           money_amount DEFAULT 0,    -- above it a second approver releases
  spend_limit             money_amount DEFAULT 0,    -- max budget the person may approve inside the branch budget
  updated_by_member_id    uuid,
  updated_at              timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, member_id) REFERENCES org_members(org_id, id) ON DELETE CASCADE,
  FOREIGN KEY (org_id, updated_by_member_id) REFERENCES org_members(org_id, id)
);

-- Per-person exceptions on top of role grants (still deny-by-default).
CREATE TABLE org_member_permission_overrides (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id         uuid NOT NULL,
  member_id      uuid NOT NULL,
  permission_id  integer NOT NULL,
  side           perm_side NOT NULL DEFAULT 'brand' CHECK (side = 'brand'),
  effect         grant_effect NOT NULL,
  branch_id      uuid,
  scope          grant_scope NOT NULL DEFAULT 'organization',
  granted_by_member_id uuid,
  valid_until    timestamptz,
  created_at     timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, member_id) REFERENCES org_members(org_id, id) ON DELETE CASCADE,
  FOREIGN KEY (org_id, branch_id) REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, granted_by_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (permission_id, side) REFERENCES permissions(id, side)
);

CREATE TABLE org_member_invites (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id               uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  email                citext NOT NULL,
  role_id              uuid NOT NULL REFERENCES org_roles(id),
  branch_id            uuid,
  invited_by_member_id uuid NOT NULL,
  token_hash           bytea NOT NULL UNIQUE,
  status               invite_status NOT NULL DEFAULT 'pending',
  expires_at           timestamptz NOT NULL,
  accepted_by_user_id  uuid REFERENCES users(id),
  accepted_at          timestamptz,
  created_at           timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, branch_id) REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, invited_by_member_id) REFERENCES org_members(org_id, id)
);
CREATE UNIQUE INDEX uq_org_invite_pending ON org_member_invites(org_id, email, role_id, COALESCE(branch_id,'00000000-0000-0000-0000-000000000000'::uuid)) WHERE status = 'pending';

-- ---------- budgets -----------------------------------------------------
CREATE TABLE branch_budgets (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id               uuid NOT NULL,
  branch_id            uuid,                         -- NULL = org-wide budget
  period_start         date NOT NULL,
  period_end           date NOT NULL,
  amount               money_amount NOT NULL,
  currency             currency_code NOT NULL,
  assigned_by_member_id uuid,
  created_at           timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, branch_id) REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, assigned_by_member_id) REFERENCES org_members(org_id, id),
  CHECK (period_end >= period_start)
);

-- ---------- approvals queue (nav item "Approvals") --------------------
-- Spend, publish, signing, release requests. Handoff requests live in outreach_handoff_requests
-- and are unioned into the queue by view v_org_approval_queue.
CREATE TABLE approval_requests (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id                uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  branch_id             uuid,
  approval_type         approval_type NOT NULL,
  subject_type          text NOT NULL,                -- 'brief','event','contract_version','payment_release','org_member_role',...
  subject_id            uuid NOT NULL,
  requested_by_member_id uuid NOT NULL,
  amount                money_amount,
  currency              currency_code,
  reason                text,                         -- e.g. 'exceeds drafter approval limit'
  required_role_keys    text[] NOT NULL DEFAULT '{}', -- who may decide, e.g. {branch_manager,brand_manager}
  status                approval_status NOT NULL DEFAULT 'pending',
  decided_by_member_id  uuid,
  decided_at            timestamptz,
  decision_note         text,
  expires_at            timestamptz,
  created_at            timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, branch_id) REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, requested_by_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, decided_by_member_id)   REFERENCES org_members(org_id, id),
  CHECK (amount IS NULL OR currency IS NOT NULL),
  CHECK (decided_by_member_id IS DISTINCT FROM requested_by_member_id),      -- nobody approves their own request (principle 10)
  CHECK (status = 'pending' OR status = 'cancelled' OR status = 'expired' OR (decided_by_member_id IS NOT NULL AND decided_at IS NOT NULL))
);
CREATE INDEX idx_approvals_queue ON approval_requests(org_id, branch_id, status, created_at);
CREATE INDEX idx_approvals_subject ON approval_requests(subject_type, subject_id);

-- ---------- reassignment queue (B6 offboarding) -----------------------
CREATE TABLE reassignment_queue (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id             uuid NOT NULL,
  branch_id          uuid,
  subject_type       text NOT NULL,        -- 'outreach_claim','deal','brief','event','chat_thread'
  subject_id         uuid NOT NULL,
  from_member_id     uuid NOT NULL,
  reason             reassignment_reason NOT NULL,
  status             reassignment_status NOT NULL DEFAULT 'queued',
  assigned_to_member_id uuid,
  assigned_by_member_id uuid,
  created_at         timestamptz NOT NULL DEFAULT now(),
  resolved_at        timestamptz,
  FOREIGN KEY (org_id, branch_id) REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, from_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, assigned_to_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, assigned_by_member_id) REFERENCES org_members(org_id, id)
);
CREATE INDEX idx_reassign_open ON reassignment_queue(org_id, branch_id) WHERE status = 'queued';

-- ---------- company portfolio / payment methods ------------------------
CREATE TABLE org_portfolio_sections (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id        uuid NOT NULL,
  branch_id     uuid,                      -- Branch Managers edit only their own branch section
  kind          text NOT NULL,             -- 'about','past_campaigns','case_study','awards','what_we_look_for',...
  title         text NOT NULL,
  body          text,
  sort_order    integer NOT NULL DEFAULT 0,
  is_published  boolean NOT NULL DEFAULT true,
  updated_by_member_id uuid,
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, branch_id) REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, updated_by_member_id) REFERENCES org_members(org_id, id)
);
CREATE TABLE org_portfolio_media (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  section_id   uuid NOT NULL REFERENCES org_portfolio_sections(id) ON DELETE CASCADE,
  file_id      uuid NOT NULL REFERENCES files(id),
  caption      text,
  sort_order   integer NOT NULL DEFAULT 0
);

CREATE TABLE org_payment_methods (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id        uuid NOT NULL,
  branch_id     uuid,
  provider      text NOT NULL,
  provider_ref  text NOT NULL,             -- token from the payment provider, never card numbers
  label         text,
  last4         char(4),
  is_default    boolean NOT NULL DEFAULT false,
  created_by_member_id uuid,
  disabled_at   timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, branch_id) REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, created_by_member_id) REFERENCES org_members(org_id, id),
  UNIQUE (org_id, id)
);
CREATE UNIQUE INDEX uq_org_default_payment_method ON org_payment_methods(org_id) WHERE is_default AND disabled_at IS NULL;
