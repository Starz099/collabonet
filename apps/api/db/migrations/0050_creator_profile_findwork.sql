-- Creator side: profile editing, rate suggestions, saved briefs and connection drafts.
-- Every option list and limit below is data. The API reads them and sends them to the UI.

-- ---------- option lists -------------------------------------------------------------------------
-- Platforms a creator can list. `code` is a value of the social_platform enum.
CREATE TABLE creator_platform_options (
  code        text PRIMARY KEY CHECK (code ~ '^[a-z][a-z0-9_]*$'),
  label       text NOT NULL,
  sort_order  integer NOT NULL DEFAULT 0,
  is_active   boolean NOT NULL DEFAULT true
);
INSERT INTO creator_platform_options(code, label, sort_order) VALUES
  ('instagram', 'Instagram', 1), ('youtube', 'YouTube', 2), ('tiktok', 'TikTok', 3), ('x', 'X', 4),
  ('linkedin', 'LinkedIn', 5), ('facebook', 'Facebook', 6), ('twitch', 'Twitch', 7), ('snapchat', 'Snapchat', 8),
  ('pinterest', 'Pinterest', 9), ('podcast', 'Podcast', 10), ('blog', 'Blog', 11), ('other', 'Other', 99);

-- Languages a creator can list. creators.languages keeps these codes.
CREATE TABLE creator_language_options (
  code        text PRIMARY KEY CHECK (code ~ '^[a-z]{2,3}$'),
  label       text NOT NULL,
  sort_order  integer NOT NULL DEFAULT 0,
  is_active   boolean NOT NULL DEFAULT true
);
INSERT INTO creator_language_options(code, label, sort_order) VALUES
  ('en', 'English', 1), ('hi', 'Hindi', 2), ('bn', 'Bengali', 3), ('mr', 'Marathi', 4), ('te', 'Telugu', 5),
  ('ta', 'Tamil', 6), ('gu', 'Gujarati', 7), ('kn', 'Kannada', 8), ('ml', 'Malayalam', 9), ('pa', 'Punjabi', 10),
  ('ur', 'Urdu', 11), ('or', 'Odia', 12), ('as', 'Assamese', 13), ('es', 'Spanish', 20), ('fr', 'French', 21),
  ('de', 'German', 22), ('pt', 'Portuguese', 23), ('it', 'Italian', 24), ('ru', 'Russian', 25), ('ar', 'Arabic', 26),
  ('tr', 'Turkish', 27), ('id', 'Indonesian', 28), ('ja', 'Japanese', 29), ('ko', 'Korean', 30), ('zh', 'Chinese', 31);

-- ---------- limits ---------------------------------------------------------------------------------
CREATE TABLE creator_profile_limits (
  key    text PRIMARY KEY CHECK (key ~ '^[a-z][a-z0-9_]*$'),
  label  text NOT NULL,
  value  integer NOT NULL CHECK (value > 0)
);
INSERT INTO creator_profile_limits(key, label, value) VALUES
  ('max_platforms', 'Platforms on the Media Kit', 12),
  ('max_languages', 'Languages on the Media Kit', 10),
  ('max_saved_briefs', 'Saved briefs', 200),
  ('max_pending_rate_suggestions', 'Open rate suggestions per manager', 20),
  ('max_open_connection_drafts', 'Connection drafts waiting to be sent', 25);

-- ---------- avatar and cover uploads ---------------------------------------------------------------
-- Same quarantine flow as portfolio media. max_files caps unfinished uploads per creator and purpose.
ALTER TABLE file_uploads ADD COLUMN creator_id uuid REFERENCES creators(id) ON DELETE CASCADE;
CREATE INDEX idx_file_uploads_creator ON file_uploads(creator_id, purpose) WHERE creator_id IS NOT NULL;
INSERT INTO upload_purposes(purpose, label, max_files) VALUES
  ('creator_avatar', 'Profile photo', 5), ('creator_cover', 'Cover image', 5);
INSERT INTO upload_rules(purpose, mime_type, max_mb) VALUES
  ('creator_avatar', 'image/jpeg', 5), ('creator_avatar', 'image/png', 5), ('creator_avatar', 'image/webp', 5),
  ('creator_cover', 'image/jpeg', 10), ('creator_cover', 'image/png', 10), ('creator_cover', 'image/webp', 10);

-- ---------- rate suggestions: a manager suggests, the creator accepts or rejects --------------------
CREATE TABLE creator_rate_suggestions (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  creator_id            uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  manager_id            uuid NOT NULL,
  platform              social_platform,
  deliverable_type      text NOT NULL CHECK (length(btrim(deliverable_type)) > 0),
  currency              currency_code NOT NULL,
  amount                money_amount NOT NULL,
  note                  text,
  status                text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','accepted','rejected','withdrawn')),
  suggested_by_user_id  uuid NOT NULL REFERENCES users(id),
  decided_by_user_id    uuid REFERENCES users(id),
  decided_at            timestamptz,
  decision_note         text,
  created_at            timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (creator_id, manager_id) REFERENCES creator_managers(creator_id, id),
  CHECK ((status IN ('accepted','rejected')) = (decided_at IS NOT NULL))
);
CREATE INDEX idx_rate_suggestions_creator ON creator_rate_suggestions(creator_id, status, created_at DESC);
-- One open suggestion per manager and rate line: a newer one replaces it.
CREATE UNIQUE INDEX uq_rate_suggestion_open ON creator_rate_suggestions
  (manager_id, platform, lower(deliverable_type), currency) WHERE status = 'pending' AND platform IS NOT NULL;
CREATE UNIQUE INDEX uq_rate_suggestion_open_any ON creator_rate_suggestions
  (manager_id, lower(deliverable_type), currency) WHERE status = 'pending' AND platform IS NULL;

-- ---------- saved briefs ---------------------------------------------------------------------------
CREATE TABLE creator_saved_briefs (
  creator_id             uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  brief_id               uuid NOT NULL REFERENCES briefs(id) ON DELETE CASCADE,
  saved_by_user_id       uuid NOT NULL REFERENCES users(id),
  saved_via_manager_id   uuid,
  created_at             timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (creator_id, brief_id),
  FOREIGN KEY (creator_id, saved_via_manager_id) REFERENCES creator_managers(creator_id, id)
);

-- ---------- connection drafts: a manager drafts, only the creator sends -----------------------------
CREATE TABLE creator_collab_drafts (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  creator_id            uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  to_creator_id         uuid NOT NULL REFERENCES creators(id),
  title                 text NOT NULL CHECK (length(btrim(title)) > 0),
  message               text,
  drafted_by_user_id    uuid NOT NULL REFERENCES users(id),
  drafted_by_manager_id uuid,
  status                text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','sent','discarded')),
  collab_request_id     uuid REFERENCES collab_requests(id),
  created_at            timestamptz NOT NULL DEFAULT now(),
  updated_at            timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (creator_id, drafted_by_manager_id) REFERENCES creator_managers(creator_id, id),
  CHECK (creator_id <> to_creator_id),
  CHECK ((status = 'sent') = (collab_request_id IS NOT NULL))
);
CREATE INDEX idx_collab_drafts_creator ON creator_collab_drafts(creator_id, status, created_at DESC);
