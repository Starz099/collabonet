-- Notification delivery that survives failures, never tells one person twice, and also reaches the creator side.
-- Limits live in job_settings (read by the API at run time), not in code.

CREATE TABLE job_settings (
  key         text PRIMARY KEY,
  value       integer NOT NULL CHECK (value >= 0),
  description text NOT NULL
);
INSERT INTO job_settings(key, value, description) VALUES
  ('notification_max_attempts', 5, 'Delivery attempts for one outbox row before it is marked dead.'),
  ('notification_backoff_seconds', 60, 'Wait before the first retry. Each later retry doubles it.'),
  ('notification_backoff_max_seconds', 3600, 'Upper bound for the wait between two attempts.'),
  ('notification_batch_size', 200, 'Outbox rows one dispatch run takes.');

-- ------------------------------------------------------------------------------------ outbox retries
ALTER TABLE notification_outbox
  ADD COLUMN attempts        integer NOT NULL DEFAULT 0,
  ADD COLUMN last_error      text,                                -- exception class name only: messages can carry data
  ADD COLUMN next_attempt_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN dead_at         timestamptz,                         -- set when attempts reach the limit; needs a person
  ADD COLUMN creator_id      uuid REFERENCES creators(id) ON DELETE CASCADE;
ALTER TABLE notification_outbox ALTER COLUMN org_id DROP NOT NULL;
ALTER TABLE notification_outbox
  ADD CONSTRAINT outbox_has_audience CHECK (org_id IS NOT NULL OR creator_id IS NOT NULL),
  ADD CONSTRAINT outbox_not_both_done_and_dead CHECK (processed_at IS NULL OR dead_at IS NULL);
DROP INDEX idx_outbox_pending;
CREATE INDEX idx_outbox_due ON notification_outbox(next_attempt_at, id) WHERE processed_at IS NULL AND dead_at IS NULL;
CREATE INDEX idx_outbox_dead ON notification_outbox(dead_at) WHERE dead_at IS NOT NULL;

-- ------------------------------------------------------------------------------------ no double delivery
-- One key per delivered event. The same key can reach a person only once, whoever tries to write it.
ALTER TABLE notifications ADD COLUMN dedupe_key text;
CREATE UNIQUE INDEX uq_notifications_dedupe ON notifications(recipient_user_id, dedupe_key) WHERE dedupe_key IS NOT NULL;

-- ------------------------------------------------------------------------------------ creator-side types
-- side 'creator': told are the creator's owner and the managers whose creator role grants permission_key.
ALTER TABLE notification_types ADD COLUMN side text NOT NULL DEFAULT 'brand' CHECK (side IN ('brand','creator'));

INSERT INTO notification_types(type, label, title, body, link_template, routed_reason, permission_key, holders_mode,
                               can_disable, sort_order, side) VALUES
  ('deliverable.approved', 'A deliverable is approved', 'Deliverable approved', '{subject}',
   '/creator/deals/{deal_id}', 'creator_owner', 'creator.deliverables.list.view', 'always', false, 15, 'creator'),
  ('deliverable.changes_requested', 'Changes are requested on a deliverable', 'Changes requested', '{subject}',
   '/creator/deals/{deal_id}', 'creator_owner', 'creator.deliverables.list.view', 'always', false, 16, 'creator');

CREATE FUNCTION fn_outbox_emit_creator(p_type text, p_creator uuid, p_entity_type text, p_entity uuid, p_deal uuid,
                                       p_payload jsonb) RETURNS void LANGUAGE sql AS $$
  INSERT INTO notification_outbox(type, creator_id, entity_type, entity_id, deal_id, payload)
  VALUES (p_type, p_creator, p_entity_type, p_entity, p_deal, COALESCE(p_payload, '{}'))
$$;

CREATE FUNCTION fn_outbox_review() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d deals%ROWTYPE; x deliverables%ROWTYPE;
BEGIN
  SELECT x2.* INTO x FROM deliverables x2 JOIN deliverable_submissions s ON s.deliverable_id = x2.id WHERE s.id = NEW.submission_id;
  SELECT * INTO d FROM deals WHERE id = x.deal_id;
  IF d.id IS NULL THEN RETURN NULL; END IF;
  IF NEW.decision::text IN ('approved', 'changes_requested') THEN
    PERFORM fn_outbox_emit_creator('deliverable.' || NEW.decision::text, d.creator_id, 'deliverable', x.id, d.id,
      jsonb_build_object('subject', x.title || ' on ' || d.title, 'comments', NEW.comments));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_outbox_review AFTER INSERT ON deliverable_reviews
  FOR EACH ROW EXECUTE FUNCTION fn_outbox_review();
