-- =====================================================================
-- 16  Seed: permission catalog, brand system roles, creator manager presets
-- Mirrors the section 4 permission matrix. "Anything not listed is denied."
-- Conditions (🟡) are stored on the grant: scope, condition_key, requires_flag, limit_kind.
-- =====================================================================

-- ---------- brand permission catalog ----------------------------------
INSERT INTO permissions(key, side, category, description, requires_step_up) VALUES
('brand.members.manage',        'brand','team',      'Manage members, roles and branches', true),
('brand.team.view',             'brand','team',      'Open Team & Access', false),
('brand.budgets.set',           'brand','money',     'Set budgets, approval and release limits', true),
('brand.portfolio.edit',        'brand','profile',   'Edit Company Portfolio', false),
('brand.creators.discover',     'brand','outreach',  'Discover creators and open Media Kits', false),
('brand.outreach.claim_invite', 'brand','outreach',  'Claim a creator and send invites (always passes the outreach check)', false),
('brand.outreach.reassign',     'brand','outreach',  'Force a reassignment of a relationship owner', true),
('brand.briefs.draft',          'brand','engage',    'Draft briefs', false),
('brand.events.draft',          'brand','engage',    'Draft events', false),
('brand.briefs.publish',        'brand','engage',    'Publish briefs', false),
('brand.events.publish',        'brand','engage',    'Publish (host) events', false),
('brand.applications.decide',   'brand','engage',    'Accept or reject applications', false),
('brand.chat.participate',      'brand','chat',      'Chat with creators', false),
('brand.chat.view',             'brand','chat',      'Read chat threads (read-only)', false),
('brand.chat.export',           'brand','chat',      'Export chat (Owners only)', true),
('brand.deals.view',            'brand','deals',     'Open the Deal workspace', false),
('brand.contracts.draft_send',  'brand','deals',     'Draft and send contract versions', false),
('brand.contracts.sign',        'brand','deals',     'Sign contracts for the brand (Authorized Signatory)', true),
('brand.payments.hold',         'brand','money',     'Place a protected payment hold (fund)', true),
('brand.payments.release',      'brand','money',     'Release funds on an approved deliverable', true),
('brand.payments.refund',       'brand','money',     'Handle refunds', true),
('brand.payments.view_amounts', 'brand','money',     'View payment amounts', false),
('brand.payments.view_summary', 'brand','money',     'View payment summary only', false),
('brand.deliverables.approve',  'brand','execution', 'Approve deliverables', false),
('brand.disputes.request',      'brand','disputes',  'Request a dispute (someone with authority confirms)', false),
('brand.disputes.raise',        'brand','disputes',  'Raise a dispute (freezes funds)', true),
('brand.disputes.decide_outcome','brand','disputes', 'Accept or reject the AI dispute outcome', true),
('brand.reviews.write',         'brand','trust',     'Write the brand review', false),
('brand.data.export_roster',    'brand','data',      'Export roster or creator data (logged, rate limited)', true),
('brand.audit.view',            'brand','audit',     'View the audit log', false),
('brand.approvals.view_queue',  'brand','approvals', 'Open the Approvals queue', false),
('brand.approvals.decide',      'brand','approvals', 'Decide spend, publish, signing, release and handoff requests', false),
('brand.access_requests.decide','brand','team',      'Approve cross-branch access requests', false);

-- ---------- creator permission catalog --------------------------------
-- is_delegable = false  =>  creator-only, can never be put in a manager role (C7)
INSERT INTO permissions(key, side, category, description, is_delegable, requires_step_up) VALUES
('creator.calendar.view',          'creator','schedule',  'View calendar, deliverable due dates', true, false),
('creator.invites.view',           'creator','engage',    'View invites and applications (titles, dates)', true, false),
('creator.calendar.add_manual',    'creator','schedule',  'Add manual calendar events', true, false),
('creator.replies.suggest',        'creator','engage',    'Suggest replies to the creator', true, false),
('creator.activity.view_own',      'creator','audit',     'See the manager''s own actions', true, false),
('creator.chat.read',              'creator','chat',      'Read chat', true, false),
('creator.chat.send',              'creator','chat',      'Chat with the brand (labeled Manager)', true, false),
('creator.contracts.view_terms',   'creator','deals',     'See contract terms and amounts being negotiated', true, false),
('creator.briefs.apply',           'creator','engage',    'Apply to briefs', true, false),
('creator.contracts.propose',      'creator','deals',     'Propose or counter contract versions', true, false),
('creator.invites.respond',        'creator','engage',    'Accept or decline invites (Ask me first may apply)', true, false),
('creator.events.join',            'creator','engage',    'Join walk-in events', true, false),
('creator.collab.draft',           'creator','network',   'Draft a collaboration request', true, false),
('creator.deliverables.submit',    'creator','execution', 'Submit deliverables', true, false),
('creator.mediakit.edit',          'creator','profile',   'Edit Media Kit content (bio, portfolio)', true, false),
('creator.payments.view_status',   'creator','money',     'View payment status', true, false),
('creator.disputes.prepare',       'creator','disputes',  'Prepare dispute evidence', true, false),
('creator.reviews.draft',          'creator','trust',     'Draft the creator review', true, false),
-- optional toggles
('creator.payments.view_amounts',  'creator','money',     'Toggle: payment amounts', true, false),
('creator.earnings.view',          'creator','money',     'Toggle: earnings history', true, false),
('creator.disputes.view_details',  'creator','disputes',  'Toggle: dispute details', true, false),
('creator.contracts.sign_delegated','creator','deals',    'Toggle: delegated signing within a per-deal cap', true, true),
-- creator-only
('creator.rates.edit',             'creator','profile',   'Edit rates (manager can only suggest)', false, false),
('creator.rate_floor.view',        'creator','profile',   'See the private minimum-rate floor', false, false),
('creator.private_notes.view',     'creator','profile',   'See private notes', false, false),
('creator.payout.view',            'creator','money',     'See payout account, bank and tax details', false, false),
('creator.payout.change',          'creator','money',     'Change payout account (48 hour cooling-off)', false, true),
('creator.identity.view',          'creator','security',  'See identity and verification documents', false, false),
('creator.identity.change',        'creator','security',  'Change identity or KYC details', false, true),
('creator.security.change',        'creator','security',  'Password, 2FA and security settings', false, true),
('creator.platform_feedback.view', 'creator','trust',     'See private platform feedback', false, false),
('creator.disputes.raise',         'creator','disputes',  'Raise a dispute', false, true),
('creator.disputes.decide_outcome','creator','disputes',  'Accept or reject the AI outcome', false, true),
('creator.reviews.submit',         'creator','trust',     'Submit the creator review', false, true),
('creator.managers.manage',        'creator','team',      'Add or remove managers and change scopes', false, true);

-- silence the helper SELECTs below (psql only)
\o /dev/null

-- ---------- helper to keep the seed readable --------------------------
CREATE FUNCTION _seed_brand_role(p_key text, p_name text, p_desc text, p_scope role_scope_rule, p_rank integer) RETURNS void LANGUAGE sql AS $$
  INSERT INTO org_roles(org_id, system_key, name, description, scope_rule, rank, is_system) VALUES (NULL, p_key, p_name, p_desc, p_scope, p_rank, true);
$$;
CREATE FUNCTION _grant_brand(p_role text, p_perm text, p_scope grant_scope DEFAULT 'organization',
                             p_cond text DEFAULT NULL, p_flag member_flag DEFAULT NULL, p_limit limit_kind DEFAULT NULL) RETURNS void LANGUAGE sql AS $$
  INSERT INTO org_role_permissions(role_id, permission_id, scope, condition_key, requires_flag, limit_kind)
  SELECT r.id, p.id, p_scope, p_cond, p_flag, p_limit FROM org_roles r, permissions p
   WHERE r.system_key = p_role AND r.org_id IS NULL AND p.key = p_perm;
$$;

SELECT _seed_brand_role('owner','Owner','Legal owner of the account. Billing, verification, appoints Brand Managers, closes the organization.','organization_only',100);
SELECT _seed_brand_role('brand_manager','Brand Manager','Runs the brand''s presence across all branches. Cannot touch Owners or grant above their own role.','organization_only',80);
SELECT _seed_brand_role('branch_manager','Branch Manager','Runs one branch: team, briefs, events and deals.','branch_only',60);
SELECT _seed_brand_role('finance','Finance','Places protected holds, second-approves releases, handles refunds. Cannot contact creators or edit briefs.','either',50);
SELECT _seed_brand_role('marketing','Marketing Employee','Discovers creators, drafts briefs, claims creators, chats, drafts contracts, reviews deliverables.','branch_only',40);
SELECT _seed_brand_role('viewer','Viewer','Read-only access for legal, audit or leadership.','either',10);

-- 👑 Owner: everything (Owners hold every flag and unlimited limits, set in org_member_authority)
SELECT _grant_brand('owner', k) FROM unnest(ARRAY[
 'brand.members.manage','brand.team.view','brand.budgets.set','brand.portfolio.edit','brand.creators.discover','brand.outreach.claim_invite',
 'brand.outreach.reassign','brand.briefs.draft','brand.events.draft','brand.briefs.publish','brand.events.publish','brand.applications.decide',
 'brand.chat.participate','brand.chat.view','brand.chat.export','brand.deals.view','brand.contracts.draft_send','brand.contracts.sign',
 'brand.payments.hold','brand.payments.release','brand.payments.refund','brand.payments.view_amounts','brand.payments.view_summary',
 'brand.deliverables.approve','brand.disputes.raise','brand.disputes.decide_outcome','brand.reviews.write','brand.data.export_roster',
 'brand.audit.view','brand.approvals.view_queue','brand.approvals.decide','brand.access_requests.decide']) AS t(k);

-- 🧭 Brand Manager
SELECT _grant_brand('brand_manager','brand.members.manage','organization','cannot_touch_owners_or_grant_above_own_role');
SELECT _grant_brand('brand_manager', k) FROM unnest(ARRAY[
 'brand.team.view','brand.budgets.set','brand.portfolio.edit','brand.creators.discover','brand.outreach.claim_invite','brand.outreach.reassign',
 'brand.briefs.draft','brand.events.draft','brand.briefs.publish','brand.events.publish','brand.applications.decide','brand.chat.participate',
 'brand.chat.view','brand.deals.view','brand.contracts.draft_send','brand.payments.refund','brand.payments.view_amounts','brand.payments.view_summary',
 'brand.deliverables.approve','brand.disputes.raise','brand.disputes.decide_outcome','brand.reviews.write','brand.audit.view',
 'brand.approvals.view_queue','brand.approvals.decide','brand.access_requests.decide']) AS t(k);
SELECT _grant_brand('brand_manager','brand.contracts.sign','organization','within_signing_limit','authorized_signatory','signing');
SELECT _grant_brand('brand_manager','brand.payments.hold','organization',NULL,'funder');
SELECT _grant_brand('brand_manager','brand.payments.release','organization','above_limit_needs_second_approver',NULL,'release');
SELECT _grant_brand('brand_manager','brand.data.export_roster','organization','logged_and_rate_limited');

-- 📍 Branch Manager (own branch only)
SELECT _grant_brand('branch_manager','brand.members.manage','branch','marketing_and_viewer_members_of_own_branch_only');
SELECT _grant_brand('branch_manager','brand.budgets.set','branch','inside_assigned_branch_budget',NULL,'budget');
SELECT _grant_brand('branch_manager','brand.portfolio.edit','branch','own_branch_section');
SELECT _grant_brand('branch_manager', k, 'branch') FROM unnest(ARRAY[
 'brand.team.view','brand.creators.discover','brand.outreach.claim_invite','brand.briefs.draft','brand.events.draft','brand.briefs.publish',
 'brand.events.publish','brand.applications.decide','brand.chat.participate','brand.chat.view','brand.deals.view','brand.contracts.draft_send',
 'brand.payments.view_summary','brand.deliverables.approve','brand.reviews.write','brand.approvals.view_queue','brand.approvals.decide',
 'brand.access_requests.decide']) AS t(k);
SELECT _grant_brand('branch_manager','brand.contracts.sign','branch','within_signing_limit','authorized_signatory','signing');
SELECT _grant_brand('branch_manager','brand.payments.release','branch','above_limit_needs_second_approver',NULL,'release');
SELECT _grant_brand('branch_manager','brand.payments.view_amounts','branch','own_branch');
SELECT _grant_brand('branch_manager','brand.disputes.raise','branch','request_then_confirm');
SELECT _grant_brand('branch_manager','brand.disputes.decide_outcome','branch','within_branch_limit',NULL,'budget');
SELECT _grant_brand('branch_manager','brand.audit.view','branch','own_branch');

-- 📣 Marketing Employee (own work in own branch)
SELECT _grant_brand('marketing','brand.creators.discover','branch');
SELECT _grant_brand('marketing','brand.outreach.claim_invite','own');
SELECT _grant_brand('marketing','brand.briefs.draft','branch');
SELECT _grant_brand('marketing','brand.events.draft','branch');
SELECT _grant_brand('marketing','brand.briefs.publish','own','within_brief_budget_cap');
SELECT _grant_brand('marketing','brand.applications.decide','own','own_briefs');
SELECT _grant_brand('marketing','brand.chat.participate','own','own_engagements');
SELECT _grant_brand('marketing','brand.chat.view','own','own_engagements');
SELECT _grant_brand('marketing','brand.deals.view','own','own_deals');
SELECT _grant_brand('marketing','brand.contracts.draft_send','own','up_to_approval_limit_else_internal_approval',NULL,'approval');
SELECT _grant_brand('marketing','brand.deliverables.approve','own','own_deals');
SELECT _grant_brand('marketing','brand.payments.release','own','above_limit_needs_second_approver',NULL,'release');
SELECT _grant_brand('marketing','brand.disputes.request','own','request_only');
SELECT _grant_brand('marketing','brand.reviews.write','own','only_if_deal_owner');
SELECT _grant_brand('marketing','brand.payments.view_amounts','own','own_deals');
SELECT _grant_brand('marketing','brand.payments.view_summary','own','own_deals');

-- 💳 Finance (org-wide or one branch)
SELECT _grant_brand('finance', k) FROM unnest(ARRAY[
 'brand.deals.view','brand.payments.hold','brand.payments.refund','brand.payments.view_amounts','brand.payments.view_summary','brand.approvals.view_queue']) AS t(k);
SELECT _grant_brand('finance','brand.payments.release','organization','second_approver',NULL,'release');
SELECT _grant_brand('finance','brand.audit.view','organization','payments_only');
SELECT _grant_brand('finance','brand.approvals.decide','organization','payment_related_only');

-- 👁️ Viewer (read-only)
SELECT _grant_brand('viewer','brand.creators.discover','organization','view_only');
SELECT _grant_brand('viewer','brand.chat.view','organization','view_only');
SELECT _grant_brand('viewer','brand.deals.view','organization','view_only');
SELECT _grant_brand('viewer','brand.payments.view_summary','organization','summary_only');
SELECT _grant_brand('viewer','brand.audit.view','organization','view_only');

-- ---------- creator manager presets (cumulative) ----------------------
INSERT INTO creator_roles(creator_id, system_key, name, description, is_system) VALUES
 (NULL,'scheduler','Scheduler','Calendar, invites and applications (titles, dates), deliverable due dates. Nothing binding.',true),
 (NULL,'negotiator','Negotiator','Scheduler, plus briefs, chat, contract terms and amounts. Cannot accept, sign or submit.',true),
 (NULL,'operator','Operator','Negotiator, plus deliverables and payment status. Responds to invites, submits deliverables, edits Media Kit.',true);

CREATE FUNCTION _grant_creator(p_role text, p_perm text) RETURNS void LANGUAGE sql AS $$
  INSERT INTO creator_role_permissions(role_id, permission_id)
  SELECT r.id, p.id FROM creator_roles r, permissions p WHERE r.system_key = p_role AND r.creator_id IS NULL AND p.key = p_perm AND p.is_delegable;
$$;
SELECT _grant_creator(r, k) FROM unnest(ARRAY['scheduler','negotiator','operator']) AS rr(r),
  unnest(ARRAY['creator.calendar.view','creator.invites.view','creator.calendar.add_manual','creator.replies.suggest','creator.activity.view_own']) AS t(k);
SELECT _grant_creator(r, k) FROM unnest(ARRAY['negotiator','operator']) AS rr(r),
  unnest(ARRAY['creator.chat.read','creator.chat.send','creator.contracts.view_terms','creator.briefs.apply','creator.contracts.propose']) AS t(k);
SELECT _grant_creator('operator', k) FROM unnest(ARRAY[
  'creator.invites.respond','creator.events.join','creator.collab.draft','creator.deliverables.submit','creator.mediakit.edit',
  'creator.payments.view_status','creator.disputes.prepare','creator.reviews.draft']) AS t(k);

DROP FUNCTION _seed_brand_role(text,text,text,role_scope_rule,integer);
DROP FUNCTION _grant_brand(text,text,grant_scope,text,member_flag,limit_kind);
DROP FUNCTION _grant_creator(text,text);

\o
