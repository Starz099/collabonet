-- Fix systemic owner authority gaps, org.pitches.draft.create scope, and stale chat_participants on agency revoke.

-- 1. Backfill unrestricted authority for all existing organization owners.
-- New owners created via onboarding/demo previously got default (false, false, 0, 0, 0, 0) rows.
INSERT INTO org_member_authority(
  org_id, member_id, is_authorized_signatory, is_funder,
  approval_limit, signing_limit, release_limit, spend_limit
)
SELECT o.id, m.id, true, true, NULL, NULL, NULL, NULL
FROM organizations o
JOIN org_members m ON m.org_id = o.id AND m.user_id = o.owner_user_id
WHERE o.owner_user_id IS NOT NULL
ON CONFLICT (member_id) DO UPDATE SET
  is_authorized_signatory = true,
  is_funder = true,
  approval_limit = NULL,
  signing_limit = NULL,
  release_limit = NULL,
  spend_limit = NULL,
  updated_at = now();

-- 2. Recognize organizations.owner_user_id in fn_signature_guard so owners are never blocked by
-- missing/default org_member_authority rows or forced into a second signatory.
CREATE OR REPLACE FUNCTION fn_signature_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v contract_versions%ROWTYPE; d deals%ROWTYPE; su step_up_events%ROWTYPE; a org_member_authority%ROWTYPE;
        m org_members%ROWTYPE; cm creator_managers%ROWTYPE; c creators%ROWTYPE; first_signer uuid; v_owner uuid;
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
    IF NEW.capacity = 'second_signatory' THEN
      SELECT signer_user_id INTO first_signer FROM contract_signatures WHERE version_id = NEW.version_id AND capacity = 'authorized_signatory';
      IF first_signer IS NULL OR first_signer = NEW.signer_user_id THEN
        RAISE EXCEPTION 'The second signatory must be a different person from the first signatory' USING ERRCODE = 'check_violation';
      END IF;
    END IF;
    SELECT owner_user_id INTO v_owner FROM organizations WHERE id = d.org_id;
    IF v_owner IS NOT NULL AND NEW.signer_user_id = v_owner THEN
      NEW.authority_snapshot := NEW.authority_snapshot
        || jsonb_build_object('signing_limit', NULL, 'is_authorized_signatory', true, 'member_id', NEW.org_member_id, 'owner', true);
    ELSE
      SELECT * INTO a FROM org_member_authority WHERE member_id = NEW.org_member_id;
      IF NOT FOUND OR NOT a.is_authorized_signatory THEN
        RAISE EXCEPTION 'Signer does not hold the Authorized Signatory flag' USING ERRCODE = 'check_violation';
      END IF;
      NEW.authority_snapshot := NEW.authority_snapshot
        || jsonb_build_object('signing_limit', a.signing_limit, 'is_authorized_signatory', a.is_authorized_signatory, 'member_id', a.member_id);
    END IF;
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

-- 3. Recognize organizations.owner_user_id in fn_payment_release_guard so owners are never stuck in
-- pending_second_approval with nobody to approve.
CREATE OR REPLACE FUNCTION fn_payment_release_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d deals%ROWTYPE; dl deliverables%ROWTYPE; h payment_holds%ROWTYPE; m org_members%ROWTYPE;
        a org_member_authority%ROWTYPE; v_used numeric; v_refunded numeric; v_owner uuid;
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
    SELECT owner_user_id INTO v_owner FROM organizations WHERE id = d.org_id;
    IF v_owner IS NOT NULL AND m.user_id = v_owner THEN
      NEW.release_limit_snapshot := NULL;
      NEW.requires_second_approval := false;
    ELSE
      SELECT * INTO a FROM org_member_authority WHERE member_id = NEW.requested_by_member_id;
      IF NOT FOUND THEN
        NEW.release_limit_snapshot := 0;
        NEW.requires_second_approval := true;
      ELSE
        NEW.release_limit_snapshot := a.release_limit;
        NEW.requires_second_approval := (a.release_limit IS NOT NULL AND NEW.amount > a.release_limit);
      END IF;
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

-- 4. Allow organization-scoped roles (like the seeded Account Lead template) to start pitches.
UPDATE permissions
SET allowed_scopes = array_append(allowed_scopes, 'organization')
WHERE key = 'org.pitches.draft.create'
  AND NOT ('organization' = ANY(allowed_scopes));

-- 5. Close live chat_participants rows when agency representation ends so the same user can rejoin later.
CREATE OR REPLACE FUNCTION fn_revoke_agency_managers(p_creator uuid, p_agency uuid, p_reason text) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE revoked integer;
BEGIN
  UPDATE creator_manager_actions a SET status = 'cancelled'
   WHERE a.creator_id = p_creator AND a.status = 'pending'
     AND a.manager_id IN (SELECT id FROM creator_managers WHERE creator_id = p_creator AND via_org_id = p_agency);
  UPDATE chat_participants cp SET removed_at = now()
   WHERE cp.removed_at IS NULL
     AND cp.creator_manager_id IN (SELECT id FROM creator_managers WHERE creator_id = p_creator AND via_org_id = p_agency AND revoked_at IS NULL);
  UPDATE creator_managers SET status = 'revoked', revoked_at = now(), revoked_reason = p_reason
   WHERE creator_id = p_creator AND via_org_id = p_agency AND revoked_at IS NULL;
  GET DIAGNOSTICS revoked = ROW_COUNT;
  RETURN revoked;
END $$;
