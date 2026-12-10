-- =====================================================================
-- CollaboNet - PostgreSQL schema (target: PostgreSQL 14+)
-- 01  Extensions, domains, enum types, shared helper functions
-- Source of truth: docs/source/real real flow ... .md
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;     -- digest(), gen_random_bytes()
CREATE EXTENSION IF NOT EXISTS citext;       -- case-insensitive emails/handles
CREATE EXTENSION IF NOT EXISTS pg_trgm;      -- fuzzy search in Discover / Find Work
CREATE EXTENSION IF NOT EXISTS btree_gist;   -- reserved for range/exclusion constraints

-- ---------- domains ----------------------------------------------------
CREATE DOMAIN money_amount  AS numeric(14,2) CHECK (VALUE >= 0);
CREATE DOMAIN currency_code AS char(3)       CHECK (VALUE ~ '^[A-Z]{3}$');
CREATE DOMAIN percentage    AS numeric(5,2)  CHECK (VALUE >= 0 AND VALUE <= 100);
CREATE DOMAIN score_0_100   AS numeric(5,2)  CHECK (VALUE >= 0 AND VALUE <= 100);
CREATE DOMAIN rating_1_5    AS smallint      CHECK (VALUE BETWEEN 1 AND 5);

-- ---------- identity / security ---------------------------------------
CREATE TYPE user_status          AS ENUM ('pending','active','suspended','deactivated');
CREATE TYPE signup_persona       AS ENUM ('brand','creator');
CREATE TYPE auth_factor_type     AS ENUM ('totp','webauthn_biometric','sms','email_otp','recovery_code');
CREATE TYPE step_up_method       AS ENUM ('biometric','totp','sms','email_otp','password');
CREATE TYPE step_up_purpose      AS ENUM (
  'contract_acceptance','contract_signature','fund_hold','release_funds','payout_change',
  'role_change','owner_change','manager_grant','security_change','dispute_action',
  'export_data','review_submit','identity_change');
CREATE TYPE verification_subject AS ENUM ('user','creator','organization','manager');
CREATE TYPE verification_kind    AS ENUM ('identity','business','social_account','work_email','tax');
CREATE TYPE verification_status  AS ENUM ('not_started','skipped','pending','verified','rejected','expired');
CREATE TYPE file_scan_status     AS ENUM ('pending','clean','infected','failed');
CREATE TYPE platform_staff_role  AS ENUM ('support','panel_reviewer','admin');

-- ---------- brand organization / RBAC ---------------------------------
CREATE TYPE org_status           AS ENUM ('active','suspended','closed');
CREATE TYPE branch_status        AS ENUM ('active','archived');
CREATE TYPE org_member_status    AS ENUM ('invited','active','suspended','removed');
CREATE TYPE invite_status        AS ENUM ('pending','accepted','revoked','expired');
CREATE TYPE role_scope_rule      AS ENUM ('organization_only','branch_only','either');
CREATE TYPE grant_scope          AS ENUM ('organization','branch','own');
CREATE TYPE member_flag          AS ENUM ('authorized_signatory','funder');
CREATE TYPE limit_kind           AS ENUM ('approval','signing','release','budget');
CREATE TYPE perm_side            AS ENUM ('brand','creator');
CREATE TYPE grant_effect         AS ENUM ('allow','deny');
CREATE TYPE approval_type        AS ENUM (
  'contract_send','brief_publish','event_publish','second_signatory','release_second_approval',
  'spend_budget','role_change','member_invite','export','other');
CREATE TYPE approval_status      AS ENUM ('pending','approved','rejected','cancelled','expired');
CREATE TYPE access_request_status AS ENUM ('pending','approved','denied','expired','revoked');
CREATE TYPE reassignment_reason  AS ENUM ('offboarding','owner_inactive','role_change','manual','branch_move');
CREATE TYPE reassignment_status  AS ENUM ('queued','assigned','dismissed');
CREATE TYPE risk_alert_type      AS ENUM ('repeat_pair_rising_amounts','role_change','payout_change','mass_export','bulk_invite','other');
CREATE TYPE risk_alert_status    AS ENUM ('open','reviewing','dismissed','confirmed');
CREATE TYPE escalation_level     AS ENUM ('owner','branch_manager','brand_manager','owner_role');
CREATE TYPE escalation_reason    AS ENUM ('handoff_no_reply','deliverable_review_overdue','owner_inactive','approval_pending','deal_stalled','other');

-- ---------- creator side ----------------------------------------------
CREATE TYPE social_platform      AS ENUM ('instagram','youtube','tiktok','x','linkedin','facebook','twitch','snapchat','pinterest','podcast','blog','other');
CREATE TYPE creator_status       AS ENUM ('active','suspended','deactivated');
CREATE TYPE manager_status       AS ENUM ('invited','pending_verification','active','revoked');
CREATE TYPE manager_preset       AS ENUM ('scheduler','negotiator','operator','custom');
CREATE TYPE routing_mode         AS ENUM ('manager_first','either');
CREATE TYPE payout_status        AS ENUM ('pending_verification','cooling_off','active','disabled');
CREATE TYPE connection_status    AS ENUM ('pending','accepted','declined','blocked','removed');

-- ---------- outreach ownership ----------------------------------------
CREATE TYPE claim_state          AS ENUM ('claimed','invited','engaged');
CREATE TYPE claim_release_reason AS ENUM (
  'draft_abandoned','lock_expired','invite_expired','invite_withdrawn','invite_rejected',
  'owner_inactive','owner_suspended','owner_removed','owner_moved','deal_completed',
  'relationship_ended','manual');
CREATE TYPE handoff_kind         AS ENUM ('ask_owner','handoff','delegation','notify_when_free');
CREATE TYPE handoff_status       AS ENUM ('pending','approved','rejected','escalated','forced','cancelled','fulfilled');
CREATE TYPE transfer_kind        AS ENUM ('handoff_approved','escalated_decision','forced_reassignment','offboarding_reassignment');
CREATE TYPE delegation_status    AS ENUM ('active','revoked','ended');

-- ---------- engagement (briefs, events, invites, applications) ---------
CREATE TYPE brief_status         AS ENUM ('draft','open','filled','closed');
CREATE TYPE event_mode           AS ENUM ('walk_in','invite_only');
CREATE TYPE event_status         AS ENUM ('draft','published','full','live','ended','reviewed','cancelled');
CREATE TYPE invitation_target    AS ENUM ('brief','event');
-- 'held' = blocked by the outreach check until handoff/approval (section 11); 'invited' = sent
CREATE TYPE invitation_status    AS ENUM ('held','invited','accepted','declined','expired','withdrawn');
CREATE TYPE application_status   AS ENUM ('applied','accepted','rejected','withdrawn');
CREATE TYPE registration_status  AS ENUM ('pending_approval','confirmed','rejected','cancelled','attended','no_show');
CREATE TYPE collab_status        AS ENUM ('requested','accepted','declined','withdrawn','expired');
CREATE TYPE collaboration_status AS ENUM ('active','completed','ended');

-- ---------- chat -------------------------------------------------------
CREATE TYPE thread_type          AS ENUM ('brand_creator','creator_creator');
CREATE TYPE thread_origin_type   AS ENUM ('invitation','application','event_registration','collab_request');
CREATE TYPE party_side           AS ENUM ('brand','creator');
CREATE TYPE message_kind         AS ENUM ('text','attachment','voice_note','system');
CREATE TYPE actor_capacity       AS ENUM ('self','manager_on_behalf','brand_member','platform_staff','ai','system');

-- ---------- deals / contract ------------------------------------------
CREATE TYPE deal_source          AS ENUM ('brief','event','collab','direct');
CREATE TYPE deal_status          AS ENUM ('draft','negotiating','pending_signature','pending_funding','active','disputed','completed','cancelled');
CREATE TYPE deal_participant_role AS ENUM ('owner','backup_owner','approver','participant','watcher','signatory','funder','manager','creator');
CREATE TYPE contract_version_status AS ENUM (
  'draft','pending_internal_approval','internal_rejected','sent','changes_requested',
  'superseded','accepted','signed','withdrawn');
CREATE TYPE change_request_status AS ENUM ('open','resolved','withdrawn');
CREATE TYPE signer_capacity      AS ENUM ('creator','manager_delegated','authorized_signatory','second_signatory');

-- ---------- execution / payments --------------------------------------
CREATE TYPE deliverable_status   AS ENUM ('not_started','in_progress','submitted','under_review','changes_requested','approved','disputed','rejected');
CREATE TYPE review_decision      AS ENUM ('approved','changes_requested');
CREATE TYPE milestone_status     AS ENUM ('pending','ready_for_release','released','frozen','refunded','cancelled');
CREATE TYPE funding_status       AS ENUM ('unfunded','pending_authorization','held','partially_released','released','frozen','refunded');
CREATE TYPE hold_status          AS ENUM ('pending_authorization','held','failed','cancelled','partially_released','released','frozen','refunded');
CREATE TYPE release_kind         AS ENUM ('milestone_approval','dispute_resolution');
CREATE TYPE release_status       AS ENUM ('requested','pending_second_approval','approved','processing','paid','failed','cancelled');
CREATE TYPE refund_reason        AS ENUM ('deal_cancelled','dispute_resolved','remaining_balance','payment_failed');
CREATE TYPE refund_status        AS ENUM ('requested','approved','processing','refunded','failed','cancelled');
CREATE TYPE ledger_entry_type    AS ENUM ('hold_authorized','hold_failed','release','refund','adjustment');

-- ---------- disputes / reviews ----------------------------------------
CREATE TYPE dispute_reason       AS ENUM ('revision_rounds_exhausted','deadline_missed','unresponsive');
CREATE TYPE dispute_status       AS ENUM (
  'pending_confirmation','evidence_open','ai_review','awaiting_responses','panel_review','resolved','cancelled');
CREATE TYPE evidence_kind        AS ENUM ('statement','file','link','chat_reference','deliverable_reference');
CREATE TYPE dispute_outcome      AS ENUM ('creator_favor','brand_favor','split','resume_work');
CREATE TYPE outcome_decided_via  AS ENUM ('both_accepted_ai','panel');
CREATE TYPE response_decision    AS ENUM ('accept','reject');
CREATE TYPE panel_vote           AS ENUM ('creator_favor','brand_favor','split','resume_work','abstain');
CREATE TYPE review_direction     AS ENUM ('brand_to_creator','creator_to_brand');
CREATE TYPE review_status        AS ENUM ('draft','submitted','hidden_by_moderation');
CREATE TYPE conduct_report_status AS ENUM ('open','reviewing','resolved','dismissed');

-- ---------- calendar / notifications / exports ------------------------
CREATE TYPE calendar_kind        AS ENUM ('deliverable_due','milestone_due','event','brief_deadline','manual','reminder');
CREATE TYPE notification_channel AS ENUM ('in_app','email','push','sms');
CREATE TYPE delivery_status      AS ENUM ('queued','sent','delivered','failed','suppressed');
CREATE TYPE export_kind          AS ENUM ('deal_contract','chat','dispute_pack','roster','creator_data','audit_log');
CREATE TYPE export_status        AS ENUM ('requested','processing','ready','failed','expired');

-- ---------- shared trigger helpers ------------------------------------
CREATE OR REPLACE FUNCTION fn_set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at := now(); RETURN NEW; END $$;

-- Append-only tables (audit log, signatures, snapshots, ledger) can never be changed.
CREATE OR REPLACE FUNCTION fn_block_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% on % is not allowed: table is append-only', TG_OP, TG_TABLE_NAME
    USING ERRCODE = 'restrict_violation';
END $$;
