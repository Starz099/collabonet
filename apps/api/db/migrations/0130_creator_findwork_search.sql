-- Find Work, creator side: search and filters over open briefs and walk-in events, saved searches and alerts,
-- recent searches, hidden brands, dismissed briefs, saved events, an event waitlist, and the brief and event
-- fields the search filters on (deliverable format, paid or barter, location, language).
-- Option lists, sorts and limits are rows, like the company Discover search (0090).

-- ---------- indexes the search uses ----------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_brief_genres_genre ON brief_genres(genre_id, brief_id);
CREATE INDEX IF NOT EXISTS idx_event_genres_genre ON event_genres(genre_id, event_id);
CREATE INDEX IF NOT EXISTS idx_briefs_description_trgm ON briefs USING gin (description gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_briefs_open_deadline ON briefs(deadline) WHERE status = 'open';
CREATE INDEX IF NOT EXISTS idx_applications_creator_brief ON applications(creator_id, brief_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_registrations_creator_event ON event_registrations(creator_id, event_id, requested_at DESC);
CREATE INDEX IF NOT EXISTS idx_calendar_creator_start ON calendar_entries(creator_id, starts_at) WHERE party = 'creator';

-- ---------- limits ---------------------------------------------------------------------------------
INSERT INTO module_limits(key, module, label, int_value) VALUES
  ('findwork_max_advanced',        'findwork', 'Conditions in one advanced rule', 25),
  ('findwork_max_tokens',          'findwork', 'Words in the search text', 8),
  ('findwork_saved_searches',      'findwork', 'Saved searches one creator can keep', 30),
  ('findwork_recent_searches',     'findwork', 'Recent searches kept per creator', 20),
  ('findwork_hidden_brands',       'findwork', 'Brands one creator can hide', 200),
  ('findwork_saved_events',        'findwork', 'Events one creator can save', 100),
  ('findwork_on_time_share',       'findwork', 'Share of milestones paid on time to count as "pays on time" (%)', 80),
  ('findwork_closing_soon_hours',  'findwork', 'Hours before a deadline that show in red', 72),
  ('findwork_alert_push',          'findwork', 'Send saved-search alerts as notifications (1 on, 0 off)', 0);

-- ---------- deliverable formats: the creator_rates.deliverable_type vocabulary -------------------------
CREATE TABLE deliverable_formats (
  code        text PRIMARY KEY CHECK (code ~ '^[a-z][a-z0-9_]*$'),
  label       text NOT NULL,
  plural      text NOT NULL,
  sort_order  integer NOT NULL DEFAULT 0
);
INSERT INTO deliverable_formats(code, label, plural, sort_order) VALUES
  ('reel', 'Reel', 'Reels', 1), ('story', 'Story', 'Stories', 2), ('post', 'Post', 'Posts', 3),
  ('video', 'Video', 'Videos', 4), ('short', 'Short', 'Shorts', 5), ('live', 'Live stream', 'Live streams', 6),
  ('blog_post', 'Blog post', 'Blog posts', 7), ('podcast_episode', 'Podcast episode', 'Podcast episodes', 8),
  ('event_appearance', 'Event appearance', 'Event appearances', 9), ('other', 'Other', 'Other', 10);

ALTER TABLE brief_deliverables ADD COLUMN format text REFERENCES deliverable_formats(code);
ALTER TABLE event_deliverables ADD COLUMN format text REFERENCES deliverable_formats(code);

-- ---------- brief: paid or barter, location, language ------------------------------------------------
ALTER TABLE briefs
  ADD COLUMN compensation text NOT NULL DEFAULT 'paid' CHECK (compensation IN ('paid', 'barter', 'paid_and_barter')),
  ADD COLUMN location_mode text CHECK (location_mode IN ('remote', 'onsite', 'hybrid')),
  ADD COLUMN location_city text CHECK (location_city IS NULL OR length(btrim(location_city)) BETWEEN 1 AND 120),
  ADD COLUMN language text REFERENCES creator_language_options(code),
  ADD CONSTRAINT briefs_city_needs_place CHECK (location_city IS NULL OR location_mode IN ('onsite', 'hybrid'));

-- ---------- option lists ---------------------------------------------------------------------------
CREATE TABLE findwork_filter_options (
  kind        text NOT NULL CHECK (kind IN ('briefs', 'events')),
  filter_id   text NOT NULL,
  value       text NOT NULL,
  label       text NOT NULL,
  min_value   numeric,
  max_value   numeric,
  position    integer NOT NULL DEFAULT 0,
  PRIMARY KEY (kind, filter_id, value)
);
INSERT INTO findwork_filter_options(kind, filter_id, value, label, min_value, max_value, position) VALUES
  -- total deliverable quantity on the brief
  ('briefs', 'workload', 'light',  'Light (1 to 2 pieces)', 1, 2, 1),
  ('briefs', 'workload', 'medium', 'Medium (3 to 5 pieces)', 3, 5, 2),
  ('briefs', 'workload', 'heavy',  'Heavy (6 or more)', 6, NULL, 3),
  -- days from now
  ('briefs', 'deadline', '3',  'Next 3 days', 0, 3, 1),
  ('briefs', 'deadline', '7',  'This week', 0, 7, 2),
  ('briefs', 'deadline', '14', 'Next 2 weeks', 0, 14, 3),
  ('briefs', 'deadline', '30', 'This month', 0, 30, 4),
  ('briefs', 'posted', '1',  'Last 24 hours', 0, 1, 1),
  ('briefs', 'posted', '7',  'Last 7 days', 0, 7, 2),
  ('briefs', 'posted', '30', 'Last 30 days', 0, 30, 3),
  ('briefs', 'first_due', '7',  'Within a week', 0, 7, 1),
  ('briefs', 'first_due', '14', 'Within 2 weeks', 0, 14, 2),
  ('briefs', 'first_due', '30', 'Within a month', 0, 30, 3),
  ('briefs', 'status', 'saved', 'Saved', NULL, NULL, 1),
  ('briefs', 'status', 'applied', 'Applied', NULL, NULL, 2),
  ('briefs', 'status', 'shortlisted', 'Shortlisted', NULL, NULL, 3),
  ('briefs', 'status', 'accepted', 'Accepted', NULL, NULL, 4),
  ('briefs', 'status', 'not_selected', 'Not selected', NULL, NULL, 5),
  ('briefs', 'status', 'withdrawn', 'Withdrawn', NULL, NULL, 6),
  ('briefs', 'status', 'invited', 'Invited', NULL, NULL, 7),
  ('briefs', 'compensation', 'paid', 'Paid', NULL, NULL, 1),
  ('briefs', 'compensation', 'barter', 'Barter (product only)', NULL, NULL, 2),
  ('briefs', 'compensation', 'paid_and_barter', 'Paid plus product', NULL, NULL, 3),
  ('briefs', 'location', 'remote', 'Remote', NULL, NULL, 1),
  ('briefs', 'location', 'onsite', 'On site', NULL, NULL, 2),
  ('briefs', 'location', 'hybrid', 'Hybrid', NULL, NULL, 3),
  -- events: days from now, local hours of the host company, minutes
  ('events', 'date', '1',  'Today and tomorrow', 0, 1, 1),
  ('events', 'date', '7',  'This week', 0, 7, 2),
  ('events', 'date', '30', 'This month', 0, 30, 3),
  ('events', 'time_of_day', 'morning',   'Morning (before 12)', 0, 12, 1),
  ('events', 'time_of_day', 'afternoon', 'Afternoon (12 to 5)', 12, 17, 2),
  ('events', 'time_of_day', 'evening',   'Evening (after 5)', 17, 24, 3),
  ('events', 'duration', 'short', 'Up to 2 hours', 0, 120, 1),
  ('events', 'duration', 'half',  '2 to 5 hours', 121, 300, 2),
  ('events', 'duration', 'full',  'Over 5 hours', 301, NULL, 3),
  ('events', 'status', 'joined', 'Spot confirmed', NULL, NULL, 1),
  ('events', 'status', 'pending', 'Waiting for host', NULL, NULL, 2),
  ('events', 'status', 'waitlisted', 'On the waitlist', NULL, NULL, 3),
  ('events', 'status', 'saved', 'Saved', NULL, NULL, 4),
  ('events', 'status', 'not_joined', 'Not joined', NULL, NULL, 5);

CREATE TABLE findwork_sorts (
  kind        text NOT NULL CHECK (kind IN ('briefs', 'events')),
  key         text NOT NULL,
  label       text NOT NULL,
  position    integer NOT NULL,
  is_default  boolean NOT NULL DEFAULT false,
  PRIMARY KEY (kind, key)
);
CREATE UNIQUE INDEX uq_findwork_default_sort ON findwork_sorts(kind) WHERE is_default;
INSERT INTO findwork_sorts(kind, key, label, position, is_default) VALUES
  ('briefs', 'best_fit', 'Best fit', 1, true),
  ('briefs', 'newest', 'Newest', 2, false),
  ('briefs', 'deadline', 'Deadline soonest', 3, false),
  ('briefs', 'pay', 'Highest pay per creator', 4, false),
  ('briefs', 'spots', 'Most spots', 5, false),
  ('briefs', 'rating', 'Brand rating', 6, false),
  ('events', 'soonest', 'Soonest', 1, true),
  ('events', 'best_fit', 'Best fit', 2, false),
  ('events', 'spots', 'Most spots', 3, false);

-- ---------- saved searches and recent searches ---------------------------------------------------------
CREATE TABLE creator_saved_searches (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  creator_id            uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  name                  text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 80),
  kind                  text NOT NULL CHECK (kind IN ('briefs', 'events')),
  filters               jsonb NOT NULL,
  sort                  text,
  alerts_enabled        boolean NOT NULL DEFAULT false,
  alerts_seen_at        timestamptz NOT NULL DEFAULT now(),
  created_by_user_id    uuid NOT NULL REFERENCES users(id),
  created_via_manager_id uuid,
  created_at            timestamptz NOT NULL DEFAULT now(),
  updated_at            timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (creator_id, created_via_manager_id) REFERENCES creator_managers(creator_id, id)
);
CREATE UNIQUE INDEX uq_creator_saved_search_name ON creator_saved_searches(creator_id, lower(name));

CREATE TABLE creator_recent_searches (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  creator_id  uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  kind        text NOT NULL CHECK (kind IN ('briefs', 'events')),
  q           text NOT NULL CHECK (length(q) <= 120),
  filters     jsonb NOT NULL,
  searched_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_creator_recent_searches ON creator_recent_searches(creator_id, searched_at DESC);

-- ---------- hide a brand, "not interested" in a brief -------------------------------------------------
CREATE TABLE creator_hidden_brands (
  creator_id  uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  org_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  created_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (creator_id, org_id)
);
CREATE TABLE creator_dismissed_briefs (
  creator_id  uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  brief_id    uuid NOT NULL REFERENCES briefs(id) ON DELETE CASCADE,
  created_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (creator_id, brief_id)
);

-- ---------- pitch templates ------------------------------------------------------------------------
CREATE TABLE creator_pitch_templates (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  creator_id          uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  name                text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 80),
  body                text NOT NULL CHECK (length(btrim(body)) BETWEEN 1 AND 5000),
  created_by_user_id  uuid NOT NULL REFERENCES users(id),
  created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_creator_pitch_templates ON creator_pitch_templates(creator_id, created_at DESC);
INSERT INTO module_limits(key, module, label, int_value) VALUES
  ('findwork_pitch_templates', 'findwork', 'Pitch templates one creator can keep', 20);

-- ---------- work attached to an application (from the creator's portfolio) ------------------------------
CREATE TABLE application_work (
  application_id     uuid NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
  portfolio_item_id  uuid NOT NULL REFERENCES creator_portfolio_items(id) ON DELETE CASCADE,
  position           integer NOT NULL DEFAULT 0,
  PRIMARY KEY (application_id, portfolio_item_id)
);

-- ---------- saved events ---------------------------------------------------------------------------
CREATE TABLE creator_saved_events (
  creator_id             uuid NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  event_id               uuid NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  saved_by_user_id       uuid NOT NULL REFERENCES users(id),
  saved_via_manager_id   uuid,
  created_at             timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (creator_id, event_id),
  FOREIGN KEY (creator_id, saved_via_manager_id) REFERENCES creator_managers(creator_id, id)
);

-- ---------- event waitlist ---------------------------------------------------------------------------
-- A walk-in event that is full takes waitlist registrations. When a confirmed guest leaves, the earliest
-- waitlisted creator moves up (campaigns/creator_findwork promote it, so the chat and relationship open too).
ALTER TYPE registration_status ADD VALUE IF NOT EXISTS 'waitlisted';

CREATE OR REPLACE FUNCTION fn_registration_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE e events%ROWTYPE; cr creators%ROWTYPE; inv invitations%ROWTYPE; cnt integer; v_followers integer;
BEGIN
  SELECT * INTO e FROM events WHERE id = NEW.event_id FOR UPDATE;      -- serialises capacity decisions
  IF TG_OP = 'INSERT' THEN
    IF e.mode = 'invite_only' THEN
      IF NEW.invitation_id IS NULL THEN
        RAISE EXCEPTION 'Invite-only events require an accepted invitation' USING ERRCODE = 'check_violation';
      END IF;
      SELECT * INTO inv FROM invitations WHERE id = NEW.invitation_id;
      IF inv.status <> 'accepted' OR inv.event_id IS DISTINCT FROM NEW.event_id THEN
        RAISE EXCEPTION 'Invitation must be accepted and belong to this event' USING ERRCODE = 'check_violation';
      END IF;
    ELSE
      IF NEW.status::text = 'waitlisted' THEN
        IF e.status NOT IN ('published', 'full') THEN
          RAISE EXCEPTION 'Event is not taking a waitlist (status %)', e.status USING ERRCODE = 'check_violation';
        END IF;
      ELSIF e.status <> 'published' THEN
        RAISE EXCEPTION 'Event is not open to walk-ins (status %)', e.status USING ERRCODE = 'check_violation';
      END IF;
      SELECT * INTO cr FROM creators WHERE id = NEW.creator_id;
      IF e.verified_creators_only AND cr.verification_status <> 'verified' THEN
        RAISE EXCEPTION 'Only verified creators can join this event' USING ERRCODE = 'check_violation';
      END IF;
      IF e.min_followers IS NOT NULL THEN
        SELECT COALESCE(MAX(follower_count), 0) INTO v_followers FROM creator_platforms WHERE creator_id = NEW.creator_id;
        IF v_followers < e.min_followers THEN
          RAISE EXCEPTION 'Creator does not meet the event follower criteria' USING ERRCODE = 'check_violation';
        END IF;
      END IF;
      IF e.requires_approval AND NEW.status = 'confirmed' THEN
        RAISE EXCEPTION 'This event needs host approval; register as pending_approval' USING ERRCODE = 'check_violation';
      END IF;
    END IF;
  END IF;
  IF NEW.status IN ('confirmed','attended') AND (TG_OP = 'INSERT' OR OLD.status NOT IN ('confirmed','attended')) THEN
    SELECT count(*) INTO cnt FROM event_registrations
     WHERE event_id = NEW.event_id AND status IN ('confirmed','attended') AND id <> NEW.id;
    IF cnt >= e.capacity THEN
      RAISE EXCEPTION 'Event is full (capacity %)', e.capacity USING ERRCODE = 'check_violation';
    END IF;
    NEW.confirmed_at := COALESCE(NEW.confirmed_at, now());
  END IF;
  IF NEW.status = 'cancelled' AND (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM 'cancelled') THEN
    NEW.cancelled_at := COALESCE(NEW.cancelled_at, now());
  END IF;
  RETURN NEW;
END $$;
