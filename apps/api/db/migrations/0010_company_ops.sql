-- Company operations: dispute evidence files, review replies and abuse reports, approval policy,
-- calendar editing and the draft/publish company portfolio.
-- Every limit, option list and default below is data. The API reads them and sends them to the UI.

-- ---------- upload rules (dispute evidence, portfolio media) ---------------------------------
CREATE TABLE upload_purposes (
  purpose          text PRIMARY KEY CHECK (purpose ~ '^[a-z][a-z0-9_]*$'),
  label            text NOT NULL,
  max_files        integer NOT NULL CHECK (max_files > 0),   -- per dispute or per portfolio
  url_ttl_minutes  integer NOT NULL DEFAULT 5 CHECK (url_ttl_minutes > 0),
  expires_hours    integer NOT NULL DEFAULT 24 CHECK (expires_hours > 0)
);
CREATE TABLE upload_rules (
  purpose    text NOT NULL REFERENCES upload_purposes(purpose) ON DELETE CASCADE,
  mime_type  text NOT NULL,
  max_mb     integer NOT NULL CHECK (max_mb > 0),
  PRIMARY KEY (purpose, mime_type)
);
INSERT INTO upload_purposes(purpose, label, max_files) VALUES
  ('dispute_evidence', 'Dispute evidence', 25),
  ('portfolio_media', 'Portfolio media', 60);
INSERT INTO upload_rules(purpose, mime_type, max_mb) VALUES
  ('dispute_evidence', 'image/jpeg', 10), ('dispute_evidence', 'image/png', 10), ('dispute_evidence', 'image/webp', 10),
  ('dispute_evidence', 'application/pdf', 25), ('dispute_evidence', 'video/mp4', 100), ('dispute_evidence', 'audio/mpeg', 15),
  ('portfolio_media', 'image/jpeg', 10), ('portfolio_media', 'image/png', 10), ('portfolio_media', 'image/webp', 10),
  ('portfolio_media', 'video/mp4', 100);

-- A prepared upload. It becomes evidence or portfolio media once, and only for the dispute or company it was made for.
CREATE TABLE file_uploads (
  file_id       uuid PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
  purpose       text NOT NULL REFERENCES upload_purposes(purpose),
  org_id        uuid REFERENCES organizations(id) ON DELETE CASCADE,
  dispute_id    uuid REFERENCES disputes(id) ON DELETE CASCADE,
  uploaded_by   uuid NOT NULL REFERENCES users(id),
  expires_at    timestamptz NOT NULL,
  completed_at  timestamptz,
  consumed_at   timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now(),
  CHECK ((purpose = 'dispute_evidence') = (dispute_id IS NOT NULL))
);
CREATE INDEX idx_file_uploads_dispute ON file_uploads(dispute_id) WHERE dispute_id IS NOT NULL;
CREATE INDEX idx_file_uploads_org ON file_uploads(org_id, purpose) WHERE org_id IS NOT NULL;

-- ---------- dispute evidence: links and file notes ----------------------------------------------
ALTER TABLE dispute_evidence ADD COLUMN note text;

-- ---------- reviews: public reply and abuse reports ---------------------------------------------
CREATE TABLE review_replies (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  review_id           uuid NOT NULL UNIQUE REFERENCES reviews(id) ON DELETE CASCADE,
  org_id              uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  body                text NOT NULL CHECK (length(btrim(body)) > 0),
  posted_by_member_id uuid NOT NULL,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, posted_by_member_id) REFERENCES org_members(org_id, id)
);
CREATE TABLE review_report_reasons (
  code        text PRIMARY KEY CHECK (code ~ '^[a-z][a-z0-9_]*$'),
  label       text NOT NULL,
  sort_order  integer NOT NULL DEFAULT 0
);
INSERT INTO review_report_reasons(code, label, sort_order) VALUES
  ('false_claims', 'Contains false claims', 1), ('harassment', 'Harassment or hate', 2),
  ('private_info', 'Shares private information', 3), ('not_a_collaboration', 'Not about a real collaboration', 4),
  ('other', 'Something else', 9);
CREATE TABLE review_abuse_reports (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  review_id             uuid NOT NULL REFERENCES reviews(id) ON DELETE CASCADE,
  org_id                uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  reported_by_member_id uuid NOT NULL,
  reason_code           text NOT NULL REFERENCES review_report_reasons(code),
  details               text,
  status                text NOT NULL DEFAULT 'open' CHECK (status IN ('open','upheld','dismissed')),
  created_at            timestamptz NOT NULL DEFAULT now(),
  resolved_at           timestamptz,
  UNIQUE (review_id, org_id),
  FOREIGN KEY (org_id, reported_by_member_id) REFERENCES org_members(org_id, id)
);

-- ---------- approval policy -----------------------------------------------------------------
-- What each kind of request is, who may decide it, and its defaults. A company overrides them in org_approval_policies.
CREATE TABLE approval_policy_types (
  approval_type      approval_type PRIMARY KEY,
  label              text NOT NULL,
  decide_permission  text NOT NULL REFERENCES permissions(key),
  amount_based       boolean NOT NULL DEFAULT false,
  default_enabled    boolean NOT NULL DEFAULT true,
  default_threshold  numeric(14,2) CHECK (default_threshold IS NULL OR default_threshold >= 0),
  default_escalation numeric(14,2) CHECK (default_escalation IS NULL OR default_escalation >= 0),
  sort_order         integer NOT NULL DEFAULT 0,
  CHECK (amount_based OR (default_threshold IS NULL AND default_escalation IS NULL))
);
INSERT INTO approval_policy_types(approval_type, label, decide_permission, amount_based, default_threshold,
                                  default_escalation, sort_order) VALUES
  ('brief_publish', 'Briefs over their budget cap', 'org.approvals.brief_publish.decide', true, 0, NULL, 1),
  ('event_publish', 'Events', 'org.approvals.event_publish.decide', false, NULL, NULL, 2),
  ('contract_send', 'Contracts over the sender''s limit', 'org.approvals.contract_send.decide', true, 0, NULL, 3),
  ('release_second_approval', 'Second approval for releases', 'org.approvals.release.decide', true, 0, NULL, 4);

CREATE TABLE org_approval_policies (
  org_id               uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  approval_type        approval_type NOT NULL REFERENCES approval_policy_types(approval_type),
  enabled              boolean NOT NULL,
  threshold_amount     numeric(14,2) CHECK (threshold_amount IS NULL OR threshold_amount >= 0),   -- needs approval above this
  escalation_amount    numeric(14,2) CHECK (escalation_amount IS NULL OR escalation_amount >= 0), -- above this only company-wide approvers decide
  updated_by_member_id uuid,
  updated_at           timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (org_id, approval_type),
  FOREIGN KEY (org_id, updated_by_member_id) REFERENCES org_members(org_id, id),
  CHECK (escalation_amount IS NULL OR threshold_amount IS NULL OR escalation_amount >= threshold_amount)
);

-- ---------- calendar ------------------------------------------------------------------------
CREATE TABLE calendar_kind_settings (
  kind          calendar_kind PRIMARY KEY,
  label         text NOT NULL,
  user_editable boolean NOT NULL,   -- manual entries only; system rows follow their deal, brief or event
  sort_order    integer NOT NULL DEFAULT 0
);
INSERT INTO calendar_kind_settings(kind, label, user_editable, sort_order) VALUES
  ('manual', 'Task', true, 1), ('reminder', 'Reminder', true, 2), ('event', 'Event', false, 3),
  ('brief_deadline', 'Brief deadline', false, 4), ('deliverable_due', 'Deliverable due', false, 5),
  ('milestone_due', 'Milestone due', false, 6);
ALTER TABLE calendar_entries ADD COLUMN updated_at timestamptz, ADD COLUMN updated_by_user_id uuid REFERENCES users(id);

-- ---------- portfolio: draft and publish --------------------------------------------------------
-- Which permission edits each kind of section, and how many a company may have.
CREATE TABLE portfolio_section_kinds (
  kind             text PRIMARY KEY CHECK (kind ~ '^[a-z][a-z0-9_]*$'),
  label            text NOT NULL,
  scope            text NOT NULL CHECK (scope IN ('organization','branch')),
  edit_permission  text NOT NULL REFERENCES permissions(key),
  max_sections     integer NOT NULL CHECK (max_sections > 0),   -- per company, or per branch for branch scope
  max_media        integer NOT NULL CHECK (max_media >= 0),     -- per section
  allows_creator   boolean NOT NULL DEFAULT false,              -- may feature a creator, with that creator's consent
  sort_order       integer NOT NULL DEFAULT 0
);
INSERT INTO portfolio_section_kinds(kind, label, scope, edit_permission, max_sections, max_media, allows_creator, sort_order) VALUES
  ('gallery', 'Gallery', 'organization', 'org.portfolio.media.edit', 1, 24, false, 1),
  ('case_study', 'Case study', 'organization', 'org.portfolio.case_studies.edit', 12, 8, true, 2),
  ('about', 'About this branch', 'branch', 'org.portfolio.branch_section.edit', 1, 6, false, 3),
  ('past_campaigns', 'Past campaigns', 'branch', 'org.portfolio.branch_section.edit', 6, 6, false, 4),
  ('what_we_look_for', 'What we look for', 'branch', 'org.portfolio.branch_section.edit', 1, 0, false, 5);

CREATE TABLE org_portfolio_drafts (
  org_id               uuid PRIMARY KEY REFERENCES organizations(id) ON DELETE CASCADE,
  changes              jsonb NOT NULL DEFAULT '{}'::jsonb,   -- unpublished changes to the company page basics
  updated_by_member_id uuid,
  updated_at           timestamptz NOT NULL DEFAULT now(),
  last_published_at    timestamptz,
  last_published_by_member_id uuid,
  FOREIGN KEY (org_id, updated_by_member_id) REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, last_published_by_member_id) REFERENCES org_members(org_id, id)
);

ALTER TABLE org_portfolio_sections
  ADD COLUMN draft            jsonb,                     -- unpublished title, body and order of a section already live
  ADD COLUMN removal_pending  boolean NOT NULL DEFAULT false,
  ADD COLUMN creator_id       uuid REFERENCES creators(id),
  ADD COLUMN consent_status   text CHECK (consent_status IN ('pending','granted','declined')),
  ADD COLUMN consent_responded_at timestamptz,
  ADD COLUMN published_at     timestamptz,
  ADD CONSTRAINT portfolio_consent_needs_creator CHECK ((creator_id IS NULL) = (consent_status IS NULL));
ALTER TABLE org_portfolio_sections ALTER COLUMN is_published SET DEFAULT false;
UPDATE org_portfolio_sections SET published_at = created_at WHERE is_published;
ALTER TABLE org_portfolio_media
  ADD COLUMN is_published    boolean NOT NULL DEFAULT false,
  ADD COLUMN removal_pending boolean NOT NULL DEFAULT false;
UPDATE org_portfolio_media SET is_published = true;
CREATE INDEX idx_portfolio_sections_org ON org_portfolio_sections(org_id, branch_id);
