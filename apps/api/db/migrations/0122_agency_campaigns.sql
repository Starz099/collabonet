-- Agency campaigns (collabonet-flow-v3 section 15A): brand-agency links, mandates, creator slots, agency chat threads and
-- who may see a brief. Numbered 0122 because 0008 and 0009 were taken by earlier work (see 0120).
--
-- This file runs in the same transaction as every other pending migration. PostgreSQL does not let a transaction use an
-- enum value it has just added, so nothing below uses 'agency', 'brand_agency', 'agency_link' or 'campaign_approval' as an
-- enum literal. Constraints and indexes compare the column cast to text, or test agency_org_id IS NOT NULL.
-- (The design doc's thread index, WHERE thread_type = 'brand_agency', would fail for that reason.)
--
-- Agency-sourced deals keep deal_source 'brief' and carry deals.source_mandate_id. That keeps the existing deals source
-- check intact and avoids a seventh enum value that nothing would read.

ALTER TYPE party_side         ADD VALUE IF NOT EXISTS 'agency';
ALTER TYPE thread_type        ADD VALUE IF NOT EXISTS 'brand_agency';
ALTER TYPE thread_origin_type ADD VALUE IF NOT EXISTS 'agency_link';
ALTER TYPE thread_origin_type ADD VALUE IF NOT EXISTS 'campaign_approval';

INSERT INTO agency_rules(key, value, description) VALUES
  ('approach_cooldown_days',       30, 'After a brand declines an approach, the agency cannot approach again for this many days'),
  ('campaign_invite_expiry_days',   7, 'A campaign invite that the creator does not answer expires after this many days'),
  ('brief_invite_expiry_days',     14, 'A brand invitation to pitch on a brief expires after this many days');

-- ----------------------------------------------------------------------------- settings
ALTER TABLE creators ADD COLUMN open_to_campaign_invites boolean NOT NULL DEFAULT false;
ALTER TABLE briefs ADD COLUMN audience text NOT NULL DEFAULT 'open'
  CONSTRAINT briefs_audience_check CHECK (audience IN ('open','invited_only','creators_only'));
ALTER TABLE org_settings ADD COLUMN accepts_agency_approaches boolean NOT NULL DEFAULT false;

-- ----------------------------------------------------------------------------- brand-agency links
CREATE TABLE brand_agency_links (
  id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_org_id            uuid NOT NULL REFERENCES organizations(id),
  agency_org_id           uuid NOT NULL REFERENCES organizations(id),
  brand_owner_member_id   uuid REFERENCES org_members(id),      -- the brand's person for this agency
  agency_lead_member_id   uuid REFERENCES org_members(id),      -- the agency's account lead for this brand (R9)
  status                  text NOT NULL CHECK (status IN ('requested','linked','declined','ended','blocked')),
  approach_message        text,
  requested_by_user_id    uuid NOT NULL REFERENCES users(id),
  decided_by_user_id      uuid REFERENCES users(id),
  decided_at              timestamptz,
  ended_at                timestamptz,
  ended_by                text CHECK (ended_by IN ('brand','agency','system')),
  created_at              timestamptz NOT NULL DEFAULT now(),
  updated_at              timestamptz NOT NULL DEFAULT now(),
  UNIQUE (brand_org_id, agency_org_id),
  CHECK (brand_org_id <> agency_org_id),
  CHECK (status <> 'linked' OR brand_owner_member_id IS NOT NULL)
);
CREATE INDEX idx_links_agency ON brand_agency_links(agency_org_id, status);
CREATE INDEX idx_links_brand ON brand_agency_links(brand_org_id, status);

-- A brand's invitation to an agency to pitch on one brief (route C).
CREATE TABLE agency_brief_invites (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_org_id       uuid NOT NULL,
  brief_id           uuid NOT NULL,
  agency_org_id      uuid NOT NULL REFERENCES organizations(id),
  link_id            uuid NOT NULL REFERENCES brand_agency_links(id),
  invited_by_member_id uuid NOT NULL REFERENCES org_members(id),
  message            text,
  status             text NOT NULL CHECK (status IN ('invited','accepted','declined','withdrawn','expired')),
  expires_at         timestamptz NOT NULL,
  responded_at       timestamptz,
  created_at         timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (brand_org_id, brief_id) REFERENCES briefs(org_id, id)
);
CREATE UNIQUE INDEX uq_brief_invite_open ON agency_brief_invites(brief_id, agency_org_id) WHERE status = 'invited';

-- ----------------------------------------------------------------------------- mandates (pitches) and fee terms
CREATE TABLE agency_mandates (
  id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  link_id                uuid NOT NULL REFERENCES brand_agency_links(id),
  brand_org_id           uuid NOT NULL,
  agency_org_id          uuid NOT NULL REFERENCES organizations(id),
  brief_id               uuid NOT NULL,
  route                  text NOT NULL CHECK (route IN ('pitch','invite')),
  status                 text NOT NULL CHECK (status IN ('draft','submitted','active','declined','withdrawn','completed','ended')),
  approach               text,
  timeline               text,
  fee_payer              text NOT NULL DEFAULT 'none' CHECK (fee_payer IN ('brand','creator','both','none')),
  brand_fee_terms        text,
  creator_fee_percent    numeric(5,2) CHECK (creator_fee_percent BETWEEN 0 AND 100),
  fee_version            integer NOT NULL DEFAULT 1,
  created_by_member_id   uuid NOT NULL REFERENCES org_members(id),
  submitted_at           timestamptz,
  decided_by_user_id     uuid REFERENCES users(id),
  decided_at             timestamptz,
  ended_at               timestamptz,
  ended_by               text CHECK (ended_by IN ('brand','agency','system')),
  end_reason             text,
  created_at             timestamptz NOT NULL DEFAULT now(),
  updated_at             timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (brand_org_id, brief_id) REFERENCES briefs(org_id, id),
  CHECK (fee_payer NOT IN ('creator','both') OR creator_fee_percent IS NOT NULL),
  CHECK (fee_payer NOT IN ('brand','both') OR brand_fee_terms IS NOT NULL),
  CHECK (status <> 'ended' OR ended_at IS NOT NULL),
  UNIQUE (id, brief_id)
);
CREATE UNIQUE INDEX uq_live_mandate ON agency_mandates(brief_id, agency_org_id) WHERE status IN ('draft','submitted','active');
CREATE INDEX idx_mandates_agency ON agency_mandates(agency_org_id, status);
CREATE INDEX idx_mandates_brand ON agency_mandates(brand_org_id, status);

-- A fee change after the brand awarded the mandate: the brand has to accept, then every creator agrees again.
CREATE TABLE agency_mandate_fee_changes (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  mandate_id          uuid NOT NULL REFERENCES agency_mandates(id),
  fee_payer           text NOT NULL CHECK (fee_payer IN ('brand','creator','both','none')),
  brand_fee_terms     text,
  creator_fee_percent numeric(5,2) CHECK (creator_fee_percent BETWEEN 0 AND 100),
  status              text NOT NULL CHECK (status IN ('pending','accepted','rejected','withdrawn')),
  proposed_by_member_id uuid NOT NULL REFERENCES org_members(id),
  decided_by_user_id  uuid REFERENCES users(id),
  decided_at          timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_fee_change_pending ON agency_mandate_fee_changes(mandate_id) WHERE status = 'pending';

-- ----------------------------------------------------------------------------- creator slots in a campaign
CREATE TABLE mandate_creators (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  mandate_id            uuid NOT NULL,
  brief_id              uuid NOT NULL,
  creator_id            uuid NOT NULL REFERENCES creators(id),
  relationship          text NOT NULL CHECK (relationship IN ('represented','campaign_only')),
  status                text NOT NULL CHECK (status IN ('invited','consented','proposed','approved','declined','rejected',
                                                         'withdrawn','expired')),
  proposed_rate         numeric(14,2),
  currency              char(3),
  invite_message        text,
  invited_by_member_id  uuid NOT NULL REFERENCES org_members(id),
  invited_at            timestamptz NOT NULL DEFAULT now(),
  expires_at            timestamptz NOT NULL,
  consented_at          timestamptz,
  consented_by_user_id  uuid REFERENCES users(id),
  consented_fee_version integer,
  consented_terms       jsonb,
  proposed_at           timestamptz,
  decided_at            timestamptz,
  decided_by_user_id    uuid REFERENCES users(id),
  decision_reason       text,
  awaiting_review_reason text,                    -- why an approval is waiting inside the brand ("Awaiting brand review")
  deal_id               uuid REFERENCES deals(id),
  created_at            timestamptz NOT NULL DEFAULT now(),
  updated_at            timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (mandate_id, brief_id) REFERENCES agency_mandates(id, brief_id),
  CHECK (proposed_rate IS NULL OR currency IS NOT NULL),
  CHECK (status NOT IN ('consented','proposed','approved') OR consented_at IS NOT NULL),
  CHECK (status <> 'approved' OR deal_id IS NOT NULL)
);
CREATE UNIQUE INDEX uq_live_slot ON mandate_creators(mandate_id, creator_id) WHERE status IN ('invited','consented','proposed','approved');
-- R11: one agency route per (brief, creator). The first creator consent wins.
CREATE UNIQUE INDEX uq_one_agency_route ON mandate_creators(brief_id, creator_id) WHERE status IN ('consented','proposed','approved');
CREATE INDEX idx_slots_creator ON mandate_creators(creator_id, status);
CREATE INDEX idx_slots_mandate ON mandate_creators(mandate_id, status);

CREATE TABLE agency_saved_briefs (
  agency_org_id       uuid NOT NULL REFERENCES organizations(id),
  brief_id            uuid NOT NULL REFERENCES briefs(id) ON DELETE CASCADE,
  saved_by_member_id  uuid NOT NULL REFERENCES org_members(id),
  created_at          timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (agency_org_id, brief_id)
);

-- ----------------------------------------------------------------------------- agency chat threads
ALTER TABLE chat_threads ALTER COLUMN creator_id DROP NOT NULL;
ALTER TABLE chat_threads ADD COLUMN agency_org_id uuid REFERENCES organizations(id);

DO $$
DECLARE c record;
BEGIN
  FOR c IN SELECT conname FROM pg_constraint
            WHERE conrelid = 'chat_threads'::regclass AND contype = 'c' AND pg_get_constraintdef(oid) LIKE '%thread_type%' LOOP
    EXECUTE format('ALTER TABLE chat_threads DROP CONSTRAINT %I', c.conname);
  END LOOP;
END $$;
ALTER TABLE chat_threads ADD CONSTRAINT chat_threads_shape CHECK (
     (thread_type::text = 'brand_creator'   AND org_id IS NOT NULL AND creator_id IS NOT NULL
        AND other_creator_id IS NULL AND agency_org_id IS NULL)
  OR (thread_type::text = 'creator_creator' AND org_id IS NULL AND creator_id IS NOT NULL
        AND other_creator_id IS NOT NULL AND creator_id <> other_creator_id AND agency_org_id IS NULL)
  OR (thread_type::text = 'brand_agency'    AND org_id IS NOT NULL AND agency_org_id IS NOT NULL
        AND creator_id IS NULL AND other_creator_id IS NULL AND org_id <> agency_org_id));
CREATE UNIQUE INDEX uq_thread_brand_agency ON chat_threads(org_id, agency_org_id) WHERE agency_org_id IS NOT NULL;
CREATE INDEX idx_threads_agency ON chat_threads(agency_org_id, last_message_at DESC) WHERE agency_org_id IS NOT NULL;

DO $$
DECLARE c record;
BEGIN
  FOR c IN SELECT conname FROM pg_constraint
            WHERE conrelid = 'chat_participants'::regclass AND contype = 'c'
              AND pg_get_constraintdef(oid) LIKE '%org_member_id%' LOOP
    EXECUTE format('ALTER TABLE chat_participants DROP CONSTRAINT %I', c.conname);
  END LOOP;
END $$;
ALTER TABLE chat_participants
  ADD CONSTRAINT chat_participants_member_side CHECK (side::text NOT IN ('brand','agency') OR org_member_id IS NOT NULL),
  ADD CONSTRAINT chat_participants_member_only CHECK (org_member_id IS NULL OR side::text IN ('brand','agency'));
CREATE UNIQUE INDEX uq_thread_agency_contact ON chat_participants(thread_id)
  WHERE is_primary_contact AND removed_at IS NULL AND org_member_id IS NOT NULL AND side <> 'brand';

-- Where a thread came from: an agency link (brand-agency thread) or an approved campaign slot (brand-creator thread).
ALTER TABLE chat_thread_origins
  ADD COLUMN agency_link_id uuid REFERENCES brand_agency_links(id),
  ADD COLUMN mandate_creator_id uuid REFERENCES mandate_creators(id);
DO $$
DECLARE c record;
BEGIN
  FOR c IN SELECT conname FROM pg_constraint WHERE conrelid = 'chat_thread_origins'::regclass AND contype = 'c' LOOP
    EXECUTE format('ALTER TABLE chat_thread_origins DROP CONSTRAINT %I', c.conname);
  END LOOP;
END $$;
ALTER TABLE chat_thread_origins
  ADD CONSTRAINT chat_origins_one_source CHECK (
    num_nonnulls(invitation_id, application_id, registration_id, collab_request_id, agency_link_id, mandate_creator_id) = 1),
  ADD CONSTRAINT chat_origins_type_matches CHECK (
       (origin_type::text = 'invitation'         AND invitation_id        IS NOT NULL)
    OR (origin_type::text = 'application'        AND application_id       IS NOT NULL)
    OR (origin_type::text = 'event_registration' AND registration_id      IS NOT NULL)
    OR (origin_type::text = 'collab_request'     AND collab_request_id    IS NOT NULL)
    OR (origin_type::text = 'agency_link'        AND agency_link_id       IS NOT NULL)
    OR (origin_type::text = 'campaign_approval'  AND mandate_creator_id   IS NOT NULL));
CREATE UNIQUE INDEX uq_origin_agency_link ON chat_thread_origins(agency_link_id) WHERE agency_link_id IS NOT NULL;
CREATE UNIQUE INDEX uq_origin_mandate_creator ON chat_thread_origins(mandate_creator_id) WHERE mandate_creator_id IS NOT NULL;

-- Chat still opens only after an acceptance. The two new origins: the brand accepted the agency (link is linked), or the
-- brand approved the creator the agency put forward (slot approved). Bodies are checked when they run, not when created.
CREATE OR REPLACE FUNCTION fn_thread_origin_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE t chat_threads%ROWTYPE; ok boolean := false; i invitations%ROWTYPE; a applications%ROWTYPE;
        r event_registrations%ROWTYPE; q collab_requests%ROWTYPE; l brand_agency_links%ROWTYPE;
        s mandate_creators%ROWTYPE; m agency_mandates%ROWTYPE;
BEGIN
  SELECT * INTO t FROM chat_threads WHERE id = NEW.thread_id;
  IF NEW.origin_type::text = 'invitation' THEN
    SELECT * INTO i FROM invitations WHERE id = NEW.invitation_id;
    ok := i.status = 'accepted' AND t.thread_type::text = 'brand_creator' AND i.org_id = t.org_id AND i.creator_id = t.creator_id;
  ELSIF NEW.origin_type::text = 'application' THEN
    SELECT * INTO a FROM applications WHERE id = NEW.application_id;
    ok := a.status = 'accepted' AND t.thread_type::text = 'brand_creator' AND a.org_id = t.org_id AND a.creator_id = t.creator_id;
  ELSIF NEW.origin_type::text = 'event_registration' THEN
    SELECT * INTO r FROM event_registrations WHERE id = NEW.registration_id;
    ok := r.status IN ('confirmed','attended') AND t.thread_type::text = 'brand_creator' AND r.org_id = t.org_id AND r.creator_id = t.creator_id;
  ELSIF NEW.origin_type::text = 'collab_request' THEN
    SELECT * INTO q FROM collab_requests WHERE id = NEW.collab_request_id;
    ok := q.status = 'accepted' AND t.thread_type::text = 'creator_creator'
          AND LEAST(q.from_creator_id, q.to_creator_id) = LEAST(t.creator_id, t.other_creator_id)
          AND GREATEST(q.from_creator_id, q.to_creator_id) = GREATEST(t.creator_id, t.other_creator_id);
  ELSIF NEW.origin_type::text = 'agency_link' THEN
    SELECT * INTO l FROM brand_agency_links WHERE id = NEW.agency_link_id;
    ok := l.status = 'linked' AND t.thread_type::text = 'brand_agency'
          AND l.brand_org_id = t.org_id AND l.agency_org_id = t.agency_org_id;
  ELSIF NEW.origin_type::text = 'campaign_approval' THEN
    SELECT * INTO s FROM mandate_creators WHERE id = NEW.mandate_creator_id;
    SELECT * INTO m FROM agency_mandates WHERE id = s.mandate_id;
    ok := s.status = 'approved' AND t.thread_type::text = 'brand_creator'
          AND m.brand_org_id = t.org_id AND s.creator_id = t.creator_id;
  END IF;
  IF NOT ok THEN
    RAISE EXCEPTION 'Chat opens only after acceptance of an invite, application, walk-in spot, collab request, agency link or campaign approval' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

-- ----------------------------------------------------------------------------- deals sourced by an agency
ALTER TABLE deals ADD COLUMN source_mandate_id uuid REFERENCES agency_mandates(id);
CREATE INDEX idx_deals_mandate ON deals(source_mandate_id) WHERE source_mandate_id IS NOT NULL;
ALTER TABLE mandate_creators ADD CONSTRAINT mandate_creators_deal_unique UNIQUE (deal_id);

-- ----------------------------------------------------------------------------- R11: one live route per (brief, creator)
-- The agency route joins the application and invitation routes. Same advisory lock key as fn_one_route_per_brief.
CREATE OR REPLACE FUNCTION fn_one_route_per_brief() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.brief_id IS NULL THEN RETURN NEW; END IF;
  IF TG_TABLE_NAME = 'applications' THEN
    IF NEW.status NOT IN ('applied','accepted') THEN RETURN NEW; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('route:' || NEW.brief_id || ':' || NEW.creator_id, 0));
    IF EXISTS (SELECT 1 FROM invitations i WHERE i.brief_id = NEW.brief_id AND i.creator_id = NEW.creator_id
                 AND (i.status IN ('accepted','held') OR i.status = 'invited' AND i.expires_at > now())) THEN
      RAISE unique_violation USING MESSAGE = 'This creator already has a live invitation for this brief';
    END IF;
  ELSE
    IF NEW.status NOT IN ('held','invited','accepted') THEN RETURN NEW; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('route:' || NEW.brief_id || ':' || NEW.creator_id, 0));
    IF EXISTS (SELECT 1 FROM applications a WHERE a.brief_id = NEW.brief_id AND a.creator_id = NEW.creator_id
                 AND a.status IN ('applied','accepted')) THEN
      RAISE unique_violation USING MESSAGE = 'This creator already applied to this brief';
    END IF;
  END IF;
  IF EXISTS (SELECT 1 FROM mandate_creators s WHERE s.brief_id = NEW.brief_id AND s.creator_id = NEW.creator_id
               AND s.status IN ('consented','proposed','approved')) THEN
    RAISE unique_violation USING MESSAGE = 'An agency already put this creator forward for this brief';
  END IF;
  RETURN NEW;
END $$;

CREATE FUNCTION fn_one_route_agency() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status NOT IN ('consented','proposed','approved') THEN RETURN NEW; END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('route:' || NEW.brief_id || ':' || NEW.creator_id, 0));
  IF EXISTS (SELECT 1 FROM applications a WHERE a.brief_id = NEW.brief_id AND a.creator_id = NEW.creator_id
               AND a.status IN ('applied','accepted'))
     OR EXISTS (SELECT 1 FROM invitations i WHERE i.brief_id = NEW.brief_id AND i.creator_id = NEW.creator_id
               AND (i.status IN ('accepted','held') OR i.status = 'invited' AND i.expires_at > now())) THEN
    RAISE unique_violation USING MESSAGE = 'Not available for this brief';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_one_route_agency BEFORE INSERT OR UPDATE OF status ON mandate_creators
  FOR EACH ROW EXECUTE FUNCTION fn_one_route_agency();

-- ----------------------------------------------------------------------------- endings
-- A mandate ends: creators who are not approved yet are cancelled. Approved deals continue with brand and creator.
CREATE FUNCTION fn_end_mandate(p_id uuid, p_by text, p_reason text) RETURNS boolean
LANGUAGE plpgsql AS $$
BEGIN
  UPDATE agency_mandates SET status = 'ended', ended_at = now(), ended_by = p_by, end_reason = p_reason, updated_at = now()
   WHERE id = p_id AND status = 'active';
  IF NOT FOUND THEN RETURN false; END IF;
  UPDATE mandate_creators SET status = 'withdrawn', decided_at = now(), decision_reason = p_reason, updated_at = now()
   WHERE mandate_id = p_id AND status IN ('invited','consented','proposed');
  UPDATE agency_mandate_fee_changes SET status = 'withdrawn', decided_at = now() WHERE mandate_id = p_id AND status = 'pending';
  RETURN true;
END $$;

-- A representation ends: that creator's open slots with the agency are withdrawn (approved deals continue).
CREATE OR REPLACE FUNCTION fn_end_representation(p_id uuid, p_by text, p_reason text) RETURNS boolean
LANGUAGE plpgsql AS $$
DECLARE rep agency_representations%ROWTYPE;
BEGIN
  UPDATE agency_representations SET status = 'ended', ended_at = now(), ended_by = p_by, end_reason = p_reason,
         updated_at = now()
   WHERE id = p_id AND status = 'active' RETURNING * INTO rep;
  IF NOT FOUND THEN RETURN false; END IF;
  PERFORM fn_revoke_agency_managers(rep.creator_id, rep.agency_org_id, p_reason);
  UPDATE agency_representation_swaps SET status = 'withdrawn', decided_at = now()
   WHERE representation_id = p_id AND status = 'pending';
  UPDATE mandate_creators s SET status = 'withdrawn', decided_at = now(), decision_reason = p_reason, updated_at = now()
   FROM agency_mandates m
   WHERE m.id = s.mandate_id AND m.agency_org_id = rep.agency_org_id AND s.creator_id = rep.creator_id
     AND s.status IN ('invited','consented','proposed');
  RETURN true;
END $$;

-- A brand blocks or ends the relationship: every live mandate between the two ends.
CREATE FUNCTION fn_link_closed() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE mandate record;
BEGIN
  FOR mandate IN SELECT id FROM agency_mandates WHERE link_id = NEW.id AND status = 'active' LOOP
    PERFORM fn_end_mandate(mandate.id, COALESCE(NEW.ended_by, 'system'), 'The relationship ended');
  END LOOP;
  UPDATE agency_mandates SET status = 'withdrawn', ended_at = now(), ended_by = COALESCE(NEW.ended_by, 'system'),
         end_reason = 'The relationship ended', updated_at = now()
   WHERE link_id = NEW.id AND status IN ('draft','submitted');
  UPDATE agency_brief_invites SET status = 'withdrawn', responded_at = now() WHERE link_id = NEW.id AND status = 'invited';
  RETURN NEW;
END $$;
CREATE TRIGGER trg_link_closed AFTER UPDATE OF status ON brand_agency_links
  FOR EACH ROW WHEN (OLD.status IN ('requested','linked') AND NEW.status IN ('ended','blocked'))
  EXECUTE FUNCTION fn_link_closed();

-- An agency that closes also ends its mandates and links.
CREATE OR REPLACE FUNCTION fn_agency_closed() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE rep record;
BEGIN
  FOR rep IN SELECT id FROM agency_representations WHERE agency_org_id = NEW.id AND status = 'active' LOOP
    PERFORM fn_end_representation(rep.id, 'system', 'The agency closed');
  END LOOP;
  UPDATE agency_representations SET status = 'withdrawn', ended_at = now(), ended_by = 'system',
         end_reason = 'The agency closed', updated_at = now()
   WHERE agency_org_id = NEW.id AND status = 'pending';
  UPDATE brand_agency_links SET status = 'ended', ended_at = now(), ended_by = 'system', updated_at = now()
   WHERE agency_org_id = NEW.id AND status IN ('requested','linked');
  RETURN NEW;
END $$;

-- The brand's contact or the agency's account lead leaves: the link waits in the reassignment queue.
CREATE FUNCTION fn_link_owner_left() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE link record;
BEGIN
  FOR link IN
    SELECT id, 'agency_link' AS kind FROM brand_agency_links
     WHERE agency_org_id = NEW.org_id AND agency_lead_member_id = NEW.id AND status IN ('requested','linked')
    UNION ALL
    SELECT id, 'brand_agency_link' FROM brand_agency_links
     WHERE brand_org_id = NEW.org_id AND brand_owner_member_id = NEW.id AND status IN ('requested','linked')
  LOOP
    INSERT INTO reassignment_queue(org_id, subject_type, subject_id, from_member_id, reason)
    SELECT NEW.org_id, link.kind, link.id, NEW.id, 'offboarding'
     WHERE NOT EXISTS (SELECT 1 FROM reassignment_queue q WHERE q.subject_type = link.kind AND q.subject_id = link.id
                         AND q.status = 'queued');
  END LOOP;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_link_owner_left AFTER UPDATE OF status ON org_members
  FOR EACH ROW WHEN (OLD.status = 'active' AND NEW.status <> 'active') EXECUTE FUNCTION fn_link_owner_left();

-- Slots and invitations nobody answered in time (7 days for creators). Safe to run repeatedly.
CREATE OR REPLACE FUNCTION fn_expire_agency_requests() RETURNS TABLE(kind text, expired integer)
LANGUAGE plpgsql AS $$
DECLARE n integer;
BEGIN
  UPDATE agency_representations SET status = 'expired', updated_at = now()
   WHERE status = 'pending' AND expires_at <= now();
  GET DIAGNOSTICS n = ROW_COUNT;
  kind := 'requests'; expired := n; RETURN NEXT;
  UPDATE agency_representation_swaps SET status = 'expired', decided_at = now()
   WHERE status = 'pending' AND expires_at <= now();
  GET DIAGNOSTICS n = ROW_COUNT;
  kind := 'swaps'; expired := n; RETURN NEXT;
  UPDATE mandate_creators SET status = 'expired', decided_at = now(), updated_at = now()
   WHERE status = 'invited' AND expires_at <= now();
  GET DIAGNOSTICS n = ROW_COUNT;
  kind := 'campaign_invites'; expired := n; RETURN NEXT;
  UPDATE agency_brief_invites SET status = 'expired', responded_at = now()
   WHERE status = 'invited' AND expires_at <= now();
  GET DIAGNOSTICS n = ROW_COUNT;
  kind := 'brief_invites'; expired := n; RETURN NEXT;
END $$;

-- ----------------------------------------------------------------------------- dashboard numbers for campaigns
INSERT INTO agency_dashboard_metrics(key, label, permission_key, link, sort_order) VALUES
  ('open_pitches',     'Pitches waiting for a brand',    'org.pitches.list.view',   '/agency/campaigns?tab=pitches', 6),
  ('active_campaigns', 'Campaigns you won',              'org.campaigns.list.view', '/agency/campaigns', 7),
  ('creator_replies',  'Creators yet to agree',          'org.campaigns.list.view', '/agency/campaigns', 8);

-- ----------------------------------------------------------------------------- how a campaign slot reads on screen
-- {name} is the creator's name. A slot's stage key is its status, 'awaiting_review' while a brand colleague holds the
-- creator, or 'approved_<deal status>' once the deal exists (see agency_campaigns.STAGE).
CREATE TABLE agency_slot_stages (
  key        text PRIMARY KEY,
  label      text NOT NULL,
  sort_order integer NOT NULL
);
INSERT INTO agency_slot_stages(key, label, sort_order) VALUES
  ('invited',               'Waiting for {name}',        1),
  ('consented',             '{name} agreed',             2),
  ('proposed',              'Proposed to brand',         3),
  ('awaiting_review',       'Awaiting brand review',     4),
  ('approved_negotiating',  'Approved, negotiating',     5),
  ('approved_pending_signature', 'Approved, signing',    6),
  ('approved_pending_funding',   'Signed, awaiting funds', 7),
  ('approved_active',       'Deal active',               8),
  ('approved_completed',    'Deal completed',            9),
  ('approved_cancelled',    'Deal cancelled',           10),
  ('approved_disputed',     'Deal in dispute',          11),
  ('approved_draft',        'Approved, drafting',        5),
  ('declined',              '{name} declined',          12),
  ('rejected',              'Not selected by the brand', 13),
  ('withdrawn',             'Withdrawn',                14),
  ('expired',               'Invite expired',           15);

-- ----------------------------------------------------------------------------- notices shown on agency deals
CREATE TABLE agency_notices (
  key  text PRIMARY KEY,
  text text NOT NULL
);
INSERT INTO agency_notices(key, text) VALUES
  ('conflict_banner', 'Your agency is also working for the brand on this deal. You can negotiate directly with the brand.'),
  ('delegated_signing_off', 'Delegated signing is off on deals an agency sourced. The creator signs this contract.');

