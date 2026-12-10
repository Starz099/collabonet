-- =====================================================================
-- 06  Outreach ownership: ONE BRAND, ONE VOICE
-- Covers: section 5 (rules 1-12), RBAC flaw B1, principle 9
-- For each (Brand organization, Creator) there is at most ONE live relationship owner.
-- The partial unique index is the atomic lock the whole feature relies on.
-- =====================================================================

CREATE TABLE outreach_claims (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id                uuid NOT NULL,
  creator_id            uuid NOT NULL REFERENCES creators(id),
  owner_member_id       uuid NOT NULL,
  branch_id             uuid,                       -- owner's branch, shown in the status chip
  state                 claim_state NOT NULL DEFAULT 'claimed',
  source_brief_id       uuid,
  source_event_id       uuid,
  claimed_at            timestamptz NOT NULL DEFAULT now(),
  claim_expires_at      timestamptz,                -- soft claim: 30 minutes by default (org_settings)
  invited_at            timestamptz,
  engaged_at            timestamptz,
  last_owner_activity_at timestamptz NOT NULL DEFAULT now(),
  inactivity_warning_sent_at timestamptz,           -- warning on day 5, release on day 7
  released_at           timestamptz,
  release_reason        claim_release_reason,
  released_by_member_id uuid,
  UNIQUE (id, org_id, creator_id),
  FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE,
  FOREIGN KEY (org_id, owner_member_id)       REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, released_by_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, branch_id)             REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, source_brief_id)       REFERENCES briefs(org_id, id),
  FOREIGN KEY (org_id, source_event_id)       REFERENCES events(org_id, id),
  CHECK (source_brief_id IS NULL OR source_event_id IS NULL),
  CHECK (state <> 'claimed' OR released_at IS NOT NULL OR claim_expires_at IS NOT NULL),
  CHECK (state <> 'invited' OR invited_at IS NOT NULL),
  CHECK (state <> 'engaged' OR engaged_at IS NOT NULL),
  CHECK ((released_at IS NULL) = (release_reason IS NULL))
);
-- Rule 1 + Rule 3: one active owner per (brand, creator). The second claimant gets a unique_violation.
CREATE UNIQUE INDEX uq_one_live_claim ON outreach_claims(org_id, creator_id) WHERE released_at IS NULL;
CREATE INDEX idx_claims_owner ON outreach_claims(org_id, owner_member_id) WHERE released_at IS NULL;
CREATE INDEX idx_claims_expiring ON outreach_claims(claim_expires_at) WHERE released_at IS NULL AND state = 'claimed';
CREATE INDEX idx_claims_inactive ON outreach_claims(last_owner_activity_at) WHERE released_at IS NULL;

-- Rule 6: every ownership change is recorded
CREATE TABLE outreach_claim_transfers (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id               uuid NOT NULL,
  claim_id             uuid NOT NULL REFERENCES outreach_claims(id),
  from_member_id       uuid NOT NULL,
  to_member_id         uuid NOT NULL,
  kind                 transfer_kind NOT NULL,
  handoff_request_id   uuid,                         -- FK added below
  decided_by_member_id uuid NOT NULL,
  reason               text,
  created_at           timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, from_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, to_member_id)   REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, decided_by_member_id) REFERENCES org_members(org_id, id),
  CHECK (from_member_id <> to_member_id)
);

-- Rule 5: blocked colleagues can Ask owner / Request handoff / Ask for delegation / Notify me when free
CREATE TABLE outreach_handoff_requests (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id                uuid NOT NULL,
  creator_id            uuid NOT NULL REFERENCES creators(id),
  claim_id              uuid REFERENCES outreach_claims(id),
  requested_by_member_id uuid NOT NULL,
  kind                  handoff_kind NOT NULL,
  brief_id              uuid,                        -- the campaign a delegation is requested for
  event_id              uuid,
  reason                text,
  status                handoff_status NOT NULL DEFAULT 'pending',
  current_level         escalation_level NOT NULL DEFAULT 'owner',   -- owner -> branch_manager -> brand_manager
  due_at                timestamptz,                  -- created_at + handoff_escalation_hours (24h default)
  decided_by_member_id  uuid,
  decided_at            timestamptz,
  decision_note         text,
  created_at            timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE,
  FOREIGN KEY (org_id, requested_by_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, decided_by_member_id)   REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, brief_id) REFERENCES briefs(org_id, id),
  FOREIGN KEY (org_id, event_id) REFERENCES events(org_id, id),
  CHECK (brief_id IS NULL OR event_id IS NULL),
  CHECK (kind <> 'delegation' OR brief_id IS NOT NULL OR event_id IS NOT NULL),
  CHECK (kind = 'notify_when_free' OR claim_id IS NOT NULL),
  CHECK (status IN ('pending','escalated','cancelled') OR decided_by_member_id IS NOT NULL OR kind IN ('notify_when_free','ask_owner'))
);
CREATE INDEX idx_handoff_open ON outreach_handoff_requests(org_id, due_at) WHERE status IN ('pending','escalated');
ALTER TABLE outreach_claim_transfers
  ADD CONSTRAINT transfers_handoff_fk FOREIGN KEY (handoff_request_id) REFERENCES outreach_handoff_requests(id);

-- Rule 7: owner delegates ONE brief/event's outreach without giving up the relationship
CREATE TABLE outreach_delegations (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id                uuid NOT NULL,
  claim_id              uuid NOT NULL REFERENCES outreach_claims(id),
  delegate_member_id    uuid NOT NULL,
  granted_by_member_id  uuid NOT NULL,
  brief_id              uuid,
  event_id              uuid,
  status                delegation_status NOT NULL DEFAULT 'active',
  created_at            timestamptz NOT NULL DEFAULT now(),
  ended_at              timestamptz,
  FOREIGN KEY (org_id, delegate_member_id)   REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, granted_by_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, brief_id) REFERENCES briefs(org_id, id),
  FOREIGN KEY (org_id, event_id) REFERENCES events(org_id, id),
  CHECK ((brief_id IS NULL) <> (event_id IS NULL)),
  CHECK (delegate_member_id <> granted_by_member_id)
);
CREATE UNIQUE INDEX uq_delegation_brief ON outreach_delegations(claim_id, delegate_member_id, brief_id) WHERE status = 'active' AND brief_id IS NOT NULL;
CREATE UNIQUE INDEX uq_delegation_event ON outreach_delegations(claim_id, delegate_member_id, event_id) WHERE status = 'active' AND event_id IS NOT NULL;

-- Rule 9: decline cooldown (whole brand, same brief/event, default 30 days). Application is never blocked.
CREATE TABLE outreach_cooldowns (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id       uuid NOT NULL,
  creator_id   uuid NOT NULL REFERENCES creators(id),
  brief_id     uuid,
  event_id     uuid,
  invitation_id uuid,                                -- FK added in module 07
  starts_at    timestamptz NOT NULL DEFAULT now(),
  until        timestamptz NOT NULL,
  FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE,
  FOREIGN KEY (org_id, brief_id) REFERENCES briefs(org_id, id),
  FOREIGN KEY (org_id, event_id) REFERENCES events(org_id, id),
  CHECK ((brief_id IS NULL) <> (event_id IS NULL)),
  CHECK (until > starts_at)
);
CREATE UNIQUE INDEX uq_cooldown_brief ON outreach_cooldowns(org_id, creator_id, brief_id) WHERE brief_id IS NOT NULL;
CREATE UNIQUE INDEX uq_cooldown_event ON outreach_cooldowns(org_id, creator_id, event_id) WHERE event_id IS NOT NULL;

-- Rule 10: inbound is never blocked; an existing owner becomes a watcher
CREATE TABLE outreach_watchers (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id      uuid NOT NULL,
  claim_id    uuid NOT NULL REFERENCES outreach_claims(id) ON DELETE CASCADE,
  member_id   uuid NOT NULL,
  reason      text NOT NULL DEFAULT 'inbound_application',
  created_at  timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, member_id) REFERENCES org_members(org_id, id),
  UNIQUE (claim_id, member_id)
);

-- Roster (nav item) + "previous owner stays preferred contact for 90 days, soft hint only"
CREATE TABLE brand_creator_relationships (
  org_id                       uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  creator_id                   uuid NOT NULL REFERENCES creators(id),
  is_saved                     boolean NOT NULL DEFAULT false,
  saved_by_member_id           uuid,
  saved_at                     timestamptz,
  first_engaged_at             timestamptz,
  last_engaged_at              timestamptz,
  last_owner_member_id         uuid,
  last_owner_branch_id         uuid,
  preferred_contact_member_id  uuid,
  preferred_contact_until      timestamptz,
  internal_notes               text,                   -- brand-internal; creator never sees
  updated_at                   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (org_id, creator_id),
  FOREIGN KEY (org_id, saved_by_member_id)          REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, last_owner_member_id)        REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, last_owner_branch_id)        REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, preferred_contact_member_id) REFERENCES org_members(org_id, id)
);
