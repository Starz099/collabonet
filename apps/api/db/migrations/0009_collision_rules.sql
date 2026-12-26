-- Phase 7: collision rules.

-- R3: one contact per (company, manager). strict blocks, warn only shows who is in contact, off ignores it.
ALTER TABLE org_settings ADD COLUMN manager_contact_lock text NOT NULL DEFAULT 'strict'
  CONSTRAINT org_settings_manager_contact_lock_check CHECK (manager_contact_lock IN ('strict','warn','off'));

-- Every company has a settings row, so the API reads its rules from the database and not from code.
INSERT INTO org_settings(org_id) SELECT id FROM organizations ON CONFLICT DO NOTHING;

-- R11: one live route per (brief, creator): the creator's own application or the brand's invitation.
-- (The agency route joins this check in Phase 12.) The advisory lock makes two racing writes queue up.
CREATE FUNCTION fn_one_route_per_brief() RETURNS trigger LANGUAGE plpgsql AS $$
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
  RETURN NEW;
END $$;
CREATE TRIGGER trg_one_route_application BEFORE INSERT OR UPDATE OF status ON applications
  FOR EACH ROW EXECUTE FUNCTION fn_one_route_per_brief();
CREATE TRIGGER trg_one_route_invitation BEFORE INSERT OR UPDATE OF status ON invitations
  FOR EACH ROW EXECUTE FUNCTION fn_one_route_per_brief();

-- The inactivity clock: a message from the relationship owner counts as activity and clears the warning.
CREATE FUNCTION fn_claim_owner_message() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  UPDATE outreach_claims c SET last_owner_activity_at = now(), inactivity_warning_sent_at = NULL
    FROM chat_threads t, org_members m
   WHERE t.id = NEW.thread_id AND c.org_id = t.org_id AND c.creator_id = t.creator_id AND c.released_at IS NULL
     AND m.id = c.owner_member_id AND m.user_id = NEW.sender_user_id;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_claim_owner_message AFTER INSERT ON chat_messages
  FOR EACH ROW EXECUTE FUNCTION fn_claim_owner_message();
