-- External auth identity is provisioned by a trusted administrator, never by an email claim.
ALTER TABLE users ADD COLUMN neon_auth_subject text UNIQUE;
ALTER TABLE chat_messages ADD COLUMN client_id uuid;
ALTER TABLE chat_messages ADD COLUMN pinned_at timestamptz;
CREATE UNIQUE INDEX uq_chat_message_retry ON chat_messages(thread_id,sender_user_id,client_id)
 WHERE client_id IS NOT NULL;
CREATE INDEX idx_chat_message_cursor ON chat_messages(thread_id,created_at DESC,id DESC);
CREATE INDEX idx_chat_message_search ON chat_messages USING gin(body gin_trgm_ops) WHERE deleted_at IS NULL;
ALTER TABLE chat_read_state ADD COLUMN delivered_message_id uuid REFERENCES chat_messages(id);
ALTER TABLE chat_read_state ADD COLUMN pinned boolean NOT NULL DEFAULT false;
ALTER TABLE chat_read_state ADD COLUMN archived boolean NOT NULL DEFAULT false;
CREATE TABLE chat_reactions (
 message_id uuid NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
 user_id uuid NOT NULL REFERENCES users(id),
 emoji text NOT NULL CHECK (length(emoji) BETWEEN 1 AND 16),
 PRIMARY KEY(message_id,user_id,emoji)
);
CREATE TABLE chat_message_revisions (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 message_id uuid NOT NULL REFERENCES chat_messages(id),
 previous_body text,
 changed_by uuid NOT NULL REFERENCES users(id),
 changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE chat_outbox (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 thread_id uuid NOT NULL REFERENCES chat_threads(id),
 created_at timestamptz NOT NULL DEFAULT now(),
 event_type text NOT NULL
);
CREATE INDEX idx_chat_outbox_thread ON chat_outbox(thread_id,id);
CREATE TABLE chat_uploads (
 file_id uuid PRIMARY KEY REFERENCES files(id),
 thread_id uuid NOT NULL REFERENCES chat_threads(id),
 expires_at timestamptz NOT NULL,
 completed_at timestamptz,
 consumed_at timestamptz
);
CREATE TABLE chat_rate_limits (
 user_id uuid NOT NULL REFERENCES users(id),
 bucket timestamptz NOT NULL,
 count integer NOT NULL DEFAULT 1,
 PRIMARY KEY(user_id,bucket)
);
CREATE TABLE chat_typing (
 thread_id uuid NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
 user_id uuid NOT NULL REFERENCES users(id),
 expires_at timestamptz NOT NULL,
 PRIMARY KEY(thread_id,user_id)
);
