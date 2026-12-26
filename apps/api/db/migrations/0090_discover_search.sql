-- Discover search on the server: option lists, sort options, presets, limits and the indexes the filters use.
-- Genres, platforms and languages already live in genres, creator_platform_options and creator_language_options.
-- Everything below is data: the API sends it to the UI (GET /organizations/{org}/discover/filters) and validates
-- filter values against it, so the UI and the API cannot drift apart.

-- ---------- option lists ---------------------------------------------------------------------------
-- One row per choice of a filter. min_value and max_value hold the bounds of a follower band (max NULL = no upper bound).
CREATE TABLE discover_filter_options (
  filter_id  text NOT NULL CHECK (filter_id ~ '^[a-z][a-z_]*$'),
  value      text NOT NULL CHECK (value <> ''),
  label      text NOT NULL,
  position   integer NOT NULL,
  min_value  bigint CHECK (min_value IS NULL OR min_value >= 0),
  max_value  bigint CHECK (max_value IS NULL OR max_value >= COALESCE(min_value, 0)),
  PRIMARY KEY (filter_id, value)
);
INSERT INTO discover_filter_options(filter_id, value, label, position, min_value, max_value) VALUES
  ('segment', 'nano',   'Nano, under 10k followers',        1, 0,       9999),
  ('segment', 'micro',  'Micro, 10k to 100k followers',     2, 10000,   99999),
  ('segment', 'mid',    'Mid-tier, 100k to 500k followers', 3, 100000,  499999),
  ('segment', 'macro',  'Macro, 500k to 1M followers',      4, 500000,  999999),
  ('segment', 'mega',   'Mega, 1M followers or more',       5, 1000000, NULL);
INSERT INTO discover_filter_options(filter_id, value, label, position) VALUES
  ('joined', '30',  'Last 30 days', 1), ('joined', '90',  'Last 90 days', 2),
  ('joined', '180', 'Last 180 days', 3), ('joined', '365', 'Last year', 4),
  ('verification', 'verified',     'Verified identity', 1), ('verification', 'not_verified', 'Not verified', 2),
  ('representation', 'independent', 'Independent', 1), ('representation', 'managed', 'Has manager (authorized by creator)', 2),
  ('account', 'verified',  'Verified', 1), ('account', 'connected', 'Connected', 2), ('account', 'manual', 'Manually listed', 3),
  ('relationship', 'available',          'Available', 1),
  ('relationship', 'being_contacted',    'Being contacted', 2),
  ('relationship', 'engaged',            'Engaged', 3),
  ('relationship', 'worked_with_before', 'Worked with before', 4),
  ('relationship', 'cooling_down',       'Cooling down', 5),
  ('relationship', 'manager_in_contact', 'Manager in contact', 6),
  ('relationship', 'saved',              'Saved', 7),
  ('ownership', 'mine',   'Owned by me', 1), ('ownership', 'branch', 'My branch', 2), ('ownership', 'other', 'Another branch', 3),
  ('listed', 'any', 'In any list', 1), ('listed', 'mine', 'In a list I made', 2),
  ('deals', 'in_progress', 'Deal in progress', 1), ('deals', 'previous_campaign', 'Previous campaign', 2),
  ('deals', 'event_participant', 'Previous event participant', 3),
  ('handoff', 'awaiting', 'Awaiting handoff', 1), ('handoff', 'delegated', 'Delegation available to me', 2),
  ('tab', 'recommended', 'Recommended', 1), ('tab', 'available', 'Available', 2), ('tab', 'new', 'New', 3),
  ('tab', 'saved', 'Saved', 4), ('tab', 'worked', 'Worked with', 5),
  ('exclude', 'in_list',  'Already in a list', 1), ('exclude', 'invited', 'Already invited', 2),
  ('exclude', 'busy',     'Active engagement or unresolved conflict', 3), ('exclude', 'cooling', 'In cooling-down', 4);

-- ---------- sort options -----------------------------------------------------------------------------
CREATE TABLE discover_sorts (
  key          text PRIMARY KEY CHECK (key ~ '^[a-z][a-z_]*$'),
  label        text NOT NULL,
  position     integer NOT NULL,
  needs_rates  boolean NOT NULL DEFAULT false,   -- ordering by rates would leak them: needs org.discover.mediakit.view_rates
  is_default   boolean NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX uq_discover_sort_default ON discover_sorts(is_default) WHERE is_default;
INSERT INTO discover_sorts(key, label, position, needs_rates, is_default) VALUES
  ('relevant',   'Most relevant', 1, false, true),
  ('name',       'Name', 2, false, false),
  ('er',         'Engagement rate', 3, false, false),
  ('views',      'Average views', 4, false, false),
  ('size',       'Audience size', 5, false, false),
  ('experience', 'Most reviewed collaborations', 6, false, false),
  ('rate',       'Lowest shared rate', 7, true, false),
  ('active',     'Recently active', 8, false, false),
  ('joined',     'Recently joined', 9, false, false);

-- ---------- presets ----------------------------------------------------------------------------------
-- A preset is a set of Preferred filters (the same filter object a saved search stores).
CREATE TABLE discover_presets (
  key       text PRIMARY KEY CHECK (key ~ '^[a-z][a-z_]*$'),
  label     text NOT NULL,
  position  integer NOT NULL,
  filters   jsonb NOT NULL CHECK (jsonb_typeof(filters) = 'object')
);
INSERT INTO discover_presets(key, label, position, filters) VALUES
  ('food',    'Food and beverage',         1, '{"genre": ["food"], "platform": ["instagram", "youtube"]}'),
  ('auto',    'Automotive',                2, '{"genre": ["automotive"], "platform": ["youtube"]}'),
  ('gaming',  'Gaming',                    3, '{"genre": ["gaming"], "platform": ["youtube", "twitch"]}'),
  ('fashion', 'Fashion',                   4, '{"genre": ["fashion", "lifestyle"], "platform": ["instagram"]}'),
  ('tech',    'Technology and SaaS',       5, '{"genre": ["tech"], "platform": ["youtube", "linkedin"]}'),
  ('beauty',  'Beauty and personal care',  6, '{"genre": ["beauty"], "platform": ["instagram", "youtube"]}'),
  ('travel',  'Travel and hospitality',    7, '{"genre": ["travel"]}'),
  ('edu',     'Education',                 8, '{"genre": ["education"], "language": ["en", "hi"]}');

-- ---------- limits -----------------------------------------------------------------------------------
INSERT INTO module_limits(key, module, label, int_value) VALUES
  ('search_max_results',      'discover', 'Most results one search can page through', 120),
  ('search_max_tokens',       'discover', 'Most words in one search text', 8),
  ('search_max_advanced',     'discover', 'Most conditions in one advanced rule', 25),
  ('search_new_days',         'discover', 'Days a creator counts as new', 120),
  ('audience_geo_min_share',  'discover', 'Smallest audience share (percent) for an audience location filter', 20),
  ('audience_age_min_share',  'discover', 'Smallest audience share (percent) for an audience age filter', 40);

-- ---------- indexes for the filters ------------------------------------------------------------------
CREATE INDEX idx_creators_discover_city     ON creators (lower(city)) WHERE is_discoverable AND status = 'active';
CREATE INDEX idx_creators_discover_joined   ON creators (created_at DESC, id) WHERE is_discoverable AND status = 'active';
CREATE INDEX idx_creators_discover_verified ON creators (verification_status) WHERE is_discoverable AND status = 'active';
CREATE INDEX idx_creators_languages         ON creators USING gin (languages);
CREATE INDEX idx_creator_genres_genre       ON creator_genres (genre_id, creator_id);
CREATE INDEX idx_creator_platforms_er       ON creator_platforms (platform, engagement_rate) WHERE engagement_rate IS NOT NULL;
CREATE INDEX idx_creator_platforms_views    ON creator_platforms (platform, avg_views) WHERE avg_views IS NOT NULL;
CREATE INDEX idx_audience_breakdown_lookup  ON creator_audience_breakdown (dimension, lower(bucket), share, platform_id);
CREATE INDEX idx_creator_rates_public       ON creator_rates (currency, lower(deliverable_type), amount, creator_id) WHERE is_public;
CREATE INDEX idx_creator_managers_live      ON creator_managers (creator_id) WHERE status = 'active' AND revoked_at IS NULL;
CREATE INDEX idx_deals_org_creator          ON deals (org_id, creator_id, status);
CREATE INDEX idx_invites_org_creator        ON invitations (org_id, creator_id, status);
CREATE INDEX idx_list_items_creator         ON creator_list_items (creator_id, list_id);
CREATE INDEX idx_handoff_creator_open       ON outreach_handoff_requests (org_id, creator_id) WHERE status IN ('pending','escalated');
CREATE INDEX idx_delegations_delegate       ON outreach_delegations (org_id, delegate_member_id, claim_id) WHERE status = 'active';
