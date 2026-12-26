-- Agency basics (collabonet-flow-v3 section 15): an agency proposes one of its staffers to a creator, the creator
-- accepts with a role of their own choosing, and the staffer becomes the creator's manager through the agency.
--
-- Numbering: the design doc reserves 0008 and 0009 for this work, but those numbers were taken by the creator team and
-- collision rules. This file is the agency representation migration.

-- Rules the agency flows read at run time, so the day counts are data, not code.
CREATE TABLE agency_rules (
  key         text PRIMARY KEY,
  value       integer NOT NULL CHECK (value > 0),
  description text NOT NULL
);
INSERT INTO agency_rules(key, value, description) VALUES
  ('request_expiry_days',   14, 'A representation request or staffer swap that nobody answers expires after this many days'),
  ('decline_cooldown_days', 30, 'After a creator declines, the same agency cannot ask again for this many days');

-- The creator's switch: may agencies find and approach me.
ALTER TABLE creators ADD COLUMN open_to_agencies boolean NOT NULL DEFAULT false;

-- A manager row that exists because of an agency. Revoked together with the representation.
ALTER TABLE creator_managers ADD COLUMN via_org_id uuid REFERENCES organizations(id);
CREATE UNIQUE INDEX uq_one_agency_manager ON creator_managers(creator_id)
  WHERE via_org_id IS NOT NULL AND revoked_at IS NULL;

CREATE TABLE agency_representations (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  agency_org_id       uuid NOT NULL REFERENCES organizations(id),
  creator_id          uuid NOT NULL REFERENCES creators(id),
  proposed_member_id  uuid NOT NULL REFERENCES org_members(id),   -- the staffer in the first request
  staffer_member_id   uuid REFERENCES org_members(id),            -- the staffer who manages now (set on accept or swap)
  manager_id          uuid REFERENCES creator_managers(id),       -- that staffer's manager row
  status              text NOT NULL CHECK (status IN ('pending','active','declined','withdrawn','expired','ended')),
  message             text,
  suggested_role_key  text,                                         -- a role template key, advice only
  requested_by_user_id uuid NOT NULL REFERENCES users(id),
  expires_at          timestamptz NOT NULL,
  decided_at          timestamptz,
  ended_at            timestamptz,
  ended_by            text CHECK (ended_by IN ('creator','agency','system')),
  end_reason          text,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  CHECK (status <> 'active' OR (staffer_member_id IS NOT NULL AND decided_at IS NOT NULL)),
  CHECK (status <> 'ended' OR (ended_at IS NOT NULL AND ended_by IS NOT NULL))
);
-- One agency per creator, and one open request per agency and creator.
CREATE UNIQUE INDEX uq_one_agency_per_creator ON agency_representations(creator_id) WHERE status = 'active';
CREATE UNIQUE INDEX uq_one_pending_request ON agency_representations(agency_org_id, creator_id) WHERE status = 'pending';
CREATE INDEX idx_representations_agency ON agency_representations(agency_org_id, status);
CREATE INDEX idx_representations_creator ON agency_representations(creator_id, status);
CREATE INDEX idx_representations_cooldown ON agency_representations(agency_org_id, creator_id, decided_at)
  WHERE status = 'declined';

-- The agency wants someone else to manage. Max stays until the creator accepts.
CREATE TABLE agency_representation_swaps (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  representation_id  uuid NOT NULL REFERENCES agency_representations(id) ON DELETE CASCADE,
  proposed_member_id uuid NOT NULL REFERENCES org_members(id),
  status             text NOT NULL CHECK (status IN ('pending','accepted','declined','withdrawn','expired')),
  message            text,
  created_by_user_id uuid NOT NULL REFERENCES users(id),
  expires_at         timestamptz NOT NULL,
  decided_at         timestamptz,
  created_at         timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_one_pending_swap ON agency_representation_swaps(representation_id) WHERE status = 'pending';

-- ----------------------------------------------------------------------------- endings
-- Ends one agency's managers for a creator at once: manager rows revoked, queued manager actions cancelled, pending
-- swaps closed. Used by the API (either side ends it) and by the triggers below (agency closed).
CREATE FUNCTION fn_revoke_agency_managers(p_creator uuid, p_agency uuid, p_reason text) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE revoked integer;
BEGIN
  UPDATE creator_manager_actions a SET status = 'cancelled'
   WHERE a.creator_id = p_creator AND a.status = 'pending'
     AND a.manager_id IN (SELECT id FROM creator_managers WHERE creator_id = p_creator AND via_org_id = p_agency);
  UPDATE creator_managers SET status = 'revoked', revoked_at = now(), revoked_reason = p_reason
   WHERE creator_id = p_creator AND via_org_id = p_agency AND revoked_at IS NULL;
  GET DIAGNOSTICS revoked = ROW_COUNT;
  RETURN revoked;
END $$;

CREATE FUNCTION fn_end_representation(p_id uuid, p_by text, p_reason text) RETURNS boolean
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
  RETURN true;
END $$;

-- Requests and swaps nobody answered in time. Safe to run repeatedly.
CREATE FUNCTION fn_expire_agency_requests() RETURNS TABLE(kind text, expired integer)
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
END $$;

-- A staffer who is suspended or removed loses their creator access in the same statement.
CREATE FUNCTION fn_agency_staffer_left() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE manager record;
BEGIN
  FOR manager IN
    SELECT cm.id, cm.creator_id, c.owner_user_id
      FROM creator_managers cm JOIN creators c ON c.id = cm.creator_id
     WHERE cm.via_org_id = NEW.org_id AND cm.manager_user_id = NEW.user_id AND cm.revoked_at IS NULL
  LOOP
    UPDATE creator_manager_actions SET status = 'cancelled' WHERE manager_id = manager.id AND status = 'pending';
    UPDATE creator_managers SET status = 'revoked', revoked_at = now(),
           revoked_reason = 'The staffer left the agency' WHERE id = manager.id;
    INSERT INTO notifications(recipient_user_id, context_party, creator_id, type, title, body, entity_type, entity_id,
                              deep_link)
    VALUES (manager.owner_user_id, 'creator', manager.creator_id, 'agency.staffer_removed', 'Your agency manager left',
            'Your agency contact no longer works there and cannot act for you. The agency can propose someone else.',
            'creator_manager', manager.id, '/creator/agency');
  END LOOP;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_agency_staffer_left AFTER UPDATE OF status ON org_members
  FOR EACH ROW WHEN (OLD.status = 'active' AND NEW.status <> 'active') EXECUTE FUNCTION fn_agency_staffer_left();

-- An agency that closes or is suspended ends every representation and closes its open requests.
CREATE FUNCTION fn_agency_closed() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE rep record;
BEGIN
  FOR rep IN SELECT id FROM agency_representations WHERE agency_org_id = NEW.id AND status = 'active' LOOP
    PERFORM fn_end_representation(rep.id, 'system', 'The agency closed');
  END LOOP;
  UPDATE agency_representations SET status = 'withdrawn', ended_at = now(), ended_by = 'system',
         end_reason = 'The agency closed', updated_at = now()
   WHERE agency_org_id = NEW.id AND status = 'pending';
  RETURN NEW;
END $$;
CREATE TRIGGER trg_agency_closed AFTER UPDATE OF status ON organizations
  FOR EACH ROW WHEN (OLD.status = 'active' AND NEW.status <> 'active' AND NEW.kind = 'agency')
  EXECUTE FUNCTION fn_agency_closed();

-- ----------------------------------------------------------------------------- agency dashboard
-- Labels, links and the key that gates each number. The query for each metric key is in modules/workspace/agency.py.
CREATE TABLE agency_dashboard_metrics (
  key            text PRIMARY KEY,
  label          text NOT NULL,
  permission_key text NOT NULL REFERENCES permissions(key),
  link           text,
  sort_order     integer NOT NULL
);
INSERT INTO agency_dashboard_metrics(key, label, permission_key, link, sort_order) VALUES
  ('represented_creators', 'Creators you represent',        'org.talent.roster.view',     '/agency/talent', 1),
  ('requests_waiting',     'Requests waiting for a creator', 'org.talent.requests.view',   '/agency/talent/requests', 2),
  ('swaps_waiting',        'Staffer swaps waiting',          'org.talent.requests.view',   '/agency/talent', 3),
  ('creators_open',        'Creators open to agencies',      'org.talent.creators.search', '/agency/creators', 4),
  ('active_members',       'Active team members',            'org.team.members.view',      '/agency/team', 5);
