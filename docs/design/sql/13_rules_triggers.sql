-- =====================================================================
-- 13  Business rules enforced IN the database (defense in depth, X2)
-- The app still checks permissions on the server; these triggers make the
-- money, signature, outreach and state-machine rules impossible to bypass.
-- =====================================================================

-- ---------- generic state machines (every stateDiagram in the doc) -----
CREATE TABLE state_transitions (
  machine     text NOT NULL,
  from_state  text NOT NULL,
  to_state    text NOT NULL,
  PRIMARY KEY (machine, from_state, to_state)
);
COMMENT ON TABLE state_transitions IS 'Allowed status changes per state machine. Seeded in 15_seed_state_transitions.sql.';

CREATE OR REPLACE FUNCTION fn_enforce_transition() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_old text; v_new text;
BEGIN
  v_old := to_jsonb(OLD) ->> TG_ARGV[1];
  v_new := to_jsonb(NEW) ->> TG_ARGV[1];
  IF v_old IS DISTINCT FROM v_new AND NOT EXISTS (
       SELECT 1 FROM state_transitions WHERE machine = TG_ARGV[0] AND from_state = v_old AND to_state = v_new) THEN
    RAISE EXCEPTION 'Illegal % transition: % -> %', TG_ARGV[0], v_old, v_new USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_brief_00_transition        BEFORE UPDATE OF status         ON briefs               FOR EACH ROW EXECUTE FUNCTION fn_enforce_transition('brief','status');
CREATE TRIGGER trg_event_00_transition        BEFORE UPDATE OF status         ON events               FOR EACH ROW EXECUTE FUNCTION fn_enforce_transition('event','status');
CREATE TRIGGER trg_invitation_00_transition   BEFORE UPDATE OF status         ON invitations          FOR EACH ROW EXECUTE FUNCTION fn_enforce_transition('invitation','status');
CREATE TRIGGER trg_application_00_transition  BEFORE UPDATE OF status         ON applications         FOR EACH ROW EXECUTE FUNCTION fn_enforce_transition('application','status');
CREATE TRIGGER trg_claim_00_transition        BEFORE UPDATE OF state          ON outreach_claims      FOR EACH ROW EXECUTE FUNCTION fn_enforce_transition('claim','state');
CREATE TRIGGER trg_deal_00_transition         BEFORE UPDATE OF status         ON deals                FOR EACH ROW EXECUTE FUNCTION fn_enforce_transition('deal','status');
CREATE TRIGGER trg_deal_01_funding_transition BEFORE UPDATE OF funding_status ON deals                FOR EACH ROW EXECUTE FUNCTION fn_enforce_transition('funding','funding_status');
CREATE TRIGGER trg_contract_00_transition     BEFORE UPDATE OF status         ON contract_versions    FOR EACH ROW EXECUTE FUNCTION fn_enforce_transition('contract_version','status');
CREATE TRIGGER trg_deliverable_00_transition  BEFORE UPDATE OF status         ON deliverables         FOR EACH ROW EXECUTE FUNCTION fn_enforce_transition('deliverable','status');
CREATE TRIGGER trg_dispute_00_transition      BEFORE UPDATE OF status         ON disputes             FOR EACH ROW EXECUTE FUNCTION fn_enforce_transition('dispute','status');
CREATE TRIGGER trg_change_req_00_transition   BEFORE UPDATE OF status         ON contract_change_requests FOR EACH ROW EXECUTE FUNCTION fn_enforce_transition('change_request','status');

-- ---------- append-only tables ----------------------------------------
CREATE TRIGGER trg_audit_log_immutable        BEFORE UPDATE OR DELETE ON audit_log           FOR EACH ROW EXECUTE FUNCTION fn_block_mutation();
CREATE TRIGGER trg_signatures_immutable       BEFORE UPDATE OR DELETE ON contract_signatures FOR EACH ROW EXECUTE FUNCTION fn_block_mutation();
CREATE TRIGGER trg_snapshots_immutable        BEFORE UPDATE OR DELETE ON contract_snapshots  FOR EACH ROW EXECUTE FUNCTION fn_block_mutation();
CREATE TRIGGER trg_ledger_immutable           BEFORE UPDATE OR DELETE ON payment_ledger      FOR EACH ROW EXECUTE FUNCTION fn_block_mutation();
CREATE TRIGGER trg_privileged_access_immutable BEFORE UPDATE OR DELETE ON thread_privileged_access FOR EACH ROW EXECUTE FUNCTION fn_block_mutation();

-- ---------- RBAC integrity --------------------------------------------
CREATE OR REPLACE FUNCTION fn_org_member_role_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r org_roles%ROWTYPE; m org_members%ROWTYPE;
BEGIN
  SELECT * INTO r FROM org_roles WHERE id = NEW.role_id;
  IF r.org_id IS NOT NULL AND r.org_id <> NEW.org_id THEN
    RAISE EXCEPTION 'Role % belongs to another organization', r.name USING ERRCODE = 'check_violation';
  END IF;
  IF r.archived_at IS NOT NULL AND TG_OP = 'INSERT' THEN
    RAISE EXCEPTION 'Role % is archived', r.name USING ERRCODE = 'check_violation';
  END IF;
  IF r.scope_rule = 'organization_only' AND NEW.branch_id IS NOT NULL THEN
    RAISE EXCEPTION 'Role % is organization-wide and cannot be tied to a branch', r.name USING ERRCODE = 'check_violation';
  ELSIF r.scope_rule = 'branch_only' AND NEW.branch_id IS NULL THEN
    RAISE EXCEPTION 'Role % must be assigned to a branch', r.name USING ERRCODE = 'check_violation';
  END IF;
  SELECT * INTO m FROM org_members WHERE id = NEW.member_id;
  IF TG_OP = 'INSERT' AND m.status = 'removed' THEN
    RAISE EXCEPTION 'Cannot assign a role to a removed member' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_org_member_roles_guard BEFORE INSERT OR UPDATE OF role_id, branch_id ON org_member_roles
  FOR EACH ROW EXECUTE FUNCTION fn_org_member_role_guard();

-- B5: an active organization always keeps at least one active Owner (checked at commit).
-- The "two Owners once a second member exists" rule is surfaced by v_org_owner_health and enforced by the app.
CREATE OR REPLACE FUNCTION fn_assert_owner_remains() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_org uuid;
BEGIN
  v_org := COALESCE(NEW.org_id, OLD.org_id);
  IF EXISTS (SELECT 1 FROM organizations WHERE id = v_org AND status = 'active')
     AND NOT EXISTS (
       SELECT 1 FROM org_member_roles mr
         JOIN org_roles r   ON r.id = mr.role_id AND r.system_key = 'owner'
         JOIN org_members m ON m.id = mr.member_id AND m.status = 'active'
        WHERE mr.org_id = v_org AND mr.revoked_at IS NULL
          AND (mr.valid_until IS NULL OR mr.valid_until > now())) THEN
    RAISE EXCEPTION 'Organization % must keep at least one active Owner', v_org USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER ctrg_owner_remains_roles AFTER UPDATE OF revoked_at, valid_until, role_id OR DELETE ON org_member_roles
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION fn_assert_owner_remains();
CREATE CONSTRAINT TRIGGER ctrg_owner_remains_members AFTER UPDATE OF status OR DELETE ON org_members
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION fn_assert_owner_remains();

-- C1: a manager is never the creator themself, and the role must be a system preset or the creator's own
CREATE OR REPLACE FUNCTION fn_creator_manager_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c creators%ROWTYPE; r creator_roles%ROWTYPE;
BEGIN
  SELECT * INTO c FROM creators WHERE id = NEW.creator_id;
  IF NEW.manager_user_id IS NOT NULL AND NEW.manager_user_id = c.owner_user_id THEN
    RAISE EXCEPTION 'A creator cannot be their own manager' USING ERRCODE = 'check_violation';
  END IF;
  SELECT * INTO r FROM creator_roles WHERE id = NEW.role_id;
  IF r.creator_id IS NOT NULL AND r.creator_id <> NEW.creator_id THEN
    RAISE EXCEPTION 'Role belongs to another creator' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_creator_managers_guard BEFORE INSERT OR UPDATE OF manager_user_id, role_id ON creator_managers
  FOR EACH ROW EXECUTE FUNCTION fn_creator_manager_guard();

-- ---------- outreach: atomic claim (rules 1-3) ------------------------
-- The ONLY supported way to take a claim. One statement decides the winner; the loser is refused, never queued.
CREATE OR REPLACE FUNCTION fn_claim_creator(
  p_org uuid, p_creator uuid, p_member uuid,
  p_branch uuid DEFAULT NULL, p_brief uuid DEFAULT NULL, p_event uuid DEFAULT NULL)
RETURNS TABLE (granted boolean, claim_id uuid, owner_member_id uuid, owner_branch_id uuid, state claim_state)
LANGUAGE plpgsql AS $$
#variable_conflict use_column
DECLARE v_minutes integer; v_id uuid; c outreach_claims%ROWTYPE;
BEGIN
  SELECT s.claim_lock_minutes INTO v_minutes FROM org_settings s WHERE s.org_id = p_org;
  v_minutes := COALESCE(v_minutes, 30);

  -- free an expired soft claim first
  UPDATE outreach_claims oc SET released_at = now(), release_reason = 'lock_expired'
   WHERE oc.org_id = p_org AND oc.creator_id = p_creator AND oc.released_at IS NULL
     AND oc.state = 'claimed' AND oc.claim_expires_at <= now();

  BEGIN
    INSERT INTO outreach_claims(org_id, creator_id, owner_member_id, branch_id, state, source_brief_id, source_event_id, claim_expires_at)
    VALUES (p_org, p_creator, p_member, p_branch, 'claimed', p_brief, p_event, now() + make_interval(mins => v_minutes))
    RETURNING id INTO v_id;
    RETURN QUERY SELECT true, v_id, p_member, p_branch, 'claimed'::claim_state;
  EXCEPTION WHEN unique_violation THEN
    SELECT * INTO c FROM outreach_claims oc WHERE oc.org_id = p_org AND oc.creator_id = p_creator AND oc.released_at IS NULL;
    IF c.owner_member_id = p_member THEN       -- same person re-opening Invite: extend the lock
      IF c.state = 'claimed' THEN
        UPDATE outreach_claims oc SET claim_expires_at = now() + make_interval(mins => v_minutes), last_owner_activity_at = now() WHERE oc.id = c.id;
      END IF;
      RETURN QUERY SELECT true, c.id, c.owner_member_id, c.branch_id, c.state;
    ELSE
      RETURN QUERY SELECT false, c.id, c.owner_member_id, c.branch_id, c.state;
    END IF;
  END;
END $$;

CREATE OR REPLACE FUNCTION fn_release_claim_if_idle(p_claim uuid, p_reason claim_release_reason, p_allow_engaged boolean DEFAULT false)
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE n integer;
BEGIN
  UPDATE outreach_claims oc SET released_at = now(), release_reason = p_reason
   WHERE oc.id = p_claim AND oc.released_at IS NULL
     AND (p_allow_engaged OR oc.state <> 'engaged')
     AND NOT EXISTS (SELECT 1 FROM invitations i WHERE i.claim_id = oc.id AND i.status = 'invited');
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n > 0;
END $$;

CREATE OR REPLACE FUNCTION fn_invitation_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c outreach_claims%ROWTYPE; v_status text;
BEGIN
  IF NEW.status = 'invited' AND (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM 'invited') THEN
    SELECT * INTO c FROM outreach_claims WHERE id = NEW.claim_id FOR UPDATE;
    IF NOT FOUND OR c.released_at IS NOT NULL THEN
      RAISE EXCEPTION 'Cannot send an invite without a live claim (outreach check)' USING ERRCODE = 'check_violation';
    END IF;
    IF c.state = 'claimed' AND c.claim_expires_at <= now() THEN
      RAISE EXCEPTION 'The 30 minute claim lock has expired; claim the creator again' USING ERRCODE = 'check_violation';
    END IF;
    IF c.owner_member_id <> NEW.sent_by_member_id AND NOT EXISTS (
         SELECT 1 FROM outreach_delegations d
          WHERE d.claim_id = c.id AND d.delegate_member_id = NEW.sent_by_member_id AND d.status = 'active'
            AND d.brief_id IS NOT DISTINCT FROM NEW.brief_id AND d.event_id IS NOT DISTINCT FROM NEW.event_id) THEN
      RAISE EXCEPTION 'Only the relationship owner (or a delegate for this brief/event) can send outreach' USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM outreach_cooldowns k
                WHERE k.org_id = NEW.org_id AND k.creator_id = NEW.creator_id AND k.until > now()
                  AND ((NEW.brief_id IS NOT NULL AND k.brief_id = NEW.brief_id)
                    OR (NEW.event_id IS NOT NULL AND k.event_id = NEW.event_id))) THEN
      RAISE EXCEPTION 'Creator declined this brief/event recently; the brand is in cooldown' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.brief_id IS NOT NULL THEN
      SELECT status::text INTO v_status FROM briefs WHERE id = NEW.brief_id;
      IF v_status NOT IN ('open','filled') THEN RAISE EXCEPTION 'Brief is not open (status %)', v_status USING ERRCODE = 'check_violation'; END IF;
    ELSE
      SELECT status::text INTO v_status FROM events WHERE id = NEW.event_id;
      IF v_status NOT IN ('draft','published','full') THEN RAISE EXCEPTION 'Event no longer accepts invites (status %)', v_status USING ERRCODE = 'check_violation'; END IF;
    END IF;
    NEW.sent_at := COALESCE(NEW.sent_at, now());
  END IF;
  IF NEW.status IN ('accepted','declined') AND (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM NEW.status) THEN
    NEW.responded_at := COALESCE(NEW.responded_at, now());
  END IF;
  IF NEW.status = 'withdrawn' AND (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM 'withdrawn') THEN
    NEW.withdrawn_at := COALESCE(NEW.withdrawn_at, now());
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_invitation_01_guard BEFORE INSERT OR UPDATE ON invitations
  FOR EACH ROW EXECUTE FUNCTION fn_invitation_guard();

-- Claim lifecycle follows the invitation (section 5 state diagram)
CREATE OR REPLACE FUNCTION fn_invitation_after() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_days integer; v_until timestamptz;
BEGIN
  IF TG_OP = 'UPDATE' AND OLD.status = NEW.status THEN RETURN NULL; END IF;
  IF NEW.claim_id IS NULL THEN RETURN NULL; END IF;

  IF NEW.status = 'invited' THEN
    UPDATE outreach_claims SET state = 'invited', invited_at = now(), last_owner_activity_at = now()
     WHERE id = NEW.claim_id AND state = 'claimed' AND released_at IS NULL;
  ELSIF NEW.status = 'accepted' THEN
    UPDATE outreach_claims SET state = 'engaged', engaged_at = COALESCE(engaged_at, now())
     WHERE id = NEW.claim_id AND state <> 'engaged' AND released_at IS NULL;
    INSERT INTO brand_creator_relationships(org_id, creator_id, first_engaged_at, last_engaged_at)
    VALUES (NEW.org_id, NEW.creator_id, now(), now())
    ON CONFLICT (org_id, creator_id) DO UPDATE SET last_engaged_at = now(), updated_at = now();
  ELSIF NEW.status = 'declined' THEN
    SELECT COALESCE((SELECT decline_cooldown_days FROM org_settings WHERE org_id = NEW.org_id), 30) INTO v_days;
    v_until := now() + make_interval(days => v_days);
    IF NEW.brief_id IS NOT NULL THEN
      INSERT INTO outreach_cooldowns(org_id, creator_id, brief_id, invitation_id, until) VALUES (NEW.org_id, NEW.creator_id, NEW.brief_id, NEW.id, v_until)
      ON CONFLICT (org_id, creator_id, brief_id) WHERE brief_id IS NOT NULL DO UPDATE SET starts_at = now(), until = EXCLUDED.until, invitation_id = EXCLUDED.invitation_id;
    ELSE
      INSERT INTO outreach_cooldowns(org_id, creator_id, event_id, invitation_id, until) VALUES (NEW.org_id, NEW.creator_id, NEW.event_id, NEW.id, v_until)
      ON CONFLICT (org_id, creator_id, event_id) WHERE event_id IS NOT NULL DO UPDATE SET starts_at = now(), until = EXCLUDED.until, invitation_id = EXCLUDED.invitation_id;
    END IF;
    PERFORM fn_release_claim_if_idle(NEW.claim_id, 'invite_rejected');
  ELSIF NEW.status = 'expired' THEN
    PERFORM fn_release_claim_if_idle(NEW.claim_id, 'invite_expired');
  ELSIF NEW.status = 'withdrawn' THEN
    PERFORM fn_release_claim_if_idle(NEW.claim_id, 'invite_withdrawn');
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_invitation_02_after AFTER INSERT OR UPDATE OF status ON invitations
  FOR EACH ROW EXECUTE FUNCTION fn_invitation_after();

-- A deal finishing releases the claim and leaves the owner as a soft "preferred contact" for 90 days
CREATE OR REPLACE FUNCTION fn_deal_closed_release_claim() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c outreach_claims%ROWTYPE; v_days integer;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM deals d WHERE d.org_id = NEW.org_id AND d.creator_id = NEW.creator_id
                  AND d.id <> NEW.id AND d.status NOT IN ('completed','cancelled')) THEN
    SELECT * INTO c FROM outreach_claims WHERE org_id = NEW.org_id AND creator_id = NEW.creator_id AND released_at IS NULL;
    IF FOUND THEN
      SELECT COALESCE((SELECT preferred_contact_days FROM org_settings WHERE org_id = NEW.org_id), 90) INTO v_days;
      INSERT INTO brand_creator_relationships(org_id, creator_id, first_engaged_at, last_engaged_at, last_owner_member_id,
                                              last_owner_branch_id, preferred_contact_member_id, preferred_contact_until)
      VALUES (NEW.org_id, NEW.creator_id, now(), now(), c.owner_member_id, c.branch_id, c.owner_member_id, now() + make_interval(days => v_days))
      ON CONFLICT (org_id, creator_id) DO UPDATE SET last_engaged_at = now(), last_owner_member_id = EXCLUDED.last_owner_member_id,
        last_owner_branch_id = EXCLUDED.last_owner_branch_id, preferred_contact_member_id = EXCLUDED.preferred_contact_member_id,
        preferred_contact_until = EXCLUDED.preferred_contact_until, updated_at = now();
      PERFORM fn_release_claim_if_idle(c.id, CASE WHEN NEW.status = 'completed' THEN 'deal_completed'::claim_release_reason ELSE 'relationship_ended'::claim_release_reason END, true);
    END IF;
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_deal_90_closed AFTER UPDATE OF status ON deals
  FOR EACH ROW WHEN (NEW.status IN ('completed','cancelled') AND OLD.status IS DISTINCT FROM NEW.status)
  EXECUTE FUNCTION fn_deal_closed_release_claim();

-- ---------- briefs / applications / events ----------------------------
CREATE OR REPLACE FUNCTION fn_application_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_status brief_status;
BEGIN
  IF TG_OP = 'INSERT' THEN
    SELECT status INTO v_status FROM briefs WHERE id = NEW.brief_id;
    IF v_status <> 'open' THEN
      RAISE EXCEPTION 'Brief is not open for applications (status %)', v_status USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  IF NEW.status IN ('accepted','rejected') AND (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM NEW.status) THEN
    NEW.decided_at := COALESCE(NEW.decided_at, now());
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_application_01_guard BEFORE INSERT OR UPDATE ON applications
  FOR EACH ROW EXECUTE FUNCTION fn_application_guard();

-- Closing a brief: open applications are rejected, pending invites expire
CREATE OR REPLACE FUNCTION fn_brief_closed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  UPDATE applications SET status = 'rejected', decided_by_member_id = COALESCE(NEW.closed_by_member_id, NEW.owner_member_id),
         decided_at = now(), decision_note = 'Brief closed'
   WHERE brief_id = NEW.id AND status = 'applied';
  UPDATE invitations SET status = 'expired' WHERE brief_id = NEW.id AND status = 'invited';
  UPDATE invitations SET status = 'withdrawn', withdrawn_at = now() WHERE brief_id = NEW.id AND status = 'held';
  RETURN NULL;
END $$;
CREATE TRIGGER trg_brief_90_closed AFTER UPDATE OF status ON briefs
  FOR EACH ROW WHEN (NEW.status = 'closed' AND OLD.status IS DISTINCT FROM 'closed') EXECUTE FUNCTION fn_brief_closed();

CREATE OR REPLACE FUNCTION fn_event_cancelled() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  UPDATE event_registrations SET status = 'cancelled', cancelled_at = now()
   WHERE event_id = NEW.id AND status IN ('pending_approval','confirmed');
  UPDATE invitations SET status = 'expired' WHERE event_id = NEW.id AND status = 'invited';
  UPDATE invitations SET status = 'withdrawn', withdrawn_at = now() WHERE event_id = NEW.id AND status = 'held';
  RETURN NULL;
END $$;
CREATE TRIGGER trg_event_90_cancelled AFTER UPDATE OF status ON events
  FOR EACH ROW WHEN (NEW.status = 'cancelled' AND OLD.status IS DISTINCT FROM 'cancelled') EXECUTE FUNCTION fn_event_cancelled();

CREATE OR REPLACE FUNCTION fn_registration_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE e events%ROWTYPE; cr creators%ROWTYPE; inv invitations%ROWTYPE; cnt integer; v_followers integer;
BEGIN
  SELECT * INTO e FROM events WHERE id = NEW.event_id FOR UPDATE;      -- serialises capacity decisions
  IF TG_OP = 'INSERT' THEN
    IF e.mode = 'invite_only' THEN
      IF NEW.invitation_id IS NULL THEN
        RAISE EXCEPTION 'Invite-only events require an accepted invitation' USING ERRCODE = 'check_violation';
      END IF;
      SELECT * INTO inv FROM invitations WHERE id = NEW.invitation_id;
      IF inv.status <> 'accepted' OR inv.event_id IS DISTINCT FROM NEW.event_id THEN
        RAISE EXCEPTION 'Invitation must be accepted and belong to this event' USING ERRCODE = 'check_violation';
      END IF;
    ELSE
      IF e.status <> 'published' THEN
        RAISE EXCEPTION 'Event is not open to walk-ins (status %)', e.status USING ERRCODE = 'check_violation';
      END IF;
      SELECT * INTO cr FROM creators WHERE id = NEW.creator_id;
      IF e.verified_creators_only AND cr.verification_status <> 'verified' THEN
        RAISE EXCEPTION 'Only verified creators can join this event' USING ERRCODE = 'check_violation';
      END IF;
      IF e.min_followers IS NOT NULL THEN
        SELECT COALESCE(MAX(follower_count), 0) INTO v_followers FROM creator_platforms WHERE creator_id = NEW.creator_id;
        IF v_followers < e.min_followers THEN
          RAISE EXCEPTION 'Creator does not meet the event follower criteria' USING ERRCODE = 'check_violation';
        END IF;
      END IF;
      IF e.requires_approval AND NEW.status = 'confirmed' THEN
        RAISE EXCEPTION 'This event needs host approval; register as pending_approval' USING ERRCODE = 'check_violation';
      END IF;
    END IF;
  END IF;
  IF NEW.status IN ('confirmed','attended') AND (TG_OP = 'INSERT' OR OLD.status NOT IN ('confirmed','attended')) THEN
    SELECT count(*) INTO cnt FROM event_registrations
     WHERE event_id = NEW.event_id AND status IN ('confirmed','attended') AND id <> NEW.id;
    IF cnt >= e.capacity THEN
      RAISE EXCEPTION 'Event is full (capacity %)', e.capacity USING ERRCODE = 'check_violation';
    END IF;
    NEW.confirmed_at := COALESCE(NEW.confirmed_at, now());
  END IF;
  IF NEW.status = 'cancelled' AND (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM 'cancelled') THEN
    NEW.cancelled_at := COALESCE(NEW.cancelled_at, now());
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_registration_01_guard BEFORE INSERT OR UPDATE ON event_registrations
  FOR EACH ROW EXECUTE FUNCTION fn_registration_guard();

-- published <-> full follows confirmed headcount
CREATE OR REPLACE FUNCTION fn_registration_after() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE e events%ROWTYPE; cnt integer;
BEGIN
  SELECT * INTO e FROM events WHERE id = NEW.event_id;
  SELECT count(*) INTO cnt FROM event_registrations WHERE event_id = NEW.event_id AND status IN ('confirmed','attended');
  IF e.status = 'published' AND cnt >= e.capacity THEN
    UPDATE events SET status = 'full' WHERE id = e.id;
  ELSIF e.status = 'full' AND cnt < e.capacity THEN
    UPDATE events SET status = 'published' WHERE id = e.id;
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_registration_02_after AFTER INSERT OR UPDATE OF status ON event_registrations
  FOR EACH ROW EXECUTE FUNCTION fn_registration_after();

-- ---------- chat: the acceptance gate (principle 2) --------------------
CREATE OR REPLACE FUNCTION fn_thread_origin_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE t chat_threads%ROWTYPE; ok boolean := false; i invitations%ROWTYPE; a applications%ROWTYPE;
        r event_registrations%ROWTYPE; q collab_requests%ROWTYPE;
BEGIN
  SELECT * INTO t FROM chat_threads WHERE id = NEW.thread_id;
  IF NEW.origin_type = 'invitation' THEN
    SELECT * INTO i FROM invitations WHERE id = NEW.invitation_id;
    ok := i.status = 'accepted' AND t.thread_type = 'brand_creator' AND i.org_id = t.org_id AND i.creator_id = t.creator_id;
  ELSIF NEW.origin_type = 'application' THEN
    SELECT * INTO a FROM applications WHERE id = NEW.application_id;
    ok := a.status = 'accepted' AND t.thread_type = 'brand_creator' AND a.org_id = t.org_id AND a.creator_id = t.creator_id;
  ELSIF NEW.origin_type = 'event_registration' THEN
    SELECT * INTO r FROM event_registrations WHERE id = NEW.registration_id;
    ok := r.status IN ('confirmed','attended') AND t.thread_type = 'brand_creator' AND r.org_id = t.org_id AND r.creator_id = t.creator_id;
  ELSIF NEW.origin_type = 'collab_request' THEN
    SELECT * INTO q FROM collab_requests WHERE id = NEW.collab_request_id;
    ok := q.status = 'accepted' AND t.thread_type = 'creator_creator'
          AND LEAST(q.from_creator_id, q.to_creator_id) = LEAST(t.creator_id, t.other_creator_id)
          AND GREATEST(q.from_creator_id, q.to_creator_id) = GREATEST(t.creator_id, t.other_creator_id);
  END IF;
  IF NOT ok THEN
    RAISE EXCEPTION 'Chat opens only after acceptance of an invite, application, walk-in spot or collab request' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_thread_origin_guard BEFORE INSERT ON chat_thread_origins
  FOR EACH ROW EXECUTE FUNCTION fn_thread_origin_guard();

CREATE OR REPLACE FUNCTION fn_message_touch_thread() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  UPDATE chat_threads SET last_message_at = NEW.created_at WHERE id = NEW.thread_id;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_message_touch AFTER INSERT ON chat_messages FOR EACH ROW EXECUTE FUNCTION fn_message_touch_thread();

-- ---------- contract: locked once signed, content and signature rules --
CREATE OR REPLACE FUNCTION fn_contract_child_lock() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_version uuid; v_status contract_version_status;
BEGIN
  v_version := COALESCE(NEW.version_id, OLD.version_id);
  SELECT status INTO v_status FROM contract_versions WHERE id = v_version;
  IF v_status IS NOT NULL AND v_status NOT IN ('draft','internal_rejected') THEN
    RAISE EXCEPTION 'Contract version is % and can no longer be edited; create a new version', v_status USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN COALESCE(NEW, OLD);
END $$;
CREATE TRIGGER trg_clauses_lock      BEFORE INSERT OR UPDATE OR DELETE ON contract_clauses      FOR EACH ROW EXECUTE FUNCTION fn_contract_child_lock();
CREATE TRIGGER trg_milestones_lock   BEFORE INSERT OR UPDATE OR DELETE ON contract_milestones   FOR EACH ROW EXECUTE FUNCTION fn_contract_child_lock();
CREATE TRIGGER trg_cdeliverables_lock BEFORE INSERT OR UPDATE OR DELETE ON contract_deliverables FOR EACH ROW EXECUTE FUNCTION fn_contract_child_lock();

CREATE OR REPLACE FUNCTION fn_contract_content_error(p_version uuid, p_total numeric) RETURNS text LANGUAGE plpgsql AS $$
DECLARE v_sum numeric; n integer;
BEGIN
  SELECT count(*) INTO n FROM contract_deliverables WHERE version_id = p_version;
  IF n = 0 THEN RETURN 'contract needs at least one deliverable'; END IF;
  SELECT COALESCE(sum(amount), 0), count(*) INTO v_sum, n FROM contract_milestones WHERE version_id = p_version;
  IF n = 0 THEN RETURN 'contract needs at least one milestone (use one milestone for a single payment)'; END IF;
  IF v_sum <> p_total THEN RETURN format('milestones add up to %s but the contract total is %s', v_sum, p_total); END IF;
  IF EXISTS (SELECT 1 FROM contract_deliverables WHERE version_id = p_version AND milestone_id IS NULL) THEN
    RETURN 'every deliverable must be linked to a milestone';
  END IF;
  IF EXISTS (SELECT 1 FROM contract_milestones m WHERE m.version_id = p_version
              AND NOT EXISTS (SELECT 1 FROM contract_deliverables d WHERE d.milestone_id = m.id)) THEN
    RETURN 'every milestone must be released by at least one deliverable';
  END IF;
  RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION fn_contract_version_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_err text; d deals%ROWTYPE; pa creator_payout_accounts%ROWTYPE; ar approval_requests%ROWTYPE;
        cs contract_signatures%ROWTYPE; v_limit numeric; n integer;
BEGIN
  IF TG_OP = 'UPDATE' AND OLD.status = 'signed' THEN
    RAISE EXCEPTION 'A signed contract version is immutable' USING ERRCODE = 'restrict_violation';
  END IF;
  IF TG_OP = 'UPDATE' AND OLD.status IS NOT DISTINCT FROM NEW.status
     AND OLD.status NOT IN ('draft','internal_rejected') THEN
    -- only bookkeeping columns may move once the version has left draft
    IF NEW.total_amount IS DISTINCT FROM OLD.total_amount OR NEW.payee_payout_account_id IS DISTINCT FROM OLD.payee_payout_account_id
       OR NEW.revision_rounds_included IS DISTINCT FROM OLD.revision_rounds_included
       OR NEW.response_window_hours IS DISTINCT FROM OLD.response_window_hours THEN
      RAISE EXCEPTION 'Terms of a sent version cannot change; create a new version' USING ERRCODE = 'restrict_violation';
    END IF;
  END IF;

  IF TG_OP = 'UPDATE' AND OLD.status IS DISTINCT FROM NEW.status THEN
    IF NEW.status = 'pending_internal_approval' AND NEW.approval_request_id IS NULL THEN
      RAISE EXCEPTION 'Create an approval request before submitting for internal approval' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.status = 'sent' THEN
      IF NEW.requires_internal_approval THEN
        SELECT * INTO ar FROM approval_requests WHERE id = NEW.approval_request_id;
        IF NOT FOUND OR ar.status <> 'approved' THEN
          RAISE EXCEPTION 'Version is above the drafter approval limit and has no approved internal approval' USING ERRCODE = 'check_violation';
        END IF;
      END IF;
      v_err := fn_contract_content_error(NEW.id, NEW.total_amount);
      IF v_err IS NOT NULL THEN RAISE EXCEPTION 'Cannot send: %', v_err USING ERRCODE = 'check_violation'; END IF;
      NEW.sent_at := COALESCE(NEW.sent_at, now());
    END IF;
    IF NEW.status = 'accepted' THEN NEW.accepted_at := COALESCE(NEW.accepted_at, now()); END IF;
    IF NEW.status = 'signed' THEN
      SELECT * INTO d FROM deals WHERE id = NEW.deal_id;
      v_err := fn_contract_content_error(NEW.id, NEW.total_amount);
      IF v_err IS NOT NULL THEN RAISE EXCEPTION 'Cannot sign: %', v_err USING ERRCODE = 'check_violation'; END IF;
      IF NEW.currency <> d.currency THEN
        RAISE EXCEPTION 'Contract currency must match the deal currency' USING ERRCODE = 'check_violation';
      END IF;
      SELECT * INTO pa FROM creator_payout_accounts WHERE id = NEW.payee_payout_account_id;
      IF NOT FOUND OR pa.disabled_at IS NOT NULL OR pa.usable_from > now() OR pa.status NOT IN ('active','cooling_off') THEN
        RAISE EXCEPTION 'Payee payout account is not usable (disabled, unverified or inside the 48 hour cooling-off)' USING ERRCODE = 'check_violation';
      END IF;
      -- creator side
      SELECT count(*) INTO n FROM contract_signatures WHERE version_id = NEW.id AND party = 'creator';
      IF n = 0 THEN RAISE EXCEPTION 'The creator (or a manager with delegated signing) has not signed' USING ERRCODE = 'check_violation'; END IF;
      SELECT * INTO cs FROM contract_signatures WHERE version_id = NEW.id AND capacity = 'manager_delegated';
      IF FOUND AND cs.delegated_cap_amount < NEW.total_amount THEN
        RAISE EXCEPTION 'Contract total exceeds the manager delegated signing cap' USING ERRCODE = 'check_violation';
      END IF;
      -- brand side + second signatory above signing limit (B4)
      SELECT * INTO cs FROM contract_signatures WHERE version_id = NEW.id AND capacity = 'authorized_signatory';
      IF NOT FOUND THEN RAISE EXCEPTION 'No authorized signatory of the brand has signed' USING ERRCODE = 'check_violation'; END IF;
      v_limit := NULLIF(cs.authority_snapshot ->> 'signing_limit', '')::numeric;
      IF v_limit IS NOT NULL AND NEW.total_amount > v_limit
         AND NOT EXISTS (SELECT 1 FROM contract_signatures WHERE version_id = NEW.id AND capacity = 'second_signatory') THEN
        RAISE EXCEPTION 'Contract total % exceeds the signatory limit %; a second signatory is required', NEW.total_amount, v_limit USING ERRCODE = 'check_violation';
      END IF;
      NEW.signed_at := COALESCE(NEW.signed_at, now());
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_contract_01_guard BEFORE UPDATE ON contract_versions
  FOR EACH ROW EXECUTE FUNCTION fn_contract_version_guard();

CREATE OR REPLACE FUNCTION fn_contract_version_no_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status NOT IN ('draft','withdrawn','internal_rejected') THEN
    RAISE EXCEPTION 'Contract versions that were sent or signed are never deleted' USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN OLD;
END $$;
CREATE TRIGGER trg_contract_02_no_delete BEFORE DELETE ON contract_versions
  FOR EACH ROW EXECUTE FUNCTION fn_contract_version_no_delete();

-- Signing: authority is checked AND recorded at the moment of signing (X3), with step-up auth (principle 13)
CREATE OR REPLACE FUNCTION fn_signature_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v contract_versions%ROWTYPE; d deals%ROWTYPE; su step_up_events%ROWTYPE; a org_member_authority%ROWTYPE;
        m org_members%ROWTYPE; cm creator_managers%ROWTYPE; c creators%ROWTYPE; first_signer uuid;
BEGIN
  SELECT * INTO v FROM contract_versions WHERE id = NEW.version_id;
  IF v.status <> 'accepted' THEN
    RAISE EXCEPTION 'Only an accepted version can be signed (status %)', v.status USING ERRCODE = 'check_violation';
  END IF;
  SELECT * INTO d FROM deals WHERE id = NEW.deal_id;

  SELECT * INTO su FROM step_up_events WHERE id = NEW.step_up_event_id;
  IF su.user_id <> NEW.signer_user_id OR NOT su.succeeded OR su.consumed_at IS NOT NULL
     OR (su.expires_at IS NOT NULL AND su.expires_at < now())
     OR su.purpose NOT IN ('contract_signature','contract_acceptance') THEN
    RAISE EXCEPTION 'A fresh, successful re-authentication (biometric where available) is required to sign' USING ERRCODE = 'check_violation';
  END IF;
  NEW.auth_method := su.method;

  IF NEW.party = 'brand' THEN
    SELECT * INTO m FROM org_members WHERE id = NEW.org_member_id;
    IF NEW.org_id <> d.org_id OR m.org_id <> d.org_id OR m.user_id <> NEW.signer_user_id OR m.status <> 'active' THEN
      RAISE EXCEPTION 'Signer is not an active member of the brand organization on this deal' USING ERRCODE = 'check_violation';
    END IF;
    SELECT * INTO a FROM org_member_authority WHERE member_id = NEW.org_member_id;
    IF NOT FOUND OR NOT a.is_authorized_signatory THEN
      RAISE EXCEPTION 'Signer does not hold the Authorized Signatory flag' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.capacity = 'second_signatory' THEN
      SELECT signer_user_id INTO first_signer FROM contract_signatures WHERE version_id = NEW.version_id AND capacity = 'authorized_signatory';
      IF first_signer IS NULL OR first_signer = NEW.signer_user_id THEN
        RAISE EXCEPTION 'The second signatory must be a different person from the first signatory' USING ERRCODE = 'check_violation';
      END IF;
    END IF;
    NEW.authority_snapshot := NEW.authority_snapshot
      || jsonb_build_object('signing_limit', a.signing_limit, 'is_authorized_signatory', a.is_authorized_signatory, 'member_id', a.member_id);
  ELSE
    SELECT * INTO c FROM creators WHERE id = NEW.creator_id;
    IF NEW.creator_id <> d.creator_id THEN RAISE EXCEPTION 'Wrong creator for this deal' USING ERRCODE = 'check_violation'; END IF;
    IF NEW.capacity = 'creator' AND c.owner_user_id <> NEW.signer_user_id THEN
      RAISE EXCEPTION 'Only the creator can sign as the creator' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.capacity = 'manager_delegated' THEN
      SELECT * INTO cm FROM creator_managers WHERE id = NEW.creator_manager_id;
      IF cm.creator_id <> NEW.creator_id OR cm.manager_user_id <> NEW.signer_user_id OR cm.status <> 'active'
         OR NOT cm.delegated_signing_enabled OR cm.delegated_signing_cap < v.total_amount THEN
        RAISE EXCEPTION 'Manager does not hold delegated signing for a contract of this size' USING ERRCODE = 'check_violation';
      END IF;
      NEW.delegated_cap_amount := cm.delegated_signing_cap;
    END IF;
  END IF;
  UPDATE step_up_events SET consumed_at = now() WHERE id = NEW.step_up_event_id;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_signature_01_guard BEFORE INSERT ON contract_signatures
  FOR EACH ROW EXECUTE FUNCTION fn_signature_guard();

-- ---------- deal activation (principle 4) ------------------------------
CREATE OR REPLACE FUNCTION fn_deal_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v contract_versions%ROWTYPE;
BEGIN
  IF TG_OP = 'UPDATE' THEN
    IF OLD.org_id <> NEW.org_id OR OLD.creator_id <> NEW.creator_id THEN
      RAISE EXCEPTION 'The parties of a deal cannot change' USING ERRCODE = 'restrict_violation';
    END IF;
    IF OLD.signed_version_id IS NOT NULL AND (NEW.signed_version_id IS DISTINCT FROM OLD.signed_version_id
       OR NEW.payee_payout_account_id IS DISTINCT FROM OLD.payee_payout_account_id
       OR NEW.total_amount IS DISTINCT FROM OLD.total_amount OR NEW.currency <> OLD.currency) THEN
      RAISE EXCEPTION 'Signed deal terms and payee are locked' USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.signed_version_id IS NOT NULL AND OLD.signed_version_id IS NULL THEN
      SELECT * INTO v FROM contract_versions WHERE id = NEW.signed_version_id;
      IF v.status <> 'signed' THEN
        RAISE EXCEPTION 'signed_version_id must reference a signed contract version' USING ERRCODE = 'check_violation';
      END IF;
      NEW.total_amount := v.total_amount;
      NEW.payee_payout_account_id := v.payee_payout_account_id;
      NEW.response_window_hours := v.response_window_hours;
    END IF;
    IF NEW.status = 'active' AND OLD.status = 'pending_funding' THEN
      IF NOT EXISTS (SELECT 1 FROM payment_holds WHERE deal_id = NEW.id AND status IN ('held','partially_released','released')) THEN
        RAISE EXCEPTION 'A deal becomes Active only with a protected payment hold in place' USING ERRCODE = 'check_violation';
      END IF;
      NEW.activated_at := COALESCE(NEW.activated_at, now());
    END IF;
    IF NEW.status = 'completed' AND OLD.status IS DISTINCT FROM 'completed' THEN NEW.completed_at := COALESCE(NEW.completed_at, now()); END IF;
    IF NEW.status = 'cancelled' AND OLD.status IS DISTINCT FROM 'cancelled' THEN NEW.cancelled_at := COALESCE(NEW.cancelled_at, now()); END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_deal_01_guard BEFORE UPDATE ON deals FOR EACH ROW EXECUTE FUNCTION fn_deal_guard();

-- At signing, the contract becomes the live milestone and deliverable rows
CREATE OR REPLACE FUNCTION fn_deal_materialize() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v contract_versions%ROWTYPE;
BEGIN
  SELECT * INTO v FROM contract_versions WHERE id = NEW.signed_version_id;
  INSERT INTO milestones(deal_id, contract_milestone_id, position, title, amount, due_at)
    SELECT NEW.id, cm.id, cm.position, cm.title, cm.amount, cm.due_at FROM contract_milestones cm WHERE cm.version_id = v.id;
  INSERT INTO deliverables(deal_id, contract_deliverable_id, milestone_id, position, title, description, platform, quantity, due_at, acceptance_criteria, rounds_included)
    SELECT NEW.id, cd.id, ms.id, cd.position, cd.title, cd.description, cd.platform, cd.quantity, cd.due_at, cd.acceptance_criteria, v.revision_rounds_included
      FROM contract_deliverables cd JOIN milestones ms ON ms.contract_milestone_id = cd.milestone_id
     WHERE cd.version_id = v.id;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_deal_02_materialize AFTER UPDATE OF signed_version_id ON deals
  FOR EACH ROW WHEN (OLD.signed_version_id IS NULL AND NEW.signed_version_id IS NOT NULL) EXECUTE FUNCTION fn_deal_materialize();

-- ---------- execution: revision rounds, protected hold, release -------
CREATE OR REPLACE FUNCTION fn_deliverable_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status = 'changes_requested' AND OLD.status IS DISTINCT FROM 'changes_requested' THEN
    NEW.revisions_used := OLD.revisions_used + 1;     -- CHECK (revisions_used <= rounds_included) stops endless loops
  END IF;
  IF NEW.status = 'submitted' AND OLD.status IS DISTINCT FROM 'submitted' THEN NEW.submitted_at := now(); END IF;
  IF NEW.status = 'approved' AND OLD.status IS DISTINCT FROM 'approved' THEN NEW.approved_at := COALESCE(NEW.approved_at, now()); END IF;
  IF NEW.status = 'rejected' AND OLD.status IS DISTINCT FROM 'rejected' THEN NEW.rejected_at := COALESCE(NEW.rejected_at, now()); END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_deliverable_01_guard BEFORE UPDATE OF status ON deliverables
  FOR EACH ROW EXECUTE FUNCTION fn_deliverable_guard();

CREATE OR REPLACE FUNCTION fn_payment_hold_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d deals%ROWTYPE; m org_members%ROWTYPE; v_live numeric;
BEGIN
  SELECT * INTO d FROM deals WHERE id = NEW.deal_id;
  IF d.signed_version_id IS NULL THEN
    RAISE EXCEPTION 'A protected hold can be placed only after both parties signed' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.currency <> d.currency THEN RAISE EXCEPTION 'Hold currency must match the deal' USING ERRCODE = 'check_violation'; END IF;
  SELECT * INTO m FROM org_members WHERE id = NEW.funder_member_id;
  IF m.org_id <> d.org_id THEN RAISE EXCEPTION 'Funder is not a member of the deal organization' USING ERRCODE = 'check_violation'; END IF;
  IF TG_OP = 'INSERT' THEN
    SELECT COALESCE(sum(amount), 0) INTO v_live FROM payment_holds WHERE deal_id = NEW.deal_id AND status NOT IN ('failed','cancelled');
    IF v_live + NEW.amount > d.total_amount THEN
      RAISE EXCEPTION 'Holds (% + %) would exceed the contract total %', v_live, NEW.amount, d.total_amount USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  IF NEW.status IN ('held') AND (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM 'held') THEN
    NEW.authorized_at := COALESCE(NEW.authorized_at, now());
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_hold_01_guard BEFORE INSERT OR UPDATE ON payment_holds
  FOR EACH ROW EXECUTE FUNCTION fn_payment_hold_guard();

CREATE OR REPLACE FUNCTION fn_payment_release_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d deals%ROWTYPE; dl deliverables%ROWTYPE; h payment_holds%ROWTYPE; m org_members%ROWTYPE;
        a org_member_authority%ROWTYPE; v_used numeric; v_refunded numeric;
BEGIN
  IF TG_OP = 'UPDATE' THEN
    IF NEW.amount <> OLD.amount OR NEW.deal_id <> OLD.deal_id OR NEW.hold_id <> OLD.hold_id
       OR NEW.requested_by_member_id IS DISTINCT FROM OLD.requested_by_member_id
       OR NEW.payee_payout_account_id <> OLD.payee_payout_account_id
       OR NEW.deliverable_id IS DISTINCT FROM OLD.deliverable_id THEN
      RAISE EXCEPTION 'A payment release is immutable apart from its status and approval fields' USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.status = 'paid' AND OLD.status IS DISTINCT FROM 'paid' THEN NEW.paid_at := COALESCE(NEW.paid_at, now()); END IF;
    IF NEW.second_approver_member_id IS NOT NULL AND OLD.second_approver_member_id IS NULL THEN
      NEW.second_approved_at := COALESCE(NEW.second_approved_at, now());
    END IF;
    RETURN NEW;
  END IF;

  SELECT * INTO d FROM deals WHERE id = NEW.deal_id;
  SELECT * INTO h FROM payment_holds WHERE id = NEW.hold_id;
  IF NEW.currency <> d.currency OR h.currency <> d.currency THEN
    RAISE EXCEPTION 'Currency mismatch on release' USING ERRCODE = 'check_violation';
  END IF;

  IF NEW.release_kind = 'milestone_approval' THEN
    IF d.status <> 'active' THEN RAISE EXCEPTION 'Funds are released only on an active deal (status %)', d.status USING ERRCODE = 'check_violation'; END IF;
    IF h.status NOT IN ('held','partially_released') THEN
      RAISE EXCEPTION 'Hold is %, not releasable (frozen holds are settled through the dispute)', h.status USING ERRCODE = 'check_violation';
    END IF;
    SELECT * INTO dl FROM deliverables WHERE id = NEW.deliverable_id;
    IF dl.status <> 'approved' THEN
      RAISE EXCEPTION 'Money follows proof: the deliverable must be approved before release' USING ERRCODE = 'check_violation';
    END IF;
    IF dl.milestone_id IS DISTINCT FROM NEW.milestone_id THEN
      RAISE EXCEPTION 'Release must be for the milestone linked to the approved deliverable' USING ERRCODE = 'check_violation';
    END IF;
    IF dl.approved_by_member_id IS DISTINCT FROM NEW.approved_deliverable_by_member_id THEN
      RAISE EXCEPTION 'approved_deliverable_by_member_id must be the person who approved the work' USING ERRCODE = 'check_violation';
    END IF;
    SELECT * INTO m FROM org_members WHERE id = NEW.requested_by_member_id;
    IF m.org_id <> d.org_id THEN RAISE EXCEPTION 'Releaser is not a member of the deal organization' USING ERRCODE = 'check_violation'; END IF;
    SELECT * INTO a FROM org_member_authority WHERE member_id = NEW.requested_by_member_id;
    IF NOT FOUND THEN
      NEW.release_limit_snapshot := 0;
      NEW.requires_second_approval := true;
    ELSE
      NEW.release_limit_snapshot := a.release_limit;
      NEW.requires_second_approval := (a.release_limit IS NOT NULL AND NEW.amount > a.release_limit);
    END IF;
    IF NEW.requires_second_approval AND NEW.status NOT IN ('requested','pending_second_approval','cancelled','failed') THEN
      RAISE EXCEPTION 'Release above the release limit must wait for a second approver' USING ERRCODE = 'check_violation';
    END IF;
  ELSE
    IF h.status <> 'frozen' THEN
      RAISE EXCEPTION 'Dispute settlements are paid out of a frozen hold' USING ERRCODE = 'check_violation';
    END IF;
  END IF;

  SELECT COALESCE(sum(amount), 0) INTO v_used FROM payment_releases
   WHERE hold_id = NEW.hold_id AND status NOT IN ('cancelled','failed') AND id <> NEW.id;
  SELECT COALESCE(sum(amount), 0) INTO v_refunded FROM payment_refunds
   WHERE hold_id = NEW.hold_id AND status NOT IN ('cancelled','failed');
  IF v_used + v_refunded + NEW.amount > h.amount THEN
    RAISE EXCEPTION 'Release of % exceeds the funds remaining in the hold (%)', NEW.amount, h.amount - v_used - v_refunded USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_release_01_guard BEFORE INSERT OR UPDATE ON payment_releases
  FOR EACH ROW EXECUTE FUNCTION fn_payment_release_guard();

-- ---------- disputes ----------------------------------------------------
CREATE OR REPLACE FUNCTION fn_dispute_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d deals%ROWTYPE; dl deliverables%ROWTYPE;
BEGIN
  SELECT * INTO d FROM deals WHERE id = NEW.deal_id;
  IF d.status <> 'active' THEN
    RAISE EXCEPTION 'A dispute can be raised only on an active deal (status %)', d.status USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.reason = 'revision_rounds_exhausted' THEN
    SELECT * INTO dl FROM deliverables WHERE id = NEW.deliverable_id;
    IF NOT FOUND OR dl.revisions_used < dl.rounds_included THEN
      RAISE EXCEPTION 'Included revision rounds are not used up yet' USING ERRCODE = 'check_violation';
    END IF;
  ELSIF NEW.reason = 'deadline_missed' THEN
    IF NEW.deliverable_id IS NOT NULL THEN
      SELECT * INTO dl FROM deliverables WHERE id = NEW.deliverable_id;
      IF dl.due_at IS NULL OR dl.due_at > now() THEN
        RAISE EXCEPTION 'The deliverable deadline has not passed' USING ERRCODE = 'check_violation';
      END IF;
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_dispute_01_guard BEFORE INSERT ON disputes FOR EACH ROW EXECUTE FUNCTION fn_dispute_guard();

-- Confirming a dispute freezes the money and the deal
CREATE OR REPLACE FUNCTION fn_dispute_freeze() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  UPDATE deals SET status_before_dispute = status, status = 'disputed', funding_status = 'frozen'
   WHERE id = NEW.deal_id AND status = 'active';
  UPDATE payment_holds SET status = 'frozen' WHERE deal_id = NEW.deal_id AND status IN ('held','partially_released');
  IF NEW.deliverable_id IS NOT NULL THEN
    UPDATE deliverables SET status = 'disputed' WHERE id = NEW.deliverable_id AND status IN ('under_review','changes_requested');
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_dispute_02_freeze AFTER UPDATE OF status ON disputes
  FOR EACH ROW WHEN (OLD.status = 'pending_confirmation' AND NEW.status = 'evidence_open') EXECUTE FUNCTION fn_dispute_freeze();

CREATE OR REPLACE FUNCTION fn_dispute_evidence_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE x disputes%ROWTYPE;
BEGIN
  SELECT * INTO x FROM disputes WHERE id = NEW.dispute_id;
  IF x.status <> 'evidence_open' OR now() > x.evidence_closes_at THEN
    RAISE EXCEPTION 'The evidence window is closed' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_evidence_01_guard BEFORE INSERT ON dispute_evidence FOR EACH ROW EXECUTE FUNCTION fn_dispute_evidence_guard();

-- ---------- reviews: reveal together (principle 6) ---------------------
CREATE OR REPLACE FUNCTION fn_review_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE cy review_cycles%ROWTYPE;
BEGIN
  SELECT * INTO cy FROM review_cycles WHERE id = NEW.cycle_id;
  IF TG_OP = 'UPDATE' AND OLD.status <> 'draft' AND cy.revealed_at IS NOT NULL THEN
    RAISE EXCEPTION 'Revealed reviews cannot be edited' USING ERRCODE = 'restrict_violation';
  END IF;
  IF NEW.status = 'submitted' AND (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM 'submitted') THEN
    IF now() > cy.closes_at THEN RAISE EXCEPTION 'The review window has closed' USING ERRCODE = 'check_violation'; END IF;
    NEW.submitted_at := COALESCE(NEW.submitted_at, now());
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_review_01_guard BEFORE INSERT OR UPDATE ON reviews FOR EACH ROW EXECUTE FUNCTION fn_review_guard();

-- Called by the scheduler: reveal a cycle when both reviews are in, or when the window closes
CREATE OR REPLACE FUNCTION fn_reveal_due_reviews() RETURNS integer LANGUAGE plpgsql AS $$
DECLARE n integer;
BEGIN
  UPDATE review_cycles c SET revealed_at = now()
   WHERE c.revealed_at IS NULL
     AND (now() >= c.closes_at
          OR (SELECT count(*) FROM reviews r WHERE r.cycle_id = c.id AND r.status = 'submitted') = 2);
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

-- ---------- updated_at on every table that has the column ---------------
DO $$
DECLARE r record;
BEGIN
  FOR r IN
    SELECT c.table_name FROM information_schema.columns c
      JOIN information_schema.tables t ON t.table_schema = c.table_schema AND t.table_name = c.table_name
     WHERE c.table_schema = 'public' AND c.column_name = 'updated_at' AND t.table_type = 'BASE TABLE'
  LOOP
    EXECUTE format('CREATE TRIGGER trg_%I_updated_at BEFORE UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at()', r.table_name, r.table_name);
  END LOOP;
END $$;
