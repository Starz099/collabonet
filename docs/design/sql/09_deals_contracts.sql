-- =====================================================================
-- 09  Deal workspace (single source of truth) and contract
-- Covers: section 13, principles 3, 4, 7, 10, 13; flaws B3, B4, X3
-- Parties: the Brand ORGANIZATION and the CREATOR. Never one employee.
-- Contract versions are immutable once signed; signatures are append-only.
-- =====================================================================

CREATE SEQUENCE deal_number_seq START 1000;

CREATE TABLE deals (
  id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_number              text NOT NULL UNIQUE DEFAULT ('DL-' || lpad(nextval('deal_number_seq')::text, 7, '0')),
  org_id                   uuid NOT NULL REFERENCES organizations(id),
  branch_id                uuid,
  creator_id               uuid NOT NULL REFERENCES creators(id),
  thread_id                uuid NOT NULL,                     -- the one Brand+Creator thread (Chat tab)
  title                    text NOT NULL,
  source                   deal_source NOT NULL,
  source_brief_id          uuid,
  source_event_id          uuid,
  source_invitation_id     uuid,
  source_application_id    uuid,
  source_registration_id   uuid,
  source_collab_request_id uuid REFERENCES collab_requests(id),
  status                   deal_status NOT NULL DEFAULT 'draft',
  status_before_dispute    deal_status,
  funding_status           funding_status NOT NULL DEFAULT 'unfunded',
  owner_member_id          uuid NOT NULL,                     -- deal owner (brand side)
  backup_owner_member_id   uuid,                              -- named backup (B7)
  currency                 currency_code NOT NULL,
  total_amount             money_amount,                      -- set from the signed version
  payee_payout_account_id  uuid,                              -- set from the signed version; never changes after
  current_version_id       uuid,                              -- FK added below
  signed_version_id        uuid,
  response_window_hours    integer CHECK (response_window_hours IS NULL OR response_window_hours > 0),
  activated_at             timestamptz,
  completed_at             timestamptz,
  cancelled_at             timestamptz,
  cancel_reason            text,
  created_by_user_id       uuid NOT NULL REFERENCES users(id),
  created_at               timestamptz NOT NULL DEFAULT now(),
  updated_at               timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, org_id, creator_id),
  UNIQUE (id, creator_id),
  UNIQUE (id, payee_payout_account_id),
  FOREIGN KEY (org_id, branch_id)                REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, owner_member_id)          REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, backup_owner_member_id)   REFERENCES org_members(org_id, id),
  FOREIGN KEY (thread_id, org_id, creator_id)    REFERENCES chat_threads(id, org_id, creator_id),
  FOREIGN KEY (org_id, source_brief_id)          REFERENCES briefs(org_id, id),
  FOREIGN KEY (org_id, source_event_id)          REFERENCES events(org_id, id),
  FOREIGN KEY (source_invitation_id, org_id, creator_id)  REFERENCES invitations(id, org_id, creator_id),
  FOREIGN KEY (source_application_id, org_id, creator_id) REFERENCES applications(id, org_id, creator_id),
  FOREIGN KEY (source_registration_id, org_id, creator_id) REFERENCES event_registrations(id, org_id, creator_id),
  FOREIGN KEY (creator_id, payee_payout_account_id) REFERENCES creator_payout_accounts(creator_id, id),
  CHECK (backup_owner_member_id IS DISTINCT FROM owner_member_id),
  CHECK ((source = 'brief' AND source_brief_id IS NOT NULL)
      OR (source = 'event' AND source_event_id IS NOT NULL)
      OR (source = 'collab' AND source_collab_request_id IS NOT NULL)
      OR (source = 'direct')),
  -- Principle 4 / activation rule: signed + protected hold, otherwise it stays pending_funding
  CHECK (status NOT IN ('pending_funding','active','completed','disputed') OR (signed_version_id IS NOT NULL AND payee_payout_account_id IS NOT NULL AND total_amount IS NOT NULL)),
  CHECK (status <> 'active' OR (funding_status IN ('held','partially_released','released') AND activated_at IS NOT NULL)),
  CHECK (status <> 'disputed' OR (funding_status = 'frozen' AND status_before_dispute IS NOT NULL)),
  CHECK (status <> 'completed' OR completed_at IS NOT NULL),
  CHECK (status <> 'cancelled' OR cancelled_at IS NOT NULL)
);
-- "each brief becomes its own deal": one non-cancelled deal per (brief, creator) and (event, creator)
CREATE UNIQUE INDEX uq_deal_brief_creator ON deals(source_brief_id, creator_id) WHERE source_brief_id IS NOT NULL AND status <> 'cancelled';
CREATE UNIQUE INDEX uq_deal_event_creator ON deals(source_event_id, creator_id) WHERE source_event_id IS NOT NULL AND status <> 'cancelled';
CREATE INDEX idx_deals_org ON deals(org_id, branch_id, status);
CREATE INDEX idx_deals_creator ON deals(creator_id, status);
CREATE INDEX idx_deals_owner ON deals(owner_member_id) WHERE status NOT IN ('completed','cancelled');

ALTER TABLE chat_messages ADD CONSTRAINT chat_messages_deal_fk FOREIGN KEY (deal_id) REFERENCES deals(id);
ALTER TABLE creator_manager_overrides ADD CONSTRAINT cmo_deal_fk FOREIGN KEY (deal_id, creator_id) REFERENCES deals(id, creator_id);

-- "People and Access" tab
CREATE TABLE deal_participants (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_id             uuid NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
  user_id             uuid NOT NULL REFERENCES users(id),
  party               party_side NOT NULL,
  participant_role    deal_participant_role NOT NULL,
  org_member_id       uuid REFERENCES org_members(id),
  creator_manager_id  uuid REFERENCES creator_managers(id),
  added_by_user_id    uuid REFERENCES users(id),
  added_at            timestamptz NOT NULL DEFAULT now(),
  removed_at          timestamptz,
  CHECK (party <> 'brand' OR org_member_id IS NOT NULL),
  CHECK (party <> 'creator' OR org_member_id IS NULL),
  CHECK (participant_role <> 'manager' OR (party = 'creator' AND creator_manager_id IS NOT NULL)),
  CHECK (participant_role NOT IN ('owner','backup_owner','approver','signatory','funder') OR party = 'brand'),
  CHECK (participant_role <> 'creator' OR (party = 'creator' AND creator_manager_id IS NULL))
);
CREATE UNIQUE INDEX uq_deal_participant_role ON deal_participants(deal_id, user_id, participant_role) WHERE removed_at IS NULL;
CREATE INDEX idx_deal_participants_user ON deal_participants(user_id) WHERE removed_at IS NULL;

-- ---------- contract versions ------------------------------------------
CREATE TABLE contract_versions (
  id                        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_id                   uuid NOT NULL,
  creator_id                uuid NOT NULL,
  version_no                integer NOT NULL CHECK (version_no > 0),
  status                    contract_version_status NOT NULL DEFAULT 'draft',
  authored_by_user_id       uuid NOT NULL REFERENCES users(id),
  authored_by_party         party_side NOT NULL,
  authored_via_manager_id   uuid REFERENCES creator_managers(id),
  supersedes_version_id     uuid REFERENCES contract_versions(id),
  total_amount              money_amount NOT NULL,
  currency                  currency_code NOT NULL,
  -- Terms that make later steps work
  revision_rounds_included  smallint NOT NULL DEFAULT 2 CHECK (revision_rounds_included >= 0),
  response_window_hours     integer NOT NULL DEFAULT 72 CHECK (response_window_hours > 0),
  ai_mediation_clause       boolean NOT NULL DEFAULT true,       -- agree in advance to AI mediation then human review
  dispute_clause_text       text,
  payee_payout_account_id   uuid,                                -- creator's own verified account unless explicitly named otherwise
  usage_rights_text         text,
  starts_on                 date,
  ends_on                   date,
  -- internal approval on the brand side (drafter above approval limit)
  requires_internal_approval boolean NOT NULL DEFAULT false,
  approval_request_id       uuid REFERENCES approval_requests(id),
  sent_at                   timestamptz,
  accepted_at               timestamptz,
  signed_at                 timestamptz,
  created_at                timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, deal_id),
  UNIQUE (deal_id, version_no),
  FOREIGN KEY (deal_id, creator_id) REFERENCES deals(id, creator_id),
  FOREIGN KEY (creator_id, payee_payout_account_id) REFERENCES creator_payout_accounts(creator_id, id),
  CHECK (ends_on IS NULL OR starts_on IS NULL OR ends_on >= starts_on),
  CHECK (status NOT IN ('sent','changes_requested','accepted','signed') OR sent_at IS NOT NULL),
  CHECK (status NOT IN ('accepted','signed') OR accepted_at IS NOT NULL),
  CHECK (status <> 'signed' OR (signed_at IS NOT NULL AND payee_payout_account_id IS NOT NULL)),
  CHECK (NOT requires_internal_approval OR status IN ('draft','pending_internal_approval','internal_rejected','superseded','withdrawn') OR approval_request_id IS NOT NULL),
  CHECK (authored_via_manager_id IS NULL OR authored_by_party = 'creator')
);
-- Only ONE working version at a time, and only one signed version per deal
CREATE UNIQUE INDEX uq_contract_live_version ON contract_versions(deal_id)
  WHERE status IN ('draft','pending_internal_approval','sent','changes_requested','accepted');
CREATE UNIQUE INDEX uq_contract_signed_version ON contract_versions(deal_id) WHERE status = 'signed';

ALTER TABLE deals
  ADD CONSTRAINT deals_current_version_fk FOREIGN KEY (current_version_id, id) REFERENCES contract_versions(id, deal_id) DEFERRABLE INITIALLY DEFERRED,
  ADD CONSTRAINT deals_signed_version_fk  FOREIGN KEY (signed_version_id, id)  REFERENCES contract_versions(id, deal_id) DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE contract_clauses (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  version_id   uuid NOT NULL REFERENCES contract_versions(id) ON DELETE CASCADE,
  position     integer NOT NULL,
  clause_key   text NOT NULL,                     -- 'scope','usage_rights','exclusivity','dispute_resolution',...
  title        text NOT NULL,
  body         text NOT NULL,
  UNIQUE (version_id, position),
  UNIQUE (version_id, clause_key)
);

CREATE TABLE contract_milestones (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  version_id   uuid NOT NULL REFERENCES contract_versions(id) ON DELETE CASCADE,
  position     integer NOT NULL,
  title        text NOT NULL,
  amount       money_amount NOT NULL,
  due_at       timestamptz,
  UNIQUE (version_id, position),
  UNIQUE (version_id, id)
);

CREATE TABLE contract_deliverables (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  version_id           uuid NOT NULL REFERENCES contract_versions(id) ON DELETE CASCADE,
  position             integer NOT NULL,
  title                text NOT NULL,
  description          text,
  platform             social_platform,
  quantity             integer NOT NULL DEFAULT 1 CHECK (quantity > 0),
  due_at               timestamptz,
  acceptance_criteria  text NOT NULL,             -- used by the AI mediator
  milestone_id         uuid,                      -- approval of the deliverables of a milestone releases it
  UNIQUE (version_id, position),
  UNIQUE (version_id, id),
  FOREIGN KEY (version_id, milestone_id) REFERENCES contract_milestones(version_id, id)
);

-- Change requests with field-level diff
CREATE TABLE contract_change_requests (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  version_id           uuid NOT NULL REFERENCES contract_versions(id),
  requested_by_user_id uuid NOT NULL REFERENCES users(id),
  requested_by_party   party_side NOT NULL,
  requested_via_manager_id uuid REFERENCES creator_managers(id),
  summary              text,
  status               change_request_status NOT NULL DEFAULT 'open',
  resolved_in_version_id uuid REFERENCES contract_versions(id),
  resolved_by_user_id  uuid REFERENCES users(id),
  resolved_at          timestamptz,
  created_at           timestamptz NOT NULL DEFAULT now(),
  CHECK (status <> 'resolved' OR (resolved_in_version_id IS NOT NULL AND resolved_at IS NOT NULL))
);
CREATE TABLE contract_change_request_items (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  change_request_id  uuid NOT NULL REFERENCES contract_change_requests(id) ON DELETE CASCADE,
  field_path         text NOT NULL,               -- 'total_amount','deliverables[2].due_at','clauses.exclusivity.body'
  old_value          jsonb,
  proposed_value     jsonb,
  comment            text,
  is_resolved        boolean NOT NULL DEFAULT false
);

-- Signatures: append-only. Authority is checked AND recorded at the moment of signing (X3).
CREATE TABLE contract_signatures (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_id               uuid NOT NULL,
  version_id            uuid NOT NULL,
  signer_user_id        uuid NOT NULL REFERENCES users(id),
  party                 party_side NOT NULL,
  capacity              signer_capacity NOT NULL,
  org_id                uuid REFERENCES organizations(id),
  org_member_id         uuid REFERENCES org_members(id),
  creator_id            uuid REFERENCES creators(id),
  creator_manager_id    uuid REFERENCES creator_managers(id),
  delegated_cap_amount  money_amount,                      -- snapshot of the per-deal cap when a manager signs
  authority_snapshot    jsonb NOT NULL,                    -- roles, flags and signing limit at that moment
  content_hash          bytea NOT NULL,                    -- hash of the exact version content signed
  signature_file_id     uuid REFERENCES files(id),         -- signature pad image
  step_up_event_id      uuid NOT NULL REFERENCES step_up_events(id),   -- biometric / re-auth proof (principle 13)
  auth_method           step_up_method NOT NULL,
  ip_address            inet,
  device_id             uuid REFERENCES user_devices(id),
  signed_at             timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (version_id, deal_id) REFERENCES contract_versions(id, deal_id),
  UNIQUE (version_id, signer_user_id, capacity),
  CHECK ((party = 'creator' AND capacity IN ('creator','manager_delegated') AND creator_id IS NOT NULL AND org_id IS NULL AND org_member_id IS NULL)
      OR (party = 'brand'   AND capacity IN ('authorized_signatory','second_signatory') AND org_id IS NOT NULL AND org_member_id IS NOT NULL AND creator_id IS NULL)),
  CHECK ((capacity = 'manager_delegated') = (creator_manager_id IS NOT NULL)),
  CHECK (capacity <> 'manager_delegated' OR delegated_cap_amount IS NOT NULL)
);
CREATE UNIQUE INDEX uq_one_primary_signature_per_party ON contract_signatures(version_id, party) WHERE capacity IN ('creator','manager_delegated','authorized_signatory');
CREATE UNIQUE INDEX uq_one_second_signature ON contract_signatures(version_id) WHERE capacity = 'second_signatory';

-- Locked snapshot of what both sides signed (also what the AI mediator reads)
CREATE TABLE contract_snapshots (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_id       uuid NOT NULL,
  version_id    uuid NOT NULL UNIQUE,
  snapshot      jsonb NOT NULL,                 -- parties and authority, clauses, deliverables, milestones, payee, who signed in what capacity
  content_hash  bytea NOT NULL,
  pdf_file_id   uuid REFERENCES files(id),
  locked_at     timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (version_id, deal_id) REFERENCES contract_versions(id, deal_id)
);
