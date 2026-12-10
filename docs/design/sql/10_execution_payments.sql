-- =====================================================================
-- 10  Execution, approval and payment
-- Covers: section 14, principle 4 ("money follows proof"), flaw B3 (split duties)
-- Rules encoded here:
--  * only the creator side submits; only the brand side approves
--  * APPROVE and RELEASE are separate; above a person's release limit a second approver is required
--  * the person who approved a high-value milestone cannot be its only releaser
--  * funds only ever go to the payee named in the signed contract
-- Wording: "protected payment hold", "released on approval" (not "escrow").
-- =====================================================================

-- Live copies of the signed contract's milestones and deliverables (created at signing)
CREATE TABLE milestones (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_id              uuid NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
  contract_milestone_id uuid NOT NULL UNIQUE REFERENCES contract_milestones(id),
  position             integer NOT NULL,
  title                text NOT NULL,
  amount               money_amount NOT NULL,
  due_at               timestamptz,
  status               milestone_status NOT NULL DEFAULT 'pending',
  released_at          timestamptz,
  UNIQUE (deal_id, id),
  UNIQUE (deal_id, position)
);

CREATE TABLE deliverables (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_id              uuid NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
  contract_deliverable_id uuid NOT NULL UNIQUE REFERENCES contract_deliverables(id),
  milestone_id         uuid,
  position             integer NOT NULL,
  title                text NOT NULL,
  description          text,
  platform             social_platform,
  quantity             integer NOT NULL DEFAULT 1,
  due_at               timestamptz,
  acceptance_criteria  text NOT NULL,
  status               deliverable_status NOT NULL DEFAULT 'not_started',
  rounds_included      smallint NOT NULL CHECK (rounds_included >= 0),
  revisions_used       smallint NOT NULL DEFAULT 0 CHECK (revisions_used >= 0),
  submitted_at         timestamptz,
  approved_at          timestamptz,
  approved_by_member_id uuid REFERENCES org_members(id),
  rejected_at          timestamptz,
  created_at           timestamptz NOT NULL DEFAULT now(),
  updated_at           timestamptz NOT NULL DEFAULT now(),
  UNIQUE (deal_id, id),
  UNIQUE (deal_id, position),
  FOREIGN KEY (deal_id, milestone_id) REFERENCES milestones(deal_id, id),
  CHECK (revisions_used <= rounds_included),      -- a deliverable cannot loop forever; beyond this a dispute is the way forward
  CHECK (status <> 'approved' OR approved_at IS NOT NULL),   -- approved_by_member_id is NULL when a dispute resolved in the creator's favor
  CHECK (status <> 'rejected' OR rejected_at IS NOT NULL)
);
CREATE INDEX idx_deliverables_due ON deliverables(due_at) WHERE status IN ('not_started','in_progress','changes_requested');
CREATE INDEX idx_deliverables_review ON deliverables(deal_id, status) WHERE status IN ('submitted','under_review');

CREATE TABLE deliverable_submissions (
  id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deliverable_id         uuid NOT NULL REFERENCES deliverables(id) ON DELETE CASCADE,
  submission_no          integer NOT NULL CHECK (submission_no > 0),
  submitted_by_user_id   uuid NOT NULL REFERENCES users(id),
  submitted_via_manager_id uuid REFERENCES creator_managers(id),   -- Operator scope; labeled "by Manager, on behalf of Creator"
  link_url               text,
  note                   text,
  submitted_at           timestamptz NOT NULL DEFAULT now(),
  UNIQUE (deliverable_id, submission_no),
  UNIQUE (id, deliverable_id)
);
CREATE TABLE deliverable_submission_files (
  submission_id uuid NOT NULL REFERENCES deliverable_submissions(id) ON DELETE CASCADE,
  file_id       uuid NOT NULL REFERENCES files(id),
  PRIMARY KEY (submission_id, file_id)
);

CREATE TABLE deliverable_reviews (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id       uuid NOT NULL REFERENCES deliverable_submissions(id) ON DELETE CASCADE,
  reviewer_member_id  uuid NOT NULL REFERENCES org_members(id),   -- deal owner or named approver
  decision            review_decision NOT NULL,
  comments            text,
  created_at          timestamptz NOT NULL DEFAULT now(),
  UNIQUE (submission_id),
  CHECK (decision <> 'changes_requested' OR comments IS NOT NULL)
);

-- ---------- protected payment hold ------------------------------------
CREATE TABLE payment_holds (
  id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_id                uuid NOT NULL REFERENCES deals(id),
  milestone_id           uuid,                       -- NULL = 100% hold for the whole deal, else per milestone
  amount                 money_amount NOT NULL CHECK (amount > 0),
  currency               currency_code NOT NULL,
  status                 hold_status NOT NULL DEFAULT 'pending_authorization',
  funder_member_id       uuid NOT NULL REFERENCES org_members(id),    -- Finance or authorized funder
  funder_authority_snapshot jsonb,
  payment_method_id      uuid REFERENCES org_payment_methods(id),
  provider               text,
  provider_ref           text,
  step_up_event_id       uuid REFERENCES step_up_events(id),
  authorized_at          timestamptz,
  failed_at              timestamptz,
  failure_reason         text,
  created_at             timestamptz NOT NULL DEFAULT now(),
  updated_at             timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, deal_id),
  FOREIGN KEY (deal_id, milestone_id) REFERENCES milestones(deal_id, id),
  CHECK (status NOT IN ('held','partially_released','released','frozen','refunded') OR authorized_at IS NOT NULL),
  CHECK (status <> 'failed' OR failed_at IS NOT NULL)
);
CREATE UNIQUE INDEX uq_hold_one_per_milestone ON payment_holds(deal_id, milestone_id) WHERE milestone_id IS NOT NULL AND status NOT IN ('failed','cancelled');
CREATE UNIQUE INDEX uq_hold_one_full ON payment_holds(deal_id) WHERE milestone_id IS NULL AND status NOT IN ('failed','cancelled');
CREATE INDEX idx_holds_deal ON payment_holds(deal_id, status);

CREATE TABLE payment_releases (
  id                            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_id                       uuid NOT NULL,
  hold_id                       uuid NOT NULL,
  release_kind                  release_kind NOT NULL DEFAULT 'milestone_approval',
  milestone_id                  uuid,
  deliverable_id                uuid,                 -- the APPROVED deliverable that justifies the release
  dispute_id                    uuid,                 -- FK added in module 11
  amount                        money_amount NOT NULL CHECK (amount > 0),
  currency                      currency_code NOT NULL,
  status                        release_status NOT NULL DEFAULT 'requested',
  requested_by_member_id        uuid REFERENCES org_members(id),   -- the releaser
  approved_deliverable_by_member_id uuid REFERENCES org_members(id),-- snapshot of who approved the work
  release_limit_snapshot        money_amount,
  requires_second_approval      boolean NOT NULL DEFAULT false,
  second_approver_member_id     uuid REFERENCES org_members(id),   -- Finance or Brand Manager
  second_approval_request_id    uuid REFERENCES approval_requests(id),
  second_approved_at            timestamptz,
  payee_payout_account_id       uuid NOT NULL,        -- must equal deals.payee_payout_account_id (composite FK below)
  step_up_event_id              uuid REFERENCES step_up_events(id),
  provider_ref                  text,
  paid_at                       timestamptz,
  failure_reason                text,
  created_at                    timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (hold_id, deal_id)           REFERENCES payment_holds(id, deal_id),
  FOREIGN KEY (deal_id, milestone_id)      REFERENCES milestones(deal_id, id),
  FOREIGN KEY (deal_id, deliverable_id)    REFERENCES deliverables(deal_id, id),
  -- Funds go ONLY to the payee fixed in the signed contract. A manager can never redirect them.
  FOREIGN KEY (deal_id, payee_payout_account_id) REFERENCES deals(id, payee_payout_account_id),
  CHECK (release_kind <> 'milestone_approval' OR (deliverable_id IS NOT NULL AND requested_by_member_id IS NOT NULL AND approved_deliverable_by_member_id IS NOT NULL)),
  CHECK (release_kind <> 'dispute_resolution' OR dispute_id IS NOT NULL),
  CHECK (NOT requires_second_approval OR second_approver_member_id IS DISTINCT FROM requested_by_member_id),
  CHECK (NOT requires_second_approval OR second_approver_member_id IS DISTINCT FROM approved_deliverable_by_member_id),
  CHECK (NOT requires_second_approval OR status IN ('requested','pending_second_approval','cancelled','failed')
         OR (second_approver_member_id IS NOT NULL AND second_approved_at IS NOT NULL)),
  CHECK (status <> 'paid' OR paid_at IS NOT NULL)
);
CREATE INDEX idx_releases_deal ON payment_releases(deal_id, status);
CREATE UNIQUE INDEX uq_release_per_milestone ON payment_releases(deal_id, milestone_id)
  WHERE milestone_id IS NOT NULL AND release_kind = 'milestone_approval' AND status NOT IN ('cancelled','failed');

CREATE TABLE payment_refunds (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_id               uuid NOT NULL,
  hold_id               uuid NOT NULL,
  amount                money_amount NOT NULL CHECK (amount > 0),
  currency              currency_code NOT NULL,
  reason                refund_reason NOT NULL,
  status                refund_status NOT NULL DEFAULT 'requested',
  dispute_id            uuid,                       -- FK added in module 11
  requested_by_member_id uuid REFERENCES org_members(id),
  approved_by_member_id  uuid REFERENCES org_members(id),       -- Finance handles refunds
  provider_ref          text,
  refunded_at           timestamptz,
  failure_reason        text,
  created_at            timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (hold_id, deal_id) REFERENCES payment_holds(id, deal_id),
  CHECK (status <> 'refunded' OR refunded_at IS NOT NULL),
  CHECK (reason <> 'dispute_resolved' OR dispute_id IS NOT NULL)
);

-- Append-only money ledger: balances are derived, never edited (see v_deal_balances)
CREATE TABLE payment_ledger (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  deal_id        uuid NOT NULL REFERENCES deals(id),
  hold_id        uuid REFERENCES payment_holds(id),
  release_id     uuid REFERENCES payment_releases(id),
  refund_id      uuid REFERENCES payment_refunds(id),
  entry_type     ledger_entry_type NOT NULL,
  direction      text NOT NULL CHECK (direction IN ('in','out')),    -- in = into the protected hold, out = leaves it
  amount         money_amount NOT NULL CHECK (amount > 0),
  currency       currency_code NOT NULL,
  provider_ref   text,
  note           text,
  created_at     timestamptz NOT NULL DEFAULT now(),
  CHECK ((entry_type = 'hold_authorized' AND direction = 'in'  AND hold_id IS NOT NULL)
      OR (entry_type = 'release'         AND direction = 'out' AND release_id IS NOT NULL)
      OR (entry_type = 'refund'          AND direction = 'out' AND refund_id IS NOT NULL)
      OR (entry_type IN ('hold_failed','adjustment'))),
  CHECK (num_nonnulls(release_id, refund_id) <= 1)
);
CREATE INDEX idx_ledger_deal ON payment_ledger(deal_id, created_at);
