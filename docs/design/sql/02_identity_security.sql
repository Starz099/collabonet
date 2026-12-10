-- =====================================================================
-- 02  Identity, sessions, step-up / biometric auth, files, verification
-- Covers: principles 8, 13; RBAC flaws B8 (named seats, 2FA, device log), C1, C2, X1
-- A PERSON has one account (users). Brand membership and creator/manager
-- roles are attached in later modules; deals never belong to a user.
-- =====================================================================

CREATE TABLE users (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email                 citext NOT NULL UNIQUE,
  email_verified_at     timestamptz,
  phone_e164            text UNIQUE CHECK (phone_e164 IS NULL OR phone_e164 ~ '^\+[1-9][0-9]{6,14}$'),
  phone_verified_at     timestamptz,
  password_hash         text,                       -- NULL when social/SSO only
  full_name             text NOT NULL,
  display_name          text,
  avatar_file_id        uuid,                       -- FK added after files
  locale                text NOT NULL DEFAULT 'en',
  timezone              text NOT NULL DEFAULT 'UTC',
  status                user_status NOT NULL DEFAULT 'pending',
  signup_persona        signup_persona,             -- "Pick role" in onboarding. NULL when joined via invite
  onboarding_completed_at timestamptz,
  mfa_required          boolean NOT NULL DEFAULT false,  -- forced on for Owners, Signatories, Funders, Finance (B8)
  last_login_at         timestamptz,
  created_at            timestamptz NOT NULL DEFAULT now(),
  updated_at            timestamptz NOT NULL DEFAULT now(),
  deleted_at            timestamptz
);
COMMENT ON TABLE users IS 'One row per person. Contact details (email/phone) are never shown to counterparts; all contact is via platform chat.';

CREATE TABLE platform_staff (
  user_id      uuid PRIMARY KEY REFERENCES users(id),
  staff_role   platform_staff_role NOT NULL,
  active       boolean NOT NULL DEFAULT true,
  created_at   timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE platform_staff IS 'CollaboNet staff: dispute human-review panel, support, admins.';

-- ---------- files (single place for every upload) ----------------------
CREATE TABLE files (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  storage_key       text NOT NULL UNIQUE,           -- object-store key, never a public URL
  original_name     text NOT NULL,
  mime_type         text NOT NULL,
  size_bytes        bigint NOT NULL CHECK (size_bytes >= 0),
  sha256            bytea,
  duration_seconds  integer CHECK (duration_seconds IS NULL OR duration_seconds >= 0),  -- voice notes
  scan_status       file_scan_status NOT NULL DEFAULT 'pending',
  uploaded_by       uuid REFERENCES users(id),
  created_at        timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE users ADD CONSTRAINT users_avatar_fk FOREIGN KEY (avatar_file_id) REFERENCES files(id);

-- ---------- devices, sessions, factors, step-up -----------------------
CREATE TABLE user_devices (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id            uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  fingerprint_hash   text NOT NULL,
  label              text,
  platform           text,
  biometric_capable  boolean NOT NULL DEFAULT false,
  trusted            boolean NOT NULL DEFAULT false,
  first_seen_at      timestamptz NOT NULL DEFAULT now(),
  last_seen_at       timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, fingerprint_hash)
);

CREATE TABLE auth_factors (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id         uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  device_id       uuid REFERENCES user_devices(id) ON DELETE SET NULL,
  factor_type     auth_factor_type NOT NULL,
  credential_id   text,                              -- WebAuthn/passkey credential id (biometric)
  public_key      bytea,
  sign_count      bigint NOT NULL DEFAULT 0,
  secret_encrypted bytea,                            -- TOTP secret, encrypted by the app
  label           text,
  created_at      timestamptz NOT NULL DEFAULT now(),
  last_used_at    timestamptz,
  disabled_at     timestamptz,
  CHECK (factor_type <> 'webauthn_biometric' OR (credential_id IS NOT NULL AND public_key IS NOT NULL))
);
CREATE UNIQUE INDEX uq_auth_factor_credential ON auth_factors(credential_id) WHERE credential_id IS NOT NULL;

CREATE TABLE user_sessions (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id               uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  device_id             uuid REFERENCES user_devices(id) ON DELETE SET NULL,
  ip_address            inet,
  user_agent            text,
  -- "Acting as" switcher for managers and org/branch context for brand members.
  -- FKs to creators/organizations/branches are added in later modules.
  acting_as_creator_id  uuid,
  acting_as_org_id      uuid,
  acting_branch_id      uuid,
  started_at            timestamptz NOT NULL DEFAULT now(),
  last_seen_at          timestamptz NOT NULL DEFAULT now(),
  expires_at            timestamptz NOT NULL,
  revoked_at            timestamptz,
  revoked_reason        text                          -- 'logout','offboarding','manager_revoked','role_change',...
);
CREATE INDEX idx_sessions_user_active ON user_sessions(user_id) WHERE revoked_at IS NULL;

-- Every high-stakes action stores the proof that the person re-authenticated (principle 13).
CREATE TABLE step_up_events (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       uuid NOT NULL REFERENCES users(id),
  session_id    uuid REFERENCES user_sessions(id),
  factor_id     uuid REFERENCES auth_factors(id),
  purpose       step_up_purpose NOT NULL,
  method        step_up_method NOT NULL,
  entity_type   text,
  entity_id     uuid,
  succeeded     boolean NOT NULL,
  ip_address    inet,
  created_at    timestamptz NOT NULL DEFAULT now(),
  expires_at    timestamptz,                         -- how long this proof may be consumed
  consumed_at   timestamptz,
  CHECK (method <> 'biometric' OR factor_id IS NOT NULL)
);
CREATE INDEX idx_step_up_user ON step_up_events(user_id, created_at DESC);

-- ---------- verification (identity, business, social, work email, tax) -
CREATE TABLE verification_records (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  subject_type   verification_subject NOT NULL,
  subject_id     uuid NOT NULL,                       -- polymorphic: user/creator/organization/manager(user) id
  kind           verification_kind NOT NULL,
  status         verification_status NOT NULL DEFAULT 'pending',
  provider       text,
  provider_ref   text,
  badge_label    text,                                -- e.g. 'Verified creator', 'Authorized by creator'
  submitted_at   timestamptz NOT NULL DEFAULT now(),
  reviewed_by    uuid REFERENCES users(id),
  reviewed_at    timestamptz,
  verified_at    timestamptz,
  expires_at     timestamptz,
  rejection_reason text,
  UNIQUE (subject_type, subject_id, kind)
);
CREATE INDEX idx_verif_subject ON verification_records(subject_type, subject_id);

CREATE TABLE verification_documents (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  verification_id uuid NOT NULL REFERENCES verification_records(id) ON DELETE CASCADE,
  file_id        uuid NOT NULL REFERENCES files(id),
  doc_type       text NOT NULL,                       -- 'passport','gst_certificate',...
  created_at     timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE verification_documents IS 'Identity/KYC documents. Never visible to a creator manager or brand (not toggleable).';
