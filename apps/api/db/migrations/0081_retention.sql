-- Retention that is enforced: chat history is deleted, the append-only audit log is archived, and the export-link
-- setting is removed because exports are returned inline and never stored.

INSERT INTO job_settings(key, value, description) VALUES
  ('retention_batch_size', 500, 'Rows one retention batch moves or deletes, per company.'),
  ('retention_max_batches', 20, 'Retention batches per company in one daily run. The rest waits for the next run.');

-- ------------------------------------------------------------------------------------ export_link_days
-- data_exports exists but no code writes to it, and creator_exports only counts exports for a daily limit.
DELETE FROM company_setting_values WHERE key = 'export_link_days';
DELETE FROM company_setting_definitions WHERE key = 'export_link_days';

-- The two remaining settings are now enforced: drop the warning added by 0071.
UPDATE company_setting_definitions
   SET description = btrim(replace(description, 'Saved now; nothing is deleted automatically yet.', ''))
 WHERE key IN ('audit_retention_months', 'chat_retention_months');
UPDATE company_setting_definitions SET description = 'Entries older than this move to the audit archive. They are not deleted.'
 WHERE key = 'audit_retention_months';
UPDATE company_setting_definitions SET description = '0 keeps chat history for as long as the company exists. Older messages and their files are deleted; messages cited in a dispute are kept.'
 WHERE key = 'chat_retention_months';

-- ------------------------------------------------------------------------------------ audit archive
-- audit_log is append-only (trg_audit_log_immutable -> fn_block_mutation). Old rows move to audit_log_archive, which is
-- append-only too. The one allowed delete is a row whose identical copy is already in the archive, made by
-- fn_archive_audit_log (it sets a transaction-local flag).
CREATE TABLE audit_log_archive (LIKE audit_log, archived_at timestamptz NOT NULL DEFAULT now());
ALTER TABLE audit_log_archive ADD PRIMARY KEY (id);
CREATE INDEX idx_audit_archive_org ON audit_log_archive(on_behalf_of_org_id, occurred_at DESC);
CREATE TRIGGER trg_audit_archive_immutable BEFORE UPDATE OR DELETE ON audit_log_archive
  FOR EACH ROW EXECUTE FUNCTION fn_block_mutation();

CREATE OR REPLACE FUNCTION fn_block_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_TABLE_NAME = 'audit_log' AND TG_OP = 'DELETE'
     AND current_setting('collabonet.audit_archiving', true) = 'on'
     AND EXISTS (SELECT 1 FROM audit_log_archive a WHERE a.id = OLD.id) THEN
    RETURN OLD;
  END IF;
  RAISE EXCEPTION '% on % is not allowed: table is append-only', TG_OP, TG_TABLE_NAME
    USING ERRCODE = 'restrict_violation';
END $$;

CREATE FUNCTION fn_archive_audit_log(p_org uuid, p_before timestamptz, p_batch integer) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE ids bigint[]; n integer;
BEGIN
  SELECT array_agg(id) INTO ids FROM (
    SELECT id FROM audit_log WHERE on_behalf_of_org_id = p_org AND occurred_at < p_before
    ORDER BY id LIMIT p_batch FOR UPDATE SKIP LOCKED) picked;
  IF ids IS NULL THEN RETURN 0; END IF;
  INSERT INTO audit_log_archive SELECT a.*, now() FROM audit_log a WHERE a.id = ANY(ids) ON CONFLICT (id) DO NOTHING;
  PERFORM set_config('collabonet.audit_archiving', 'on', true);
  DELETE FROM audit_log WHERE id = ANY(ids);
  GET DIAGNOSTICS n = ROW_COUNT;
  PERFORM set_config('collabonet.audit_archiving', 'off', true);
  RETURN n;
END $$;
REVOKE ALL ON FUNCTION fn_archive_audit_log(uuid, timestamptz, integer) FROM PUBLIC;

-- ------------------------------------------------------------------------------------ chat retention
-- Objects in the file store are not deleted here. Their keys are queued; a storage sweeper removes them.
CREATE TABLE storage_delete_queue (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  storage_key text NOT NULL UNIQUE,
  reason      text NOT NULL,
  queued_at   timestamptz NOT NULL DEFAULT now(),
  attempts    integer NOT NULL DEFAULT 0,
  deleted_at  timestamptz
);
CREATE INDEX idx_storage_delete_due ON storage_delete_queue(id) WHERE deleted_at IS NULL;

-- Deletes up to p_batch chat messages of one company older than p_before, with everything that hangs off them.
-- Messages cited as dispute evidence stay. Returns {messages, files_queued}.
CREATE FUNCTION fn_purge_chat(p_org uuid, p_before timestamptz, p_batch integer) RETURNS jsonb
LANGUAGE plpgsql AS $$
DECLARE ids uuid[]; fids uuid[]; f uuid; skey text; queued integer := 0; n integer;
BEGIN
  SELECT array_agg(id) INTO ids FROM (
    SELECT m.id FROM chat_messages m JOIN chat_threads t ON t.id = m.thread_id
    WHERE t.org_id = p_org AND m.created_at < p_before
      AND NOT EXISTS (SELECT 1 FROM dispute_evidence e WHERE e.chat_message_id = m.id)
    ORDER BY m.created_at, m.id LIMIT p_batch FOR UPDATE OF m SKIP LOCKED) picked;
  IF ids IS NULL THEN RETURN jsonb_build_object('messages', 0, 'files_queued', 0); END IF;
  SELECT array_agg(file_id) INTO fids FROM chat_message_attachments WHERE message_id = ANY(ids);
  UPDATE chat_messages SET reply_to_message_id = NULL WHERE reply_to_message_id = ANY(ids) AND NOT id = ANY(ids);
  UPDATE chat_read_state SET last_read_message_id = NULL WHERE last_read_message_id = ANY(ids);
  UPDATE chat_read_state SET delivered_message_id = NULL WHERE delivered_message_id = ANY(ids);
  DELETE FROM chat_ai_summaries WHERE from_message_id = ANY(ids) OR to_message_id = ANY(ids);
  DELETE FROM chat_message_revisions WHERE message_id = ANY(ids);
  DELETE FROM chat_message_attachments WHERE message_id = ANY(ids);  -- reactions go with the message (ON DELETE CASCADE)
  DELETE FROM chat_messages WHERE id = ANY(ids);
  GET DIAGNOSTICS n = ROW_COUNT;
  FOREACH f IN ARRAY COALESCE(fids, '{}') LOOP
    BEGIN
      DELETE FROM chat_uploads WHERE file_id = f;
      DELETE FROM files WHERE id = f RETURNING storage_key INTO skey;
      IF skey IS NOT NULL THEN
        INSERT INTO storage_delete_queue(storage_key, reason) VALUES (skey, 'chat_retention') ON CONFLICT DO NOTHING;
        queued := queued + 1;
      END IF;
    EXCEPTION WHEN foreign_key_violation THEN
      NULL;  -- the file is still used elsewhere (a deliverable, a dispute): keep it
    END;
  END LOOP;
  RETURN jsonb_build_object('messages', n, 'files_queued', queued);
END $$;
