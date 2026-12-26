-- What an agency sees of its creator (collabonet-flow-v3 section 15A.6). Four switches per representation, set by the
-- creator, all off until the creator turns them on. Chat, payout, tax, identity and private notes are never shared:
-- no switch covers them and the agency endpoints do not select them.

ALTER TABLE agency_representations
  ADD COLUMN share_opportunities boolean NOT NULL DEFAULT false,
  ADD COLUMN share_deal_status   boolean NOT NULL DEFAULT false,
  ADD COLUMN share_deal_terms    boolean NOT NULL DEFAULT false,
  ADD COLUMN share_amounts       boolean NOT NULL DEFAULT false,
  ADD COLUMN visibility_changed_at timestamptz,
  -- The switches follow the permission chain: terms need status, amounts need terms.
  ADD CONSTRAINT agency_visibility_chain CHECK (
    (NOT share_deal_terms OR share_deal_status) AND (NOT share_amounts OR share_deal_terms));

-- Wording and rules for each switch, so the creator screen and the agency screens read them from here.
CREATE TABLE agency_visibility_switches (
  key            text PRIMARY KEY CHECK (key IN ('share_opportunities','share_deal_status','share_deal_terms','share_amounts')),
  label          text NOT NULL,
  shows          text NOT NULL,
  never_includes text NOT NULL,
  requires_key   text REFERENCES agency_visibility_switches(key),
  permission_key text NOT NULL REFERENCES permissions(key),   -- the agency staffer's key that opens it
  sort_order     integer NOT NULL
);
INSERT INTO agency_visibility_switches(key, label, shows, never_includes, requires_key, permission_key, sort_order) VALUES
  ('share_opportunities', 'Opportunities', 'Invites received and applications sent', 'Message text', NULL,
   'org.talent.opportunities.view', 1),
  ('share_deal_status', 'Deal status', 'Brand, title, status and due dates', 'Terms and amounts', NULL,
   'org.talent.deals.view_status', 2),
  ('share_deal_terms', 'Deal terms', 'Contract terms and deliverables', 'Files and amounts', 'share_deal_status',
   'org.talent.deals.view_terms', 3),
  ('share_amounts', 'Amounts', 'Deal values and release status', 'Payout account, tax and earnings outside these deals',
   'share_deal_terms', 'org.talent.deals.view_amounts', 4);

-- The creator can see what the agency was told to look at, and when it last changed.
CREATE INDEX idx_representations_visible ON agency_representations(agency_org_id, creator_id) WHERE status = 'active';
