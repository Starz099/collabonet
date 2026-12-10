-- =====================================================================
-- 12  Calendar, notifications, escalations, risk alerts, audit log, exports
-- Covers: sections 7 (Calendar, Activity), 19 (referenced), principle 14, flaws B6, B7, X1, X4
-- =====================================================================

-- ---------- unified calendar ------------------------------------------
CREATE TABLE calendar_entries (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  party               party_side NOT NULL,
  org_id              uuid REFERENCES organizations(id) ON DELETE CASCADE,
  branch_id           uuid REFERENCES org_branches(id),
  creator_id          uuid REFERENCES creators(id) ON DELETE CASCADE,
  kind                calendar_kind NOT NULL,
  title               text NOT NULL,
  description         text,
  starts_at           timestamptz NOT NULL,
  ends_at             timestamptz,
  all_day             boolean NOT NULL DEFAULT false,
  deal_id             uuid REFERENCES deals(id),
  deliverable_id      uuid REFERENCES deliverables(id),
  milestone_id        uuid REFERENCES milestones(id),
  event_id            uuid REFERENCES events(id),
  brief_id            uuid REFERENCES briefs(id),
  source_ref          text,                         -- idempotency key for system-generated rows, e.g. 'deliverable:<id>'
  created_by_user_id  uuid REFERENCES users(id),
  created_via_manager_id uuid REFERENCES creator_managers(id),   -- Scheduler can add manual entries
  created_at          timestamptz NOT NULL DEFAULT now(),
  CHECK ((party = 'brand' AND org_id IS NOT NULL AND creator_id IS NULL)
      OR (party = 'creator' AND creator_id IS NOT NULL AND org_id IS NULL)),
  CHECK (ends_at IS NULL OR ends_at >= starts_at),
  CHECK (kind <> 'manual' OR created_by_user_id IS NOT NULL),
  CHECK (kind NOT IN ('deliverable_due') OR deliverable_id IS NOT NULL),
  CHECK (kind <> 'milestone_due' OR milestone_id IS NOT NULL),
  CHECK (kind <> 'event' OR event_id IS NOT NULL)
);
CREATE UNIQUE INDEX uq_calendar_source ON calendar_entries(party, COALESCE(org_id, creator_id), source_ref) WHERE source_ref IS NOT NULL;
CREATE INDEX idx_calendar_creator ON calendar_entries(creator_id, starts_at) WHERE creator_id IS NOT NULL;
CREATE INDEX idx_calendar_org ON calendar_entries(org_id, branch_id, starts_at) WHERE org_id IS NOT NULL;

-- ---------- notifications ---------------------------------------------
-- X4: routed by ownership and approval duty, not broadcast to the whole team.
CREATE TABLE notifications (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  recipient_user_id uuid NOT NULL REFERENCES users(id),
  context_party     party_side,
  org_id            uuid REFERENCES organizations(id),
  creator_id        uuid REFERENCES creators(id),
  type              text NOT NULL,                  -- 'invite.received','handoff.requested','approval.needed','deliverable.submitted',...
  title             text NOT NULL,
  body              text,
  entity_type       text,
  entity_id         uuid,
  thread_id         uuid REFERENCES chat_threads(id),
  deal_id           uuid REFERENCES deals(id),
  deep_link         text,                           -- opens the exact thread / deliverable / approval
  routed_reason     text,                           -- 'relationship_owner','deal_owner','approver','finance','escalation','manager_scope'
  created_at        timestamptz NOT NULL DEFAULT now(),
  read_at           timestamptz
);
CREATE INDEX idx_notifications_inbox ON notifications(recipient_user_id, created_at DESC);
CREATE INDEX idx_notifications_unread ON notifications(recipient_user_id) WHERE read_at IS NULL;

CREATE TABLE notification_deliveries (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  notification_id  uuid NOT NULL REFERENCES notifications(id) ON DELETE CASCADE,
  channel          notification_channel NOT NULL,
  status           delivery_status NOT NULL DEFAULT 'queued',
  provider_ref     text,
  attempts         smallint NOT NULL DEFAULT 0,
  last_error       text,
  sent_at          timestamptz,
  UNIQUE (notification_id, channel)
);

CREATE TABLE notification_preferences (
  user_id   uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  type      text NOT NULL,
  channel   notification_channel NOT NULL,
  enabled   boolean NOT NULL DEFAULT true,
  PRIMARY KEY (user_id, type, channel)
);

-- ---------- escalations (B7) -------------------------------------------
-- Reminders escalate: owner -> Branch Manager -> Brand Manager.
CREATE TABLE escalations (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id              uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  branch_id           uuid REFERENCES org_branches(id),
  reason              escalation_reason NOT NULL,
  subject_type        text NOT NULL,           -- 'deal','deliverable','outreach_handoff_request','approval_request','outreach_claim'
  subject_id          uuid NOT NULL,
  current_level       escalation_level NOT NULL DEFAULT 'owner',
  notified_user_id    uuid REFERENCES users(id),
  next_escalation_at  timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now(),
  resolved_at         timestamptz
);
CREATE INDEX idx_escalations_due ON escalations(next_escalation_at) WHERE resolved_at IS NULL;
CREATE UNIQUE INDEX uq_escalation_open ON escalations(subject_type, subject_id, reason) WHERE resolved_at IS NULL;

-- ---------- risk alerts (B3, B5, C2) ----------------------------------
CREATE TABLE risk_alerts (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id        uuid REFERENCES organizations(id),
  creator_id    uuid REFERENCES creators(id),
  alert_type    risk_alert_type NOT NULL,
  status        risk_alert_status NOT NULL DEFAULT 'open',
  member_id     uuid REFERENCES org_members(id),
  deal_id       uuid REFERENCES deals(id),
  details       jsonb NOT NULL DEFAULT '{}',
  created_at    timestamptz NOT NULL DEFAULT now(),
  reviewed_by_user_id uuid REFERENCES users(id),
  reviewed_at   timestamptz,
  CHECK (org_id IS NOT NULL OR creator_id IS NOT NULL)
);
CREATE INDEX idx_risk_open ON risk_alerts(org_id, status) WHERE status IN ('open','reviewing');

-- ---------- immutable audit log (X1) -----------------------------------
-- Every action logs actor, role, "on behalf of", time and device. No updates, no deletes.
-- For volume: partition by month on occurred_at in production (declarative partitioning).
CREATE TABLE audit_log (
  id                       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  occurred_at              timestamptz NOT NULL DEFAULT now(),
  actor_user_id            uuid REFERENCES users(id),
  actor_capacity           actor_capacity NOT NULL,
  actor_role_snapshot      text,                              -- 'Marketing @ Mumbai', 'Manager (Operator)', 'Owner'
  on_behalf_of_party       party_side,
  on_behalf_of_org_id      uuid REFERENCES organizations(id),
  on_behalf_of_creator_id  uuid REFERENCES creators(id),
  branch_id                uuid REFERENCES org_branches(id),
  creator_manager_id       uuid REFERENCES creator_managers(id),
  session_id               uuid REFERENCES user_sessions(id),
  device_id                uuid REFERENCES user_devices(id),
  ip_address               inet,
  user_agent               text,
  action                   text NOT NULL,                     -- 'contract.signed','release.requested','claim.transferred','manager.revoked',...
  entity_type              text NOT NULL,
  entity_id                uuid,
  deal_id                  uuid REFERENCES deals(id),
  before_state             jsonb,
  after_state              jsonb,
  metadata                 jsonb NOT NULL DEFAULT '{}',
  request_id               text,
  CHECK (actor_capacity <> 'manager_on_behalf' OR (creator_manager_id IS NOT NULL AND on_behalf_of_creator_id IS NOT NULL)),
  CHECK (on_behalf_of_party IS NULL
         OR (on_behalf_of_party = 'brand' AND on_behalf_of_org_id IS NOT NULL)
         OR (on_behalf_of_party = 'creator' AND on_behalf_of_creator_id IS NOT NULL))
);
CREATE INDEX idx_audit_org     ON audit_log(on_behalf_of_org_id, occurred_at DESC) WHERE on_behalf_of_org_id IS NOT NULL;
CREATE INDEX idx_audit_branch  ON audit_log(branch_id, occurred_at DESC) WHERE branch_id IS NOT NULL;
CREATE INDEX idx_audit_creator ON audit_log(on_behalf_of_creator_id, occurred_at DESC) WHERE on_behalf_of_creator_id IS NOT NULL;
CREATE INDEX idx_audit_manager ON audit_log(creator_manager_id, occurred_at DESC) WHERE creator_manager_id IS NOT NULL;
CREATE INDEX idx_audit_deal    ON audit_log(deal_id, occurred_at) WHERE deal_id IS NOT NULL;
CREATE INDEX idx_audit_entity  ON audit_log(entity_type, entity_id);

-- ---------- data exports (principle 14, B6) ----------------------------
CREATE TABLE data_exports (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  kind                 export_kind NOT NULL,
  party                party_side NOT NULL,
  org_id               uuid REFERENCES organizations(id),
  creator_id           uuid REFERENCES creators(id),
  deal_id              uuid REFERENCES deals(id),
  thread_id            uuid REFERENCES chat_threads(id),
  dispute_id           uuid REFERENCES disputes(id),
  requested_by_user_id uuid NOT NULL REFERENCES users(id),
  authorized_as        text NOT NULL,                  -- 'Owner','Brand Manager','Creator', ...: chat export is Owner-only
  format               text NOT NULL DEFAULT 'pdf' CHECK (format IN ('pdf','csv','json')),
  -- dispute pack: contract + chat + timestamps of connections and application/invite requests
  includes             jsonb NOT NULL DEFAULT '{"contract":true,"chat":true,"request_timestamps":true,"connection_log":true}',
  status               export_status NOT NULL DEFAULT 'requested',
  file_id              uuid REFERENCES files(id),
  step_up_event_id     uuid REFERENCES step_up_events(id),
  requested_at         timestamptz NOT NULL DEFAULT now(),
  ready_at             timestamptz,
  expires_at           timestamptz,
  CHECK ((party = 'brand' AND org_id IS NOT NULL AND creator_id IS NULL)
      OR (party = 'creator' AND creator_id IS NOT NULL AND org_id IS NULL)),
  CHECK (kind NOT IN ('deal_contract','dispute_pack') OR deal_id IS NOT NULL),
  CHECK (kind <> 'dispute_pack' OR dispute_id IS NOT NULL),
  CHECK (kind <> 'chat' OR thread_id IS NOT NULL),
  CHECK (status <> 'ready' OR file_id IS NOT NULL)
);
CREATE INDEX idx_exports_requester ON data_exports(requested_by_user_id, requested_at DESC);
CREATE INDEX idx_exports_roster_rate ON data_exports(org_id, requested_at) WHERE kind = 'roster';
