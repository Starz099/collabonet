-- =====================================================================
-- 07  Engage: invitations, applications, event registrations, creator network
-- Covers: sections 9, 10, 11 and the Network nav item.
-- All paths end at the ACCEPTANCE GATE (see chat_thread_origins in module 08).
-- =====================================================================

CREATE TABLE invitation_batches (               -- bulk invites: "Selecting 50 creators runs the check on each"
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id            uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  created_by_member_id uuid NOT NULL,
  target            invitation_target NOT NULL,
  brief_id          uuid,
  event_id          uuid,
  total_count       integer NOT NULL DEFAULT 0,
  sent_count        integer NOT NULL DEFAULT 0,
  held_count        integer NOT NULL DEFAULT 0,       -- conflicts that must be resolved first
  created_at        timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, created_by_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, brief_id) REFERENCES briefs(org_id, id),
  FOREIGN KEY (org_id, event_id) REFERENCES events(org_id, id),
  CHECK ((target = 'brief' AND brief_id IS NOT NULL AND event_id IS NULL)
      OR (target = 'event' AND event_id IS NOT NULL AND brief_id IS NULL))
);

CREATE TABLE invitations (
  id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id                 uuid NOT NULL,
  creator_id             uuid NOT NULL REFERENCES creators(id),
  batch_id               uuid REFERENCES invitation_batches(id),
  target                 invitation_target NOT NULL,
  brief_id               uuid,
  event_id               uuid,
  claim_id               uuid,                       -- "Sending without a claim is impossible" (rule 2)
  sent_by_member_id      uuid NOT NULL,              -- named contact the creator sees ("Brand X, contact Riya")
  delegation_id          uuid REFERENCES outreach_delegations(id),
  status                 invitation_status NOT NULL DEFAULT 'held',
  message                text,
  held_reason            text,
  sent_at                timestamptz,
  expires_at             timestamptz,
  responded_at           timestamptz,
  responded_by_user_id   uuid REFERENCES users(id),
  responded_via_manager_id uuid,                     -- manager who responded (Operator scope)
  decline_reason         text,
  withdrawn_at           timestamptz,
  withdrawn_by_member_id uuid,
  created_at             timestamptz NOT NULL DEFAULT now(),
  updated_at             timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, org_id, creator_id),
  FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE,
  FOREIGN KEY (org_id, brief_id) REFERENCES briefs(org_id, id),
  FOREIGN KEY (org_id, event_id) REFERENCES events(org_id, id),
  FOREIGN KEY (claim_id, org_id, creator_id) REFERENCES outreach_claims(id, org_id, creator_id),
  FOREIGN KEY (org_id, sent_by_member_id)      REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, withdrawn_by_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (creator_id, responded_via_manager_id) REFERENCES creator_managers(creator_id, id),
  CHECK ((target = 'brief' AND brief_id IS NOT NULL AND event_id IS NULL)
      OR (target = 'event' AND event_id IS NOT NULL AND brief_id IS NULL)),
  CHECK (status IN ('held','withdrawn') OR claim_id IS NOT NULL),
  CHECK (status IN ('held','withdrawn') OR sent_at IS NOT NULL),
  CHECK (status NOT IN ('accepted','declined') OR responded_at IS NOT NULL),
  CHECK (status <> 'withdrawn' OR withdrawn_at IS NOT NULL)
);
CREATE UNIQUE INDEX uq_live_invite_brief ON invitations(brief_id, creator_id) WHERE brief_id IS NOT NULL AND status IN ('held','invited','accepted');
CREATE UNIQUE INDEX uq_live_invite_event ON invitations(event_id, creator_id) WHERE event_id IS NOT NULL AND status IN ('held','invited','accepted');
CREATE INDEX idx_invites_creator ON invitations(creator_id, status);
CREATE INDEX idx_invites_org ON invitations(org_id, status);
CREATE INDEX idx_invites_expiry ON invitations(expires_at) WHERE status = 'invited';

ALTER TABLE outreach_cooldowns
  ADD CONSTRAINT cooldown_invitation_fk FOREIGN KEY (invitation_id) REFERENCES invitations(id);

CREATE TABLE applications (
  id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id                 uuid NOT NULL,
  brief_id               uuid NOT NULL,
  creator_id             uuid NOT NULL REFERENCES creators(id),
  submitted_by_user_id   uuid NOT NULL REFERENCES users(id),
  submitted_via_manager_id uuid,                     -- tags applications from one manager so the brand sees overlap (C5)
  pitch                  text NOT NULL,
  proposed_rate          money_amount,
  currency               currency_code,
  status                 application_status NOT NULL DEFAULT 'applied',
  decided_by_member_id   uuid,
  decided_at             timestamptz,
  decision_note          text,
  withdrawn_at           timestamptz,
  created_at             timestamptz NOT NULL DEFAULT now(),
  updated_at             timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, org_id, creator_id),
  FOREIGN KEY (org_id, brief_id) REFERENCES briefs(org_id, id),
  FOREIGN KEY (org_id, decided_by_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (creator_id, submitted_via_manager_id) REFERENCES creator_managers(creator_id, id),
  CHECK (proposed_rate IS NULL OR currency IS NOT NULL),
  CHECK (status NOT IN ('accepted','rejected') OR (decided_by_member_id IS NOT NULL AND decided_at IS NOT NULL)),
  CHECK (status <> 'withdrawn' OR withdrawn_at IS NOT NULL)
);
CREATE UNIQUE INDEX uq_live_application ON applications(brief_id, creator_id) WHERE status IN ('applied','accepted');
CREATE INDEX idx_applications_brief ON applications(brief_id, status);
CREATE INDEX idx_applications_creator ON applications(creator_id, status);
CREATE INDEX idx_applications_manager ON applications(submitted_via_manager_id) WHERE submitted_via_manager_id IS NOT NULL;

CREATE TABLE event_registrations (
  id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id                 uuid NOT NULL,
  event_id               uuid NOT NULL,
  creator_id             uuid NOT NULL REFERENCES creators(id),
  invitation_id          uuid,                       -- required for invite-only events (trigger)
  status                 registration_status NOT NULL,
  joined_by_user_id      uuid NOT NULL REFERENCES users(id),
  joined_via_manager_id  uuid,
  requested_at           timestamptz NOT NULL DEFAULT now(),
  decided_by_member_id   uuid,
  decided_at             timestamptz,
  confirmed_at           timestamptz,
  cancelled_at           timestamptz,
  checked_in_at          timestamptz,
  created_at             timestamptz NOT NULL DEFAULT now(),
  updated_at             timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, org_id, creator_id),
  FOREIGN KEY (org_id, event_id) REFERENCES events(org_id, id),
  FOREIGN KEY (invitation_id, org_id, creator_id) REFERENCES invitations(id, org_id, creator_id),
  FOREIGN KEY (org_id, decided_by_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (creator_id, joined_via_manager_id) REFERENCES creator_managers(creator_id, id),
  CHECK (status NOT IN ('confirmed','attended','no_show') OR confirmed_at IS NOT NULL),
  CHECK (status <> 'cancelled' OR cancelled_at IS NOT NULL)
);
CREATE UNIQUE INDEX uq_live_registration ON event_registrations(event_id, creator_id) WHERE status IN ('pending_approval','confirmed','attended');
CREATE INDEX idx_registrations_event ON event_registrations(event_id, status);

-- ---------- creator-to-creator network --------------------------------
CREATE TABLE creator_connections (
  id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  requester_creator_id   uuid NOT NULL REFERENCES creators(id),
  addressee_creator_id   uuid NOT NULL REFERENCES creators(id),
  status                 connection_status NOT NULL DEFAULT 'pending',
  requested_by_user_id   uuid NOT NULL REFERENCES users(id),
  responded_at           timestamptz,
  created_at             timestamptz NOT NULL DEFAULT now(),
  CHECK (requester_creator_id <> addressee_creator_id)
);
CREATE UNIQUE INDEX uq_connection_pair ON creator_connections(LEAST(requester_creator_id, addressee_creator_id), GREATEST(requester_creator_id, addressee_creator_id))
  WHERE status IN ('pending','accepted','blocked');

CREATE TABLE collab_requests (
  id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  from_creator_id        uuid NOT NULL REFERENCES creators(id),
  to_creator_id          uuid NOT NULL REFERENCES creators(id),
  title                  text NOT NULL,
  message                text,
  status                 collab_status NOT NULL DEFAULT 'requested',
  sent_by_user_id        uuid NOT NULL REFERENCES users(id),   -- only the creator sends; a manager can only draft (matrix)
  drafted_by_manager_id  uuid,
  responded_by_user_id   uuid REFERENCES users(id),
  responded_via_manager_id uuid,
  responded_at           timestamptz,
  expires_at             timestamptz,
  created_at             timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, from_creator_id, to_creator_id),
  FOREIGN KEY (from_creator_id, drafted_by_manager_id) REFERENCES creator_managers(creator_id, id),
  FOREIGN KEY (to_creator_id, responded_via_manager_id) REFERENCES creator_managers(creator_id, id),
  CHECK (from_creator_id <> to_creator_id),
  CHECK (status NOT IN ('accepted','declined') OR responded_at IS NOT NULL)
);
CREATE UNIQUE INDEX uq_live_collab_request ON collab_requests(LEAST(from_creator_id,to_creator_id), GREATEST(from_creator_id,to_creator_id)) WHERE status = 'requested';

CREATE TABLE collaborations (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  collab_request_id uuid NOT NULL UNIQUE REFERENCES collab_requests(id),
  creator_a_id      uuid NOT NULL REFERENCES creators(id),
  creator_b_id      uuid NOT NULL REFERENCES creators(id),
  title             text NOT NULL,
  status            collaboration_status NOT NULL DEFAULT 'active',
  started_at        timestamptz NOT NULL DEFAULT now(),
  ended_at          timestamptz,
  CHECK (creator_a_id < creator_b_id)           -- canonical ordering, one row per pair
);
