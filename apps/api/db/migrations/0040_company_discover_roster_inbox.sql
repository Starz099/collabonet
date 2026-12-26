-- Company side: shortlists, saved searches, media kit opens, export limits, roster notes and tags, brief
-- attachments, applicant shortlist, event attendance and paid deals, privileged thread opens.
-- Every limit and option list below is data. The API reads them and sends them to the UI.

-- ---------- limits and option lists --------------------------------------------------------------
CREATE TABLE module_limits (
  key          text PRIMARY KEY CHECK (key ~ '^[a-z][a-z0-9_]*$'),
  module       text NOT NULL,
  label        text NOT NULL,
  int_value    integer NOT NULL CHECK (int_value >= 0),
  updated_at   timestamptz NOT NULL DEFAULT now()
);
INSERT INTO module_limits(key, module, label, int_value) VALUES
  ('compare_min_creators',       'discover', 'Fewest creators to compare', 2),
  ('compare_max_creators',       'discover', 'Most creators to compare', 4),
  ('list_max_creators',          'discover', 'Creators in one shortlist', 500),
  ('lists_per_member',           'discover', 'Shortlists one member can own', 50),
  ('saved_searches_per_member',  'discover', 'Saved searches one member can own', 50),
  ('alert_preview_limit',        'discover', 'New matches shown for one saved search', 20),
  ('brief_attachments_per_brief','briefs',   'Files on one brief', 10),
  ('roster_note_max_chars',      'roster',   'Longest roster note', 2000),
  ('privileged_open_minutes',    'inbox',    'Minutes a privileged thread opening stays valid', 30),
  ('privileged_reason_min_chars','inbox',    'Shortest reason to open a thread you are not in', 10),
  ('chat_export_max_messages',   'inbox',    'Most messages in one chat PDF', 5000),
  ('summary_max_messages',       'inbox',    'Most recent messages an AI summary reads', 200);

ALTER TABLE org_settings
  ADD COLUMN discover_export_daily_limit integer NOT NULL DEFAULT 3 CHECK (discover_export_daily_limit >= 0);

CREATE TABLE list_visibilities (
  code      text PRIMARY KEY CHECK (code ~ '^[a-z][a-z0-9_]*$'),
  label     text NOT NULL,
  position  integer NOT NULL,
  requires_permission text            -- sharing beyond "private" needs this key (permissions.key)
);
INSERT INTO list_visibilities(code, label, position, requires_permission) VALUES
  ('private',      'Only me', 1, NULL),
  ('branch',       'My branch', 2, 'org.discover.shortlists.share'),
  ('organization', 'Whole company', 3, 'org.discover.shortlists.share');

CREATE TABLE roster_tag_options (
  code      text PRIMARY KEY CHECK (code ~ '^[a-z][a-z0-9_]*$'),
  label     text NOT NULL,
  position  integer NOT NULL
);
INSERT INTO roster_tag_options(code, label, position) VALUES
  ('favourite', 'Favourite', 1), ('reliable', 'Reliable', 2), ('fast_turnaround', 'Fast turnaround', 3),
  ('premium', 'Premium', 4), ('rising', 'Rising', 5), ('needs_follow_up', 'Needs follow-up', 6);

CREATE TABLE relationship_end_reasons (
  code      text PRIMARY KEY CHECK (code ~ '^[a-z][a-z0-9_]*$'),
  label     text NOT NULL,
  position  integer NOT NULL
);
INSERT INTO relationship_end_reasons(code, label, position) VALUES
  ('project_finished', 'The project is finished', 1), ('not_a_fit', 'Not a fit', 2),
  ('creator_request', 'The creator asked', 3), ('conduct', 'Conduct concern', 4), ('other', 'Other', 5);

-- ---------- shortlists ------------------------------------------------------------------------------
CREATE TABLE creator_lists (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id            uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  branch_id         uuid REFERENCES org_branches(id),
  owner_member_id   uuid NOT NULL,
  name              text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
  visibility        text NOT NULL DEFAULT 'private' REFERENCES list_visibilities(code),
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, owner_member_id) REFERENCES org_members(org_id, id)
);
CREATE UNIQUE INDEX uq_creator_list_name ON creator_lists(org_id, owner_member_id, lower(name));
CREATE INDEX idx_creator_lists_org ON creator_lists(org_id, visibility);
CREATE TABLE creator_list_items (
  list_id            uuid NOT NULL REFERENCES creator_lists(id) ON DELETE CASCADE,
  creator_id         uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  added_by_member_id uuid NOT NULL REFERENCES org_members(id),
  added_at           timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (list_id, creator_id)
);

-- ---------- saved searches and match alerts ----------------------------------------------------------
CREATE TABLE saved_searches (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id            uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  branch_id         uuid REFERENCES org_branches(id),
  owner_member_id   uuid NOT NULL,
  name              text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
  visibility        text NOT NULL DEFAULT 'private' REFERENCES list_visibilities(code),
  filters           jsonb NOT NULL DEFAULT '{}',      -- what the server can match (alerts)
  ui_state          jsonb NOT NULL DEFAULT '{}',      -- the page's own filter state, restored when the search is opened
  alerts_enabled    boolean NOT NULL DEFAULT false,
  alerts_checked_at timestamptz NOT NULL DEFAULT now(),
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, owner_member_id) REFERENCES org_members(org_id, id)
);
CREATE UNIQUE INDEX uq_saved_search_name ON saved_searches(org_id, owner_member_id, lower(name));

-- ---------- media kit opens and exports ---------------------------------------------------------------
CREATE TABLE creator_kit_views (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  creator_id  uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  member_id   uuid NOT NULL REFERENCES org_members(id),
  opened_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_kit_views_creator ON creator_kit_views(org_id, creator_id, opened_at DESC);

CREATE TABLE creator_exports (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  member_id   uuid NOT NULL REFERENCES org_members(id),
  kind        text NOT NULL CHECK (kind IN ('discover_list', 'roster')),
  list_id     uuid REFERENCES creator_lists(id) ON DELETE SET NULL,
  item_count  integer NOT NULL CHECK (item_count >= 0),
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_creator_exports_day ON creator_exports(org_id, member_id, kind, created_at);

-- ---------- roster ----------------------------------------------------------------------------------------
CREATE TABLE roster_notes (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id            uuid NOT NULL,
  creator_id        uuid NOT NULL,
  author_member_id  uuid NOT NULL REFERENCES org_members(id),
  body              text NOT NULL CHECK (length(btrim(body)) > 0),
  created_at        timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, creator_id) REFERENCES brand_creator_relationships(org_id, creator_id) ON DELETE CASCADE
);
CREATE INDEX idx_roster_notes ON roster_notes(org_id, creator_id, created_at DESC);
CREATE TABLE roster_tags (
  org_id             uuid NOT NULL,
  creator_id         uuid NOT NULL,
  tag                text NOT NULL REFERENCES roster_tag_options(code),
  added_by_member_id uuid NOT NULL REFERENCES org_members(id),
  created_at         timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (org_id, creator_id, tag),
  FOREIGN KEY (org_id, creator_id) REFERENCES brand_creator_relationships(org_id, creator_id) ON DELETE CASCADE
);
ALTER TABLE brand_creator_relationships
  ADD COLUMN ended_at timestamptz,
  ADD COLUMN end_reason text REFERENCES relationship_end_reasons(code),
  ADD COLUMN ended_by_member_id uuid REFERENCES org_members(id);

-- ---------- briefs and events ----------------------------------------------------------------------------
CREATE TABLE brief_attachments (
  brief_id            uuid NOT NULL REFERENCES briefs(id) ON DELETE CASCADE,
  file_id             uuid NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  attached_by_member_id uuid NOT NULL REFERENCES org_members(id),
  created_at          timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (brief_id, file_id)
);
INSERT INTO upload_purposes(purpose, label, max_files) VALUES ('brief_attachment', 'Brief attachments', 500);
INSERT INTO upload_rules(purpose, mime_type, max_mb) VALUES
  ('brief_attachment', 'application/pdf', 25), ('brief_attachment', 'image/jpeg', 10),
  ('brief_attachment', 'image/png', 10), ('brief_attachment', 'image/webp', 10);

ALTER TABLE applications
  ADD COLUMN shortlisted_at timestamptz,
  ADD COLUMN shortlisted_by_member_id uuid REFERENCES org_members(id);

CREATE TABLE event_deals (
  deal_id               uuid PRIMARY KEY REFERENCES deals(id) ON DELETE CASCADE,
  event_id              uuid NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  attached_by_member_id uuid NOT NULL REFERENCES org_members(id),
  attached_at           timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_event_deals_event ON event_deals(event_id);
