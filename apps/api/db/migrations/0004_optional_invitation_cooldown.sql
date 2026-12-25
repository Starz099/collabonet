-- An organization can explicitly configure a zero-day cooldown.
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
    IF v_days > 0 THEN
      v_until := now() + make_interval(days => v_days);
      IF NEW.brief_id IS NOT NULL THEN
        INSERT INTO outreach_cooldowns(org_id, creator_id, brief_id, invitation_id, until)
        VALUES (NEW.org_id, NEW.creator_id, NEW.brief_id, NEW.id, v_until)
        ON CONFLICT (org_id, creator_id, brief_id) WHERE brief_id IS NOT NULL
        DO UPDATE SET starts_at = now(), until = EXCLUDED.until, invitation_id = EXCLUDED.invitation_id;
      ELSE
        INSERT INTO outreach_cooldowns(org_id, creator_id, event_id, invitation_id, until)
        VALUES (NEW.org_id, NEW.creator_id, NEW.event_id, NEW.id, v_until)
        ON CONFLICT (org_id, creator_id, event_id) WHERE event_id IS NOT NULL
        DO UPDATE SET starts_at = now(), until = EXCLUDED.until, invitation_id = EXCLUDED.invitation_id;
      END IF;
    END IF;
    PERFORM fn_release_claim_if_idle(NEW.claim_id, 'invite_rejected');
  ELSIF NEW.status = 'expired' THEN
    PERFORM fn_release_claim_if_idle(NEW.claim_id, 'invite_expired');
  ELSIF NEW.status = 'withdrawn' THEN
    PERFORM fn_release_claim_if_idle(NEW.claim_id, 'invite_withdrawn');
  END IF;
  RETURN NULL;
END $$;
