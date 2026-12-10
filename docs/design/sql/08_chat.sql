-- =====================================================================
-- 08  Chat (Inbox)
-- Covers: section 12, principle 2 ("talk only after acceptance"), C4, B6
-- ONE thread per Brand organization + Creator, reused as the Chat tab of every deal.
-- Colleagues and the creator's manager join as LABELED PARTICIPANTS, never as new threads.
-- =====================================================================

CREATE TABLE chat_threads (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  thread_type         thread_type NOT NULL,
  org_id              uuid REFERENCES organizations(id),
  creator_id          uuid NOT NULL REFERENCES creators(id),
  other_creator_id    uuid REFERENCES creators(id),             -- creator-creator threads only
  routing_mode        routing_mode,                              -- NULL = use creator_private_settings.routing_mode
  last_message_at     timestamptz,
  archived_at         timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, org_id, creator_id),
  CHECK ((thread_type = 'brand_creator'   AND org_id IS NOT NULL AND other_creator_id IS NULL)
      OR (thread_type = 'creator_creator' AND org_id IS NULL AND other_creator_id IS NOT NULL AND creator_id <> other_creator_id))
);
CREATE UNIQUE INDEX uq_thread_brand_creator ON chat_threads(org_id, creator_id) WHERE thread_type = 'brand_creator';
CREATE UNIQUE INDEX uq_thread_creator_pair ON chat_threads(LEAST(creator_id, other_creator_id), GREATEST(creator_id, other_creator_id)) WHERE thread_type = 'creator_creator';
CREATE INDEX idx_threads_creator ON chat_threads(creator_id, last_message_at DESC);
CREATE INDEX idx_threads_org ON chat_threads(org_id, last_message_at DESC);

-- Where the conversation came from (context banner). A trigger refuses an origin that
-- has not been accepted/confirmed, so a chat can never exist without the acceptance gate.
CREATE TABLE chat_thread_origins (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  thread_id          uuid NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
  origin_type        thread_origin_type NOT NULL,
  invitation_id      uuid REFERENCES invitations(id),
  application_id     uuid REFERENCES applications(id),
  registration_id    uuid REFERENCES event_registrations(id),
  collab_request_id  uuid REFERENCES collab_requests(id),
  created_at         timestamptz NOT NULL DEFAULT now(),
  CHECK (num_nonnulls(invitation_id, application_id, registration_id, collab_request_id) = 1),
  CHECK ((origin_type = 'invitation'         AND invitation_id     IS NOT NULL)
      OR (origin_type = 'application'        AND application_id    IS NOT NULL)
      OR (origin_type = 'event_registration' AND registration_id   IS NOT NULL)
      OR (origin_type = 'collab_request'     AND collab_request_id IS NOT NULL))
);
CREATE UNIQUE INDEX uq_origin_invitation ON chat_thread_origins(invitation_id) WHERE invitation_id IS NOT NULL;
CREATE UNIQUE INDEX uq_origin_application ON chat_thread_origins(application_id) WHERE application_id IS NOT NULL;
CREATE UNIQUE INDEX uq_origin_registration ON chat_thread_origins(registration_id) WHERE registration_id IS NOT NULL;
CREATE UNIQUE INDEX uq_origin_collab ON chat_thread_origins(collab_request_id) WHERE collab_request_id IS NOT NULL;
CREATE INDEX idx_origins_thread ON chat_thread_origins(thread_id, created_at DESC);

CREATE TABLE chat_participants (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  thread_id           uuid NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
  user_id             uuid NOT NULL REFERENCES users(id),
  side                party_side NOT NULL,
  org_member_id       uuid REFERENCES org_members(id),            -- brand participants
  creator_manager_id  uuid REFERENCES creator_managers(id),       -- manager participants (label 'Manager')
  label               text NOT NULL,                              -- 'Brand X, contact Riya' / 'Manager' / 'Creator'
  role_label          text,                                       -- role + branch shown to colleagues
  branch_id           uuid REFERENCES org_branches(id),
  is_primary_contact  boolean NOT NULL DEFAULT false,             -- the relationship owner (rule 4)
  added_by_user_id    uuid REFERENCES users(id),
  added_at            timestamptz NOT NULL DEFAULT now(),
  removed_at          timestamptz,
  UNIQUE (thread_id, id),
  CHECK (side <> 'brand' OR org_member_id IS NOT NULL),
  CHECK (creator_manager_id IS NULL OR side = 'creator'),
  CHECK (org_member_id IS NULL OR side = 'brand')
);
CREATE UNIQUE INDEX uq_thread_participant_live ON chat_participants(thread_id, user_id) WHERE removed_at IS NULL;
CREATE UNIQUE INDEX uq_thread_primary_contact ON chat_participants(thread_id) WHERE is_primary_contact AND removed_at IS NULL AND side = 'brand';
CREATE INDEX idx_participants_user ON chat_participants(user_id) WHERE removed_at IS NULL;

CREATE TABLE chat_messages (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  thread_id             uuid NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
  sender_participant_id uuid,                                      -- NULL for system messages
  sender_user_id        uuid REFERENCES users(id),
  capacity              actor_capacity NOT NULL DEFAULT 'self',    -- 'manager_on_behalf' shows "by Manager, on behalf of Creator"
  kind                  message_kind NOT NULL DEFAULT 'text',
  body                  text,
  reply_to_message_id   uuid REFERENCES chat_messages(id),
  deal_id               uuid,                                      -- FK added in module 09 (message belongs to a deal context)
  created_at            timestamptz NOT NULL DEFAULT now(),
  edited_at             timestamptz,
  deleted_at            timestamptz,
  FOREIGN KEY (thread_id, sender_participant_id) REFERENCES chat_participants(thread_id, id),
  CHECK (kind = 'system' OR sender_participant_id IS NOT NULL),
  CHECK (kind NOT IN ('text','system') OR body IS NOT NULL)
);
CREATE INDEX idx_messages_thread ON chat_messages(thread_id, created_at DESC);
CREATE INDEX idx_messages_deal ON chat_messages(deal_id, created_at) WHERE deal_id IS NOT NULL;

CREATE TABLE chat_message_attachments (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  message_id  uuid NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
  file_id     uuid NOT NULL REFERENCES files(id),
  UNIQUE (message_id, file_id)
);

CREATE TABLE chat_read_state (
  thread_id            uuid NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
  user_id              uuid NOT NULL REFERENCES users(id),
  last_read_message_id uuid REFERENCES chat_messages(id),
  last_read_at         timestamptz NOT NULL DEFAULT now(),
  muted                boolean NOT NULL DEFAULT false,
  PRIMARY KEY (thread_id, user_id)
);

CREATE TABLE chat_ai_summaries (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  thread_id            uuid NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
  requested_by_user_id uuid NOT NULL REFERENCES users(id),
  from_message_id      uuid REFERENCES chat_messages(id),
  to_message_id        uuid REFERENCES chat_messages(id),
  summary              text NOT NULL,
  model                text,
  created_at           timestamptz NOT NULL DEFAULT now()
);

-- Private note areas: brand-internal notes for colleagues, and the creator-manager side channel.
-- The other side NEVER sees these. Queries must filter on side.
CREATE TABLE chat_internal_notes (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  thread_id        uuid NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
  side             party_side NOT NULL,
  author_user_id   uuid NOT NULL REFERENCES users(id),
  body             text NOT NULL,
  created_at       timestamptz NOT NULL DEFAULT now(),
  deleted_at       timestamptz
);
CREATE INDEX idx_internal_notes ON chat_internal_notes(thread_id, side, created_at);

-- Owners and Brand Managers may read a thread they were not added to, only through a logged access.
CREATE TABLE thread_privileged_access (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  thread_id    uuid NOT NULL REFERENCES chat_threads(id),
  org_id       uuid NOT NULL REFERENCES organizations(id),
  member_id    uuid NOT NULL REFERENCES org_members(id),
  reason       text NOT NULL,
  accessed_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_priv_access_thread ON thread_privileged_access(thread_id, accessed_at DESC);
