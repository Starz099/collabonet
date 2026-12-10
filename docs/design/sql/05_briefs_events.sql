-- =====================================================================
-- 05  Briefs (campaigns) and Events (walk-in / invite-only)
-- Covers: sections 10 and 11
-- Every brief/event has an owner, a branch (or org-wide) and goes through approval
-- when it exceeds the budget cap.
-- =====================================================================

CREATE TABLE briefs (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id                uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  branch_id             uuid,                              -- NULL = org-wide
  owner_member_id       uuid NOT NULL,
  title                 text NOT NULL,
  description           text NOT NULL,
  budget_amount         money_amount NOT NULL,             -- what the brief asks to spend
  budget_cap            money_amount NOT NULL,             -- cap assigned to the drafter/branch; above it publishing needs approval
  currency              currency_code NOT NULL,
  deadline              timestamptz,
  min_followers         integer CHECK (min_followers IS NULL OR min_followers >= 0),
  required_creator_count integer NOT NULL DEFAULT 1 CHECK (required_creator_count > 0),
  status                brief_status NOT NULL DEFAULT 'draft',
  approval_request_id   uuid REFERENCES approval_requests(id),
  published_at          timestamptz,
  filled_at             timestamptz,
  closed_at             timestamptz,
  closed_by_member_id   uuid,
  created_at            timestamptz NOT NULL DEFAULT now(),
  updated_at            timestamptz NOT NULL DEFAULT now(),
  UNIQUE (org_id, id),
  FOREIGN KEY (org_id, branch_id)           REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, owner_member_id)     REFERENCES org_members(org_id, id),
  FOREIGN KEY (org_id, closed_by_member_id) REFERENCES org_members(org_id, id),
  CHECK (status = 'draft' OR published_at IS NOT NULL),
  CHECK (status <> 'closed' OR closed_at IS NOT NULL),
  CHECK (budget_amount <= budget_cap OR approval_request_id IS NOT NULL OR status = 'draft')   -- publishing above the cap needs an approval record
);
CREATE INDEX idx_briefs_open ON briefs(published_at DESC) WHERE status = 'open';
CREATE INDEX idx_briefs_org ON briefs(org_id, branch_id, status);
CREATE INDEX idx_briefs_title_trgm ON briefs USING gin (title gin_trgm_ops);

CREATE TABLE brief_deliverables (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brief_id             uuid NOT NULL REFERENCES briefs(id) ON DELETE CASCADE,
  position             integer NOT NULL,
  title                text NOT NULL,
  description          text,
  platform             social_platform,
  quantity             integer NOT NULL DEFAULT 1 CHECK (quantity > 0),
  due_at               timestamptz,
  acceptance_criteria  text,
  UNIQUE (brief_id, position)
);
CREATE TABLE brief_platforms (
  brief_id  uuid NOT NULL REFERENCES briefs(id) ON DELETE CASCADE,
  platform  social_platform NOT NULL,
  PRIMARY KEY (brief_id, platform)
);
CREATE TABLE brief_genres (
  brief_id  uuid NOT NULL REFERENCES briefs(id) ON DELETE CASCADE,
  genre_id  integer NOT NULL REFERENCES genres(id),
  PRIMARY KEY (brief_id, genre_id)
);

CREATE TABLE events (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id               uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  branch_id            uuid,
  owner_member_id      uuid NOT NULL,                      -- only owner, Branch Manager or higher edit capacity / invite list
  mode                 event_mode NOT NULL,
  title                text NOT NULL,
  description          text,
  venue_name           text,
  venue_address        text,
  city                 text,
  country              char(2),
  online_url           text,
  starts_at            timestamptz NOT NULL,
  ends_at              timestamptz NOT NULL,
  capacity             integer NOT NULL CHECK (capacity > 0),   -- walk-in: max attendees; invite-only: max invites accepted
  requires_approval    boolean NOT NULL DEFAULT false,          -- host approval for walk-ins
  verified_creators_only boolean NOT NULL DEFAULT true,
  min_followers        integer CHECK (min_followers IS NULL OR min_followers >= 0),
  is_paid              boolean NOT NULL DEFAULT false,          -- optional deal per attendee
  status               event_status NOT NULL DEFAULT 'draft',
  approval_request_id  uuid REFERENCES approval_requests(id),
  published_at         timestamptz,
  cancelled_at         timestamptz,
  cancel_reason        text,
  created_at           timestamptz NOT NULL DEFAULT now(),
  updated_at           timestamptz NOT NULL DEFAULT now(),
  UNIQUE (org_id, id),
  FOREIGN KEY (org_id, branch_id)       REFERENCES org_branches(org_id, id),
  FOREIGN KEY (org_id, owner_member_id) REFERENCES org_members(org_id, id),
  CHECK (ends_at > starts_at),
  CHECK (mode = 'walk_in' OR NOT requires_approval),
  CHECK (status = 'draft' OR published_at IS NOT NULL),
  CHECK (status <> 'cancelled' OR cancelled_at IS NOT NULL)
);
CREATE INDEX idx_events_walkin_open ON events(starts_at) WHERE mode = 'walk_in' AND status IN ('published','full');
CREATE INDEX idx_events_org ON events(org_id, branch_id, status);

CREATE TABLE event_deliverables (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  event_id     uuid NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  position     integer NOT NULL,
  title        text NOT NULL,
  description  text,
  platform     social_platform,
  due_at       timestamptz,
  UNIQUE (event_id, position)
);
CREATE TABLE event_platforms (
  event_id  uuid NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  platform  social_platform NOT NULL,
  PRIMARY KEY (event_id, platform)
);
CREATE TABLE event_genres (
  event_id  uuid NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  genre_id  integer NOT NULL REFERENCES genres(id),
  PRIMARY KEY (event_id, genre_id)
);
