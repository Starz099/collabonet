-- Deal room (company side): contract terms, deliverable files and extensions, refunds and invoices.
-- Limits, option lists and defaults live here and reach the UI through GET /api/v1/deal-room/config.

-- A fresh verification is needed for a final reject and for approving a refund.
ALTER TYPE step_up_purpose ADD VALUE IF NOT EXISTS 'deliverable_reject';
ALTER TYPE step_up_purpose ADD VALUE IF NOT EXISTS 'refund_approve';

CREATE TABLE deal_room_settings (
  singleton                    boolean PRIMARY KEY DEFAULT true CHECK (singleton),
  max_exclusivity_days         integer NOT NULL DEFAULT 365 CHECK (max_exclusivity_days > 0),
  max_cancellation_fee_percent numeric(5,2) NOT NULL DEFAULT 50 CHECK (max_cancellation_fee_percent BETWEEN 0 AND 100),
  default_disclosure_required  boolean NOT NULL DEFAULT true,
  disclosure_options           jsonb NOT NULL DEFAULT '["#ad","#sponsored","Paid partnership label"]',
  max_extension_days           integer NOT NULL DEFAULT 30 CHECK (max_extension_days > 0),
  max_extensions_per_deliverable integer NOT NULL DEFAULT 3 CHECK (max_extensions_per_deliverable > 0),
  min_reason_length            integer NOT NULL DEFAULT 10 CHECK (min_reason_length >= 0),
  max_files_per_submission     integer NOT NULL DEFAULT 10 CHECK (max_files_per_submission > 0),
  upload_url_seconds           integer NOT NULL DEFAULT 300 CHECK (upload_url_seconds > 0),
  upload_expires_hours         integer NOT NULL DEFAULT 24 CHECK (upload_expires_hours > 0),
  download_url_seconds         integer NOT NULL DEFAULT 60 CHECK (download_url_seconds > 0),
  upload_limits_mb             jsonb NOT NULL DEFAULT '{"image/jpeg":10,"image/png":10,"image/webp":10,"image/gif":10,"application/pdf":25,"video/mp4":100,"video/webm":100,"audio/mpeg":15,"audio/mp4":15,"audio/ogg":15}',
  assignable_participant_roles jsonb NOT NULL DEFAULT '["approver","watcher","participant"]',
  refund_request_reasons       jsonb NOT NULL DEFAULT '["deal_cancelled","remaining_balance"]',
  invoice_prefix               text NOT NULL DEFAULT 'INV' CHECK (invoice_prefix ~ '^[A-Z0-9]{2,8}$'),
  activity_page_size           integer NOT NULL DEFAULT 50 CHECK (activity_page_size BETWEEN 1 AND 200),
  updated_at                   timestamptz NOT NULL DEFAULT now()
);
INSERT INTO deal_room_settings DEFAULT VALUES;

-- Contract terms added in this revision (section 19.6). NULL means the term was not agreed.
ALTER TABLE contract_versions
  ADD COLUMN exclusivity_text            text,
  ADD COLUMN exclusivity_days            integer CHECK (exclusivity_days IS NULL OR exclusivity_days > 0),
  ADD COLUMN disclosure_required         boolean NOT NULL DEFAULT true,
  ADD COLUMN disclosure_text             text,
  ADD COLUMN cancellation_fee_percent    numeric(5,2) CHECK (cancellation_fee_percent IS NULL OR cancellation_fee_percent BETWEEN 0 AND 100),
  ADD COLUMN cancellation_terms_text     text,
  ADD COLUMN is_confidential             boolean NOT NULL DEFAULT false;

-- Files a creator attaches to a deliverable. A draft stays private to the creator side until a submission uses it.
CREATE TABLE deliverable_uploads (
  file_id              uuid PRIMARY KEY REFERENCES files(id),
  deal_id              uuid NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
  deliverable_id       uuid NOT NULL REFERENCES deliverables(id) ON DELETE CASCADE,
  uploaded_by_user_id  uuid NOT NULL REFERENCES users(id),
  note                 text,
  expires_at           timestamptz NOT NULL,
  completed_at         timestamptz,
  submission_id        uuid REFERENCES deliverable_submissions(id),
  discarded_at         timestamptz,
  created_at           timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_deliverable_uploads_item ON deliverable_uploads(deliverable_id, created_at);

CREATE TABLE deliverable_extension_requests (
  id                        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  deal_id                   uuid NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
  deliverable_id            uuid NOT NULL REFERENCES deliverables(id) ON DELETE CASCADE,
  requested_by_user_id      uuid NOT NULL REFERENCES users(id),
  requested_by_party        party_side NOT NULL,
  requested_via_manager_id  uuid REFERENCES creator_managers(id),
  current_due_at            timestamptz,
  proposed_due_at           timestamptz NOT NULL,
  reason                    text NOT NULL,
  status                    text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','accepted','declined','withdrawn')),
  decided_by_user_id        uuid REFERENCES users(id),
  decided_at                timestamptz,
  decision_note             text,
  created_at                timestamptz NOT NULL DEFAULT now(),
  CHECK (status = 'pending' OR decided_at IS NOT NULL)
);
CREATE UNIQUE INDEX uq_extension_one_pending ON deliverable_extension_requests(deliverable_id) WHERE status = 'pending';
CREATE INDEX idx_extension_deal ON deliverable_extension_requests(deal_id, created_at);

-- Refund requests are decided on the refund row itself.
ALTER TABLE payment_refunds
  ADD COLUMN request_note   text,
  ADD COLUMN decision_note  text,
  ADD COLUMN decided_at     timestamptz;

-- Invoices and receipts are records of what the ledger holds. No payment provider is called.
CREATE SEQUENCE payment_invoice_seq START 1000;
CREATE TABLE payment_invoices (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  invoice_number  text NOT NULL UNIQUE,
  deal_id         uuid NOT NULL REFERENCES deals(id),
  release_id      uuid UNIQUE REFERENCES payment_releases(id),
  refund_id       uuid UNIQUE REFERENCES payment_refunds(id),
  kind            text NOT NULL CHECK (kind IN ('release_receipt','refund_receipt')),
  amount          money_amount NOT NULL CHECK (amount > 0),
  currency        currency_code NOT NULL,
  issued_at       timestamptz NOT NULL DEFAULT now(),
  CHECK (num_nonnulls(release_id, refund_id) = 1)
);
CREATE INDEX idx_invoices_deal ON payment_invoices(deal_id, issued_at);

-- A reviewer can finally reject a deliverable once its revision rounds are used.
INSERT INTO state_transitions(machine, from_state, to_state) VALUES ('deliverable','under_review','rejected') ON CONFLICT DO NOTHING;

ALTER TABLE deliverables
  ADD COLUMN rejected_reason text,
  ADD COLUMN rejected_by_member_id uuid REFERENCES org_members(id);
