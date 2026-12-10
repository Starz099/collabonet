-- =====================================================================
-- 11  Disputes (AI mediator, then human panel) and two-way reviews
-- Covers: section 15, section 16 (referenced), principle 6, flaw B9, C7
-- =====================================================================

CREATE TABLE disputes (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_id               uuid NOT NULL,
  org_id                uuid NOT NULL,
  creator_id            uuid NOT NULL,
  deliverable_id        uuid,
  reason                dispute_reason NOT NULL,
  status                dispute_status NOT NULL DEFAULT 'pending_confirmation',
  raised_by_party       party_side NOT NULL,
  -- Raising freezes money, so it needs authority: deal owner / manager REQUESTS, authorized person CONFIRMS
  requested_by_user_id  uuid NOT NULL REFERENCES users(id),
  requested_via_manager_id uuid REFERENCES creator_managers(id),
  requested_at          timestamptz NOT NULL DEFAULT now(),
  confirmed_by_user_id  uuid REFERENCES users(id),
  confirm_step_up_event_id uuid REFERENCES step_up_events(id),
  confirmed_at          timestamptz,                  -- funds are frozen from this moment
  amount_in_dispute     money_amount,
  evidence_opens_at     timestamptz,
  evidence_closes_at    timestamptz,
  resolved_at           timestamptz,
  cancelled_at          timestamptz,
  created_at            timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, deal_id),
  FOREIGN KEY (deal_id, org_id, creator_id) REFERENCES deals(id, org_id, creator_id),
  FOREIGN KEY (deal_id, deliverable_id) REFERENCES deliverables(deal_id, id),
  CHECK (status IN ('pending_confirmation','cancelled') OR (confirmed_by_user_id IS NOT NULL AND confirmed_at IS NOT NULL
         AND evidence_opens_at IS NOT NULL AND evidence_closes_at IS NOT NULL)),
  CHECK (evidence_closes_at IS NULL OR evidence_closes_at > evidence_opens_at),
  CHECK (status <> 'resolved' OR resolved_at IS NOT NULL),
  CHECK (status <> 'cancelled' OR cancelled_at IS NOT NULL),
  CHECK (requested_via_manager_id IS NULL OR raised_by_party = 'creator')
);
CREATE UNIQUE INDEX uq_one_open_dispute ON disputes(deal_id) WHERE status NOT IN ('resolved','cancelled');
CREATE INDEX idx_disputes_status ON disputes(status, evidence_closes_at);

ALTER TABLE payment_releases ADD CONSTRAINT releases_dispute_fk FOREIGN KEY (dispute_id, deal_id) REFERENCES disputes(id, deal_id);
ALTER TABLE payment_refunds  ADD CONSTRAINT refunds_dispute_fk  FOREIGN KEY (dispute_id, deal_id) REFERENCES disputes(id, deal_id);

CREATE TABLE dispute_evidence (
  id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  dispute_id              uuid NOT NULL REFERENCES disputes(id) ON DELETE CASCADE,
  party                   party_side NOT NULL,
  kind                    evidence_kind NOT NULL,
  submitted_by_user_id    uuid NOT NULL REFERENCES users(id),
  submitted_via_manager_id uuid REFERENCES creator_managers(id),     -- Operator scope may prepare evidence
  statement               text,
  file_id                 uuid REFERENCES files(id),
  url                     text,
  chat_message_id         uuid REFERENCES chat_messages(id),
  submission_id           uuid REFERENCES deliverable_submissions(id),
  created_at              timestamptz NOT NULL DEFAULT now(),
  CHECK ((kind = 'statement' AND statement IS NOT NULL)
      OR (kind = 'file' AND file_id IS NOT NULL)
      OR (kind = 'link' AND url IS NOT NULL)
      OR (kind = 'chat_reference' AND chat_message_id IS NOT NULL)
      OR (kind = 'deliverable_reference' AND submission_id IS NOT NULL))
);
CREATE INDEX idx_evidence_dispute ON dispute_evidence(dispute_id, party);

-- AI mediator output: compliance score for each party plus a recommended outcome
CREATE TABLE dispute_ai_assessments (
  id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  dispute_id               uuid NOT NULL REFERENCES disputes(id) ON DELETE CASCADE,
  run_no                   integer NOT NULL DEFAULT 1,
  model                    text NOT NULL,
  brand_score              score_0_100 NOT NULL,
  creator_score            score_0_100 NOT NULL,
  recommended_outcome      dispute_outcome NOT NULL,
  recommended_creator_share percentage,
  confidence               numeric(4,3) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
  auto_eligible            boolean NOT NULL,         -- confidence high AND amount under limit, otherwise straight to the panel
  rationale                text NOT NULL,
  inputs                   jsonb NOT NULL,           -- refs + hashes: contract snapshot, submissions, change requests, chat range, evidence ids, audit range
  created_at               timestamptz NOT NULL DEFAULT now(),
  UNIQUE (dispute_id, run_no),
  UNIQUE (id, dispute_id),
  CHECK (recommended_outcome <> 'split' OR recommended_creator_share IS NOT NULL)
);

-- Accept / reject of the AI recommendation: Brand Manager/Owner (or Branch Manager within limit); creator ONLY
CREATE TABLE dispute_party_responses (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  assessment_id       uuid NOT NULL,
  dispute_id          uuid NOT NULL,
  party               party_side NOT NULL,
  decision            response_decision NOT NULL,
  decided_by_user_id  uuid NOT NULL REFERENCES users(id),
  step_up_event_id    uuid REFERENCES step_up_events(id),
  reason              text,
  decided_at          timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (assessment_id, dispute_id) REFERENCES dispute_ai_assessments(id, dispute_id) ON DELETE CASCADE,
  UNIQUE (assessment_id, party)
);

CREATE TABLE dispute_panel_members (
  dispute_id       uuid NOT NULL REFERENCES disputes(id) ON DELETE CASCADE,
  staff_user_id    uuid NOT NULL REFERENCES platform_staff(user_id),
  assigned_at      timestamptz NOT NULL DEFAULT now(),
  vote             panel_vote,
  creator_share    percentage,
  rationale        text,
  voted_at         timestamptz,
  PRIMARY KEY (dispute_id, staff_user_id),
  CHECK (vote IS NULL OR voted_at IS NOT NULL),
  CHECK (vote IS DISTINCT FROM 'split' OR creator_share IS NOT NULL)
);

-- Final outcome, applied automatically (funds moved, deliverable status set, deal resolved)
CREATE TABLE dispute_resolutions (
  id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  dispute_id              uuid NOT NULL UNIQUE REFERENCES disputes(id),
  decided_via             outcome_decided_via NOT NULL,
  assessment_id           uuid REFERENCES dispute_ai_assessments(id),
  outcome                 dispute_outcome NOT NULL,
  creator_share           percentage,
  creator_amount          money_amount,
  brand_refund_amount     money_amount,
  decision_note           text,
  decided_at              timestamptz NOT NULL DEFAULT now(),
  applied_at              timestamptz,
  CHECK (decided_via <> 'both_accepted_ai' OR assessment_id IS NOT NULL),
  CHECK (outcome <> 'split' OR creator_share IS NOT NULL),
  CHECK (outcome <> 'resume_work' OR (creator_amount IS NULL AND brand_refund_amount IS NULL))
);

-- ---------- reviews: both ways, revealed together ----------------------
CREATE TABLE review_cycles (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_id        uuid REFERENCES deals(id),
  event_id       uuid REFERENCES events(id),
  creator_id     uuid NOT NULL REFERENCES creators(id),
  org_id         uuid NOT NULL REFERENCES organizations(id),
  branch_id      uuid REFERENCES org_branches(id),
  opens_at       timestamptz NOT NULL DEFAULT now(),
  closes_at      timestamptz NOT NULL,
  revealed_at    timestamptz,                         -- reviews are visible only when this is set
  created_at     timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, creator_id, org_id),
  CHECK ((deal_id IS NOT NULL) <> (event_id IS NOT NULL)),
  CHECK (closes_at > opens_at)
);
CREATE UNIQUE INDEX uq_cycle_deal ON review_cycles(deal_id) WHERE deal_id IS NOT NULL;
CREATE UNIQUE INDEX uq_cycle_event_creator ON review_cycles(event_id, creator_id) WHERE event_id IS NOT NULL;

CREATE TABLE reviews (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  cycle_id            uuid NOT NULL,
  creator_id          uuid NOT NULL,
  org_id              uuid NOT NULL,
  branch_id           uuid REFERENCES org_branches(id),
  direction           review_direction NOT NULL,
  status              review_status NOT NULL DEFAULT 'draft',
  -- Authors are accountable internally but NEVER public (B9): reviews belong to Brand + branch / creator.
  author_user_id      uuid NOT NULL REFERENCES users(id),
  author_member_id    uuid REFERENCES org_members(id),            -- brand side: the deal owner
  drafted_via_manager_id uuid REFERENCES creator_managers(id),    -- manager can draft; only the creator submits
  overall_rating      rating_1_5,
  body                text,
  submitted_at        timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  UNIQUE (cycle_id, direction),
  FOREIGN KEY (cycle_id, creator_id, org_id) REFERENCES review_cycles(id, creator_id, org_id),
  CHECK ((direction = 'brand_to_creator' AND author_member_id IS NOT NULL)
      OR (direction = 'creator_to_brand' AND author_member_id IS NULL)),
  CHECK (status = 'draft' OR (overall_rating IS NOT NULL AND submitted_at IS NOT NULL))
);
CREATE TABLE review_ratings (
  review_id   uuid NOT NULL REFERENCES reviews(id) ON DELETE CASCADE,
  dimension   text NOT NULL CHECK (dimension IN ('communication','quality','timeliness','professionalism','payment','brief_clarity')),
  score       rating_1_5 NOT NULL,
  PRIMARY KEY (review_id, dimension)
);

-- Private feedback to the platform. Never visible to a creator's manager.
CREATE TABLE platform_feedback (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id      uuid NOT NULL REFERENCES users(id),
  party        party_side NOT NULL,
  creator_id   uuid REFERENCES creators(id),
  org_id       uuid REFERENCES organizations(id),
  deal_id      uuid REFERENCES deals(id),
  rating       rating_1_5,
  body         text NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now()
);

-- B9: creators report staff conduct privately to the Brand Manager and the platform
CREATE TABLE staff_conduct_reports (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id               uuid NOT NULL REFERENCES organizations(id),
  creator_id           uuid NOT NULL REFERENCES creators(id),
  deal_id              uuid REFERENCES deals(id),
  reported_member_id   uuid NOT NULL REFERENCES org_members(id),
  reported_by_user_id  uuid NOT NULL REFERENCES users(id),
  body                 text NOT NULL,
  status               conduct_report_status NOT NULL DEFAULT 'open',
  handled_by_user_id   uuid REFERENCES users(id),
  handled_at           timestamptz,
  created_at           timestamptz NOT NULL DEFAULT now()
);
