-- =====================================================================
-- 04  Creator: Media Kit, rates, payout, managers (delegates), creator RBAC
-- Covers: sections 3 (creator side), 4 (creator matrix), 6 (C1-C7), principles 11, 12
-- The creator OWNS identity, payout, security and dispute decisions.
-- =====================================================================

CREATE TABLE genres (
  id        integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  slug      citext NOT NULL UNIQUE,
  name      text NOT NULL
);

CREATE TABLE creators (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_user_id       uuid NOT NULL UNIQUE REFERENCES users(id),   -- the person whose name, audience and money this is
  display_name        text NOT NULL,
  handle              citext NOT NULL UNIQUE,
  bio                 text,
  headline            text,
  avatar_file_id      uuid REFERENCES files(id),
  cover_file_id       uuid REFERENCES files(id),
  city                text,
  country             char(2),
  languages           text[] NOT NULL DEFAULT '{}',
  status              creator_status NOT NULL DEFAULT 'active',
  verification_status verification_status NOT NULL DEFAULT 'not_started',
  is_discoverable     boolean NOT NULL DEFAULT true,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_creators_name_trgm ON creators USING gin (display_name gin_trgm_ops);
CREATE INDEX idx_creators_discover ON creators(country) WHERE is_discoverable AND status = 'active';

ALTER TABLE user_sessions
  ADD CONSTRAINT user_sessions_creator_fk FOREIGN KEY (acting_as_creator_id) REFERENCES creators(id),
  ADD CONSTRAINT user_sessions_org_fk     FOREIGN KEY (acting_as_org_id)     REFERENCES organizations(id),
  ADD CONSTRAINT user_sessions_branch_fk  FOREIGN KEY (acting_branch_id)     REFERENCES org_branches(id),
  ADD CONSTRAINT user_sessions_one_context CHECK (acting_as_creator_id IS NULL OR acting_as_org_id IS NULL);

CREATE TABLE creator_genres (
  creator_id  uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  genre_id    integer NOT NULL REFERENCES genres(id),
  PRIMARY KEY (creator_id, genre_id)
);

CREATE TABLE creator_platforms (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  creator_id       uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  platform         social_platform NOT NULL,
  handle           text NOT NULL,
  profile_url      text,
  follower_count   integer CHECK (follower_count IS NULL OR follower_count >= 0),
  avg_views        integer CHECK (avg_views IS NULL OR avg_views >= 0),
  engagement_rate  percentage,
  is_verified      boolean NOT NULL DEFAULT false,
  last_synced_at   timestamptz,
  created_at       timestamptz NOT NULL DEFAULT now(),
  UNIQUE (creator_id, platform, handle)
);
CREATE INDEX idx_creator_platforms_search ON creator_platforms(platform, follower_count DESC);

CREATE TABLE creator_audience_breakdown (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  platform_id  uuid NOT NULL REFERENCES creator_platforms(id) ON DELETE CASCADE,
  dimension    text NOT NULL CHECK (dimension IN ('age','gender','country','city','interest')),
  bucket       text NOT NULL,
  share        percentage NOT NULL,
  UNIQUE (platform_id, dimension, bucket)
);

CREATE TABLE creator_portfolio_items (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  creator_id  uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  title       text NOT NULL,
  description text,
  platform    social_platform,
  brand_name  text,
  external_url text,
  file_id     uuid REFERENCES files(id),
  sort_order  integer NOT NULL DEFAULT 0,
  created_at  timestamptz NOT NULL DEFAULT now(),
  CHECK (external_url IS NOT NULL OR file_id IS NOT NULL)
);

-- Public rate card. Only the creator edits it; a manager can only suggest (matrix).
CREATE TABLE creator_rates (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  creator_id       uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  platform         social_platform,
  deliverable_type text NOT NULL,                  -- 'reel','video','story','post','event_appearance',...
  amount           money_amount NOT NULL,
  currency         currency_code NOT NULL,
  is_public        boolean NOT NULL DEFAULT true,
  notes            text,
  updated_at       timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_creator_rate_platform ON creator_rates(creator_id, platform, deliverable_type, currency) WHERE platform IS NOT NULL;
CREATE UNIQUE INDEX uq_creator_rate_any ON creator_rates(creator_id, deliverable_type, currency) WHERE platform IS NULL;

-- Never visible to a manager, never delegable (section 3). Kept in its own table
-- so no manager-scoped query or role can ever touch it by accident.
CREATE TABLE creator_private_settings (
  creator_id          uuid PRIMARY KEY REFERENCES creators(id) ON DELETE CASCADE,
  min_rate_floor      money_amount,
  min_rate_currency   currency_code,
  private_notes       text,
  routing_mode        routing_mode NOT NULL DEFAULT 'either',   -- "Manager first" or "Either of us" (section 12, C4)
  updated_at          timestamptz NOT NULL DEFAULT now(),
  CHECK (min_rate_floor IS NULL OR min_rate_currency IS NOT NULL)
);

CREATE TABLE creator_tax_details (
  creator_id     uuid PRIMARY KEY REFERENCES creators(id) ON DELETE CASCADE,
  legal_name     text,
  tax_country    char(2),
  tax_id_encrypted bytea,                          -- encrypted by the app (KMS)
  tax_form       text,
  updated_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE creator_payout_accounts (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  creator_id           uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  provider             text NOT NULL,
  provider_ref         text NOT NULL,                  -- token from payout provider, not raw bank details
  holder_name          text NOT NULL,
  account_mask         text,
  country              char(2),
  currency             currency_code,
  status               payout_status NOT NULL DEFAULT 'pending_verification',
  is_primary           boolean NOT NULL DEFAULT false,
  -- Payee may be someone else only if the creator explicitly names them (section 13 "Parties and authority")
  is_third_party       boolean NOT NULL DEFAULT false,
  third_party_named_by_creator_at timestamptz,
  -- C2: 48 hour cooling-off after any change, plus alert
  created_by_user_id   uuid NOT NULL REFERENCES users(id),
  step_up_event_id     uuid REFERENCES step_up_events(id),
  created_at           timestamptz NOT NULL DEFAULT now(),
  usable_from          timestamptz NOT NULL DEFAULT (now() + interval '48 hours'),
  disabled_at          timestamptz,
  UNIQUE (creator_id, id),
  CHECK (NOT is_third_party OR third_party_named_by_creator_at IS NOT NULL),
  CHECK (usable_from >= created_at + interval '48 hours'),
  CHECK (NOT is_primary OR NOT is_third_party)
);
CREATE UNIQUE INDEX uq_creator_primary_payout ON creator_payout_accounts(creator_id) WHERE is_primary AND disabled_at IS NULL;

-- ---------- creator RBAC: presets + custom roles for managers ----------
-- System roles: scheduler, negotiator, operator. Creators may add custom roles (principle 12).
CREATE TABLE creator_roles (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  creator_id   uuid REFERENCES creators(id) ON DELETE CASCADE,   -- NULL = system preset
  system_key   text CHECK (system_key IN ('scheduler','negotiator','operator')),
  name         text NOT NULL,
  description  text,
  is_system    boolean NOT NULL DEFAULT false,
  created_at   timestamptz NOT NULL DEFAULT now(),
  archived_at  timestamptz,
  UNIQUE (creator_id, id),
  CHECK ((creator_id IS NULL) = is_system),
  CHECK (is_system = (system_key IS NOT NULL))
);
CREATE UNIQUE INDEX uq_creator_roles_system_key ON creator_roles(system_key) WHERE system_key IS NOT NULL;
CREATE UNIQUE INDEX uq_creator_roles_custom_name ON creator_roles(creator_id, lower(name)) WHERE creator_id IS NOT NULL;

-- A creator-only permission (is_delegable = false) can never be granted to a role:
-- the composite FK below only accepts rows with is_delegable = true.
CREATE TABLE creator_role_permissions (
  role_id        uuid NOT NULL REFERENCES creator_roles(id) ON DELETE CASCADE,
  permission_id  integer NOT NULL,
  is_delegable   boolean NOT NULL DEFAULT true CHECK (is_delegable),
  side           perm_side NOT NULL DEFAULT 'creator' CHECK (side = 'creator'),
  PRIMARY KEY (role_id, permission_id),
  FOREIGN KEY (permission_id, is_delegable) REFERENCES permissions(id, is_delegable),
  FOREIGN KEY (permission_id, side) REFERENCES permissions(id, side)
);

CREATE TABLE creator_managers (
  id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  creator_id              uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  manager_user_id         uuid REFERENCES users(id),          -- NULL until the invite is accepted
  invited_email           citext NOT NULL,
  invite_token_hash       bytea UNIQUE,
  status                  manager_status NOT NULL DEFAULT 'invited',
  role_id                 uuid NOT NULL REFERENCES creator_roles(id),
  preset                  manager_preset NOT NULL DEFAULT 'scheduler',
  agency_name             text,
  -- Optional toggles that are not plain permissions
  delegated_signing_enabled boolean NOT NULL DEFAULT false,   -- OFF by default (C2)
  delegated_signing_cap     money_amount,
  delegated_signing_currency currency_code,
  ask_me_first            boolean NOT NULL DEFAULT false,     -- binding manager actions wait for the creator
  invited_by_user_id      uuid NOT NULL REFERENCES users(id),
  invited_at              timestamptz NOT NULL DEFAULT now(),
  invite_expires_at       timestamptz,
  accepted_at             timestamptz,
  verified_at             timestamptz,                         -- managers are verified individuals (C1)
  revoked_at              timestamptz,
  revoked_reason          text,
  UNIQUE (creator_id, id),
  CHECK (NOT delegated_signing_enabled OR (delegated_signing_cap IS NOT NULL AND delegated_signing_currency IS NOT NULL)),
  CHECK (status <> 'active' OR (manager_user_id IS NOT NULL AND verified_at IS NOT NULL AND accepted_at IS NOT NULL)),
  CHECK (status <> 'revoked' OR revoked_at IS NOT NULL),
  CHECK (manager_user_id IS NULL OR status <> 'invited')
);
CREATE UNIQUE INDEX uq_creator_manager_live ON creator_managers(creator_id, manager_user_id)
  WHERE manager_user_id IS NOT NULL AND revoked_at IS NULL;
CREATE UNIQUE INDEX uq_creator_manager_invite_live ON creator_managers(creator_id, invited_email)
  WHERE revoked_at IS NULL;
CREATE INDEX idx_creator_managers_user ON creator_managers(manager_user_id) WHERE revoked_at IS NULL;

-- Per-item and per-deal adjustments on top of the preset (section 3 "Manager scope presets"),
-- and the optional toggles: payment amounts, earnings history, dispute details.
CREATE TABLE creator_manager_overrides (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  creator_id     uuid NOT NULL,
  manager_id     uuid NOT NULL,
  permission_id  integer NOT NULL,
  is_delegable   boolean NOT NULL DEFAULT true CHECK (is_delegable),
  effect         grant_effect NOT NULL,
  deal_id        uuid,                             -- FK added in deals module. NULL = all deals
  item_key       text,                             -- optional single item e.g. 'invite:<uuid>'
  cap_amount     money_amount,
  valid_until    timestamptz,
  created_at     timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (creator_id, manager_id) REFERENCES creator_managers(creator_id, id) ON DELETE CASCADE,
  FOREIGN KEY (permission_id, is_delegable) REFERENCES permissions(id, is_delegable)
);

-- 🔒 "Request access" flows: brand cross-branch (B2) and creator-manager hidden items (C3)
CREATE TABLE access_requests (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  party                party_side NOT NULL,
  org_id               uuid REFERENCES organizations(id) ON DELETE CASCADE,
  creator_id           uuid REFERENCES creators(id) ON DELETE CASCADE,
  requested_by_user_id uuid NOT NULL REFERENCES users(id),
  permission_id        integer REFERENCES permissions(id),
  resource_type        text NOT NULL,              -- 'deal','chat_thread','brief','earnings',...
  resource_id          uuid,
  reason               text,
  status               access_request_status NOT NULL DEFAULT 'pending',
  decided_by_user_id   uuid REFERENCES users(id),
  decided_at           timestamptz,
  valid_until          timestamptz,                -- approval always expires
  created_at           timestamptz NOT NULL DEFAULT now(),
  CHECK ((party = 'brand' AND org_id IS NOT NULL AND creator_id IS NULL)
      OR (party = 'creator' AND creator_id IS NOT NULL AND org_id IS NULL)),
  CHECK (status <> 'approved' OR (decided_by_user_id IS NOT NULL AND valid_until IS NOT NULL)),
  CHECK (decided_by_user_id IS DISTINCT FROM requested_by_user_id)
);
CREATE INDEX idx_access_requests_open ON access_requests(org_id, creator_id) WHERE status = 'pending';
