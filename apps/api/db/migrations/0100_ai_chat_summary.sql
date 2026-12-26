-- AI chat summary: tunable settings, what each summary records, and the company on/off switch.
-- The provider itself (base URL, key, model) comes from environment variables, never from the database.

CREATE TABLE ai_settings (
  key         text PRIMARY KEY CHECK (key ~ '^[a-z][a-z0-9_]*$'),
  label       text NOT NULL,
  int_value   integer CHECK (int_value IS NULL OR int_value >= 0),
  text_value  text,
  updated_at  timestamptz NOT NULL DEFAULT now(),
  CHECK ((int_value IS NULL) <> (text_value IS NULL))
);
INSERT INTO ai_settings(key, label, int_value, text_value) VALUES
  ('summary_system_prompt', 'Instruction sent to the model before the conversation', NULL,
   'You summarize a business chat between a brand and a creator. Write a short plain-language summary: what was agreed, what is still open, and who must act next. Use only what the messages say. Do not invent facts, amounts or dates. Attachments appear only as file names.'),
  ('summary_max_input_chars',    'Most characters of conversation sent to the model', 24000, NULL),
  ('summary_max_message_chars',  'Most characters kept from one message',            2000, NULL),
  ('summary_max_output_tokens',  'Most tokens the model may write',                  400, NULL),
  ('summary_timeout_seconds',    'Seconds to wait for the model',                    30, NULL),
  ('summary_daily_limit',        'Summaries one company may request per day (0 = none)', 50, NULL);

-- Each summary records the model, the token counts, the company and who asked (requested_by_user_id).
ALTER TABLE chat_ai_summaries
  ADD COLUMN org_id            uuid REFERENCES organizations(id),
  ADD COLUMN message_count     integer,
  ADD COLUMN prompt_tokens     integer,
  ADD COLUMN completion_tokens integer;
UPDATE chat_ai_summaries s SET org_id = t.org_id FROM chat_threads t WHERE t.id = s.thread_id;
CREATE INDEX idx_ai_summaries_org_day ON chat_ai_summaries(org_id, created_at);

-- Company switch (settings page, general group). On by default.
INSERT INTO company_setting_definitions(key, group_key, label, description, kind, options, min_value, max_value,
                                        default_value, edit_permission, requires_step_up, sort_order) VALUES
  ('ai_enabled', 'general', 'AI chat summaries', 'When off, no conversation text is ever sent to an AI service.',
   'bool', NULL, NULL, NULL, 'true', 'org.settings.general.edit', false, 5);
