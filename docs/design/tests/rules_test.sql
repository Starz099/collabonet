-- =====================================================================
-- Scenario tests: every business rule from the Notion doc that the schema enforces.
-- Run after install.sql:   psql -v ON_ERROR_STOP=1 -d collabonet -f tests/rules_test.sql
-- The whole script runs in one transaction and ROLLS BACK, so it leaves no data.
-- =====================================================================
\set ON_ERROR_STOP on
BEGIN;

CREATE FUNCTION pg_temp.expect_fail(p_label text, p_sql text) RETURNS void LANGUAGE plpgsql AS $$
DECLARE failed boolean := false;
BEGIN
  BEGIN
    EXECUTE p_sql;
  EXCEPTION WHEN OTHERS THEN
    failed := true;
    RAISE NOTICE 'PASS (blocked) %  -> %', p_label, left(SQLERRM, 110);
  END;
  IF NOT failed THEN RAISE EXCEPTION 'TEST FAILED: "%" was NOT blocked', p_label; END IF;
END $$;

CREATE FUNCTION pg_temp.expect_ok(p_label text, p_cond boolean) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  IF p_cond IS NOT TRUE THEN RAISE EXCEPTION 'TEST FAILED: %', p_label; END IF;
  RAISE NOTICE 'PASS %', p_label;
END $$;

CREATE TEMP TABLE t(k text PRIMARY KEY, v uuid);
CREATE FUNCTION pg_temp.id(p_k text) RETURNS uuid LANGUAGE sql AS $$ SELECT v FROM t WHERE k = p_k $$;
CREATE FUNCTION pg_temp.put(p_k text, p_v uuid) RETURNS uuid LANGUAGE sql AS $$ INSERT INTO t VALUES (p_k, p_v) RETURNING v $$;

-- ---------- fixtures ---------------------------------------------------
INSERT INTO users(id,email,full_name,status) VALUES
 (pg_temp.put('u_owner',gen_random_uuid()),'owner@brandx.test','Olivia Owner','active'),
 (pg_temp.put('u_riya', gen_random_uuid()),'riya@brandx.test','Riya Mumbai','active'),
 (pg_temp.put('u_aman', gen_random_uuid()),'aman@brandx.test','Aman Delhi','active'),
 (pg_temp.put('u_fin',  gen_random_uuid()),'fin@brandx.test','Fiona Finance','active'),
 (pg_temp.put('u_bm',   gen_random_uuid()),'bm@brandx.test','Bela Brandmanager','active'),
 (pg_temp.put('u_cr',   gen_random_uuid()),'creator@x.test','Cara Creator','active'),
 (pg_temp.put('u_mgr',  gen_random_uuid()),'mgr@x.test','Max Manager','active'),
 (pg_temp.put('u_staff',gen_random_uuid()),'staff@collabonet.test','Panel Staff','active');

INSERT INTO organizations(id,name,slug,created_by_user_id,owner_user_id) VALUES (pg_temp.put('org',gen_random_uuid()),'Brand X','brand-x',pg_temp.id('u_owner'),pg_temp.id('u_owner'));
INSERT INTO org_settings(org_id) VALUES (pg_temp.id('org'));
INSERT INTO org_branches(id,org_id,name) VALUES (pg_temp.put('b_mum',gen_random_uuid()),pg_temp.id('org'),'Mumbai'),(pg_temp.put('b_del',gen_random_uuid()),pg_temp.id('org'),'Delhi');
INSERT INTO org_members(id,org_id,user_id,status,joined_at) VALUES
 (pg_temp.put('m_owner',gen_random_uuid()),pg_temp.id('org'),pg_temp.id('u_owner'),'active',now()),
 (pg_temp.put('m_riya', gen_random_uuid()),pg_temp.id('org'),pg_temp.id('u_riya'),'active',now()),
 (pg_temp.put('m_aman', gen_random_uuid()),pg_temp.id('org'),pg_temp.id('u_aman'),'active',now()),
 (pg_temp.put('m_fin',  gen_random_uuid()),pg_temp.id('org'),pg_temp.id('u_fin'),'active',now()),
 (pg_temp.put('m_bm',   gen_random_uuid()),pg_temp.id('org'),pg_temp.id('u_bm'),'active',now());
INSERT INTO org_roles(id,org_id,name,scope_rule) VALUES
 (pg_temp.put('r_marketing',gen_random_uuid()),pg_temp.id('org'),'Marketing','branch_only'),
 (pg_temp.put('r_finance',gen_random_uuid()),pg_temp.id('org'),'Finance','either'),
 (pg_temp.put('r_brand_manager',gen_random_uuid()),pg_temp.id('org'),'Brand Manager','organization_only');
INSERT INTO org_role_permissions(role_id,permission_id,scope,limit_kind)
 SELECT pg_temp.id('r_marketing'),id,'own','release' FROM permissions WHERE key='brand.payments.release';
INSERT INTO org_member_roles(org_id,member_id,role_id,branch_id)
 SELECT pg_temp.id('org'), pg_temp.id(x.m), pg_temp.id(x.r), CASE WHEN x.b IS NULL THEN NULL ELSE pg_temp.id(x.b) END
   FROM (VALUES ('m_riya','r_marketing','b_mum'),('m_aman','r_marketing','b_del'),
                ('m_fin','r_finance',NULL),('m_bm','r_brand_manager',NULL)) x(m,r,b);
-- authority: Owner unlimited + flags, Riya small release limit, Finance big limit
INSERT INTO org_member_authority(member_id,org_id,is_authorized_signatory,is_funder,approval_limit,signing_limit,release_limit,spend_limit) VALUES
 (pg_temp.id('m_owner'),pg_temp.id('org'),true,true,NULL,NULL,NULL,NULL),
 (pg_temp.id('m_riya'), pg_temp.id('org'),false,false,50000,0,5000,0),
 (pg_temp.id('m_aman'), pg_temp.id('org'),false,false,50000,0,5000,0),
 (pg_temp.id('m_fin'),  pg_temp.id('org'),false,true,0,0,NULL,0),
 (pg_temp.id('m_bm'),   pg_temp.id('org'),true,true,NULL,20000,NULL,NULL);

INSERT INTO creators(id,owner_user_id,display_name,handle,verification_status) VALUES (pg_temp.put('cr',gen_random_uuid()),pg_temp.id('u_cr'),'Cara','cara','verified');
INSERT INTO creator_payout_accounts(id,creator_id,provider,provider_ref,holder_name,status,is_primary,created_by_user_id)
  VALUES (pg_temp.put('pay',gen_random_uuid()),pg_temp.id('cr'),'stripe','acct_1','Cara','active',true,pg_temp.id('u_cr'));
-- cooling-off is 48h by default; fast-forward for the test
UPDATE creator_payout_accounts SET created_at = now() - interval '3 days', usable_from = now() - interval '1 day' WHERE id = pg_temp.id('pay');

-- ---------- RBAC rules ---------------------------------------------------
SELECT pg_temp.expect_fail('Marketing role cannot be org-wide (branch_only role without branch)',
  format($q$INSERT INTO org_member_roles(org_id,member_id,role_id) VALUES (%L,%L,%L)$q$, pg_temp.id('org'), pg_temp.id('m_fin'), pg_temp.id('r_marketing')));
SELECT pg_temp.expect_fail('The owner membership cannot be suspended',
  format($q$UPDATE org_members SET status='suspended',suspended_at=now() WHERE id=%L$q$, pg_temp.id('m_owner')));
SELECT pg_temp.expect_fail('The owner membership cannot be removed (checked at commit)',
  format($q$DO $x$ BEGIN UPDATE org_members SET status='removed',removed_at=now() WHERE id=%L; SET CONSTRAINTS ALL IMMEDIATE; END $x$$q$, pg_temp.id('m_owner')));
SET CONSTRAINTS ALL DEFERRED;
INSERT INTO creator_roles(id,creator_id,name) VALUES (pg_temp.put('r_operator',gen_random_uuid()),pg_temp.id('cr'),'Operator');
INSERT INTO creator_role_permissions(role_id,permission_id)
 SELECT pg_temp.id('r_operator'),id FROM permissions WHERE key='creator.deliverables.submit';
SELECT pg_temp.expect_fail('Creator-only permission cannot be put in a manager role',
  $q$INSERT INTO creator_role_permissions(role_id,permission_id) SELECT r.id,p.id FROM creator_roles r, permissions p WHERE r.name='Operator' AND p.key='creator.payout.change'$q$);
SELECT pg_temp.expect_fail('Brand permission cannot be put in a creator role',
  $q$INSERT INTO creator_role_permissions(role_id,permission_id) SELECT r.id,p.id FROM creator_roles r, permissions p WHERE r.name='Operator' AND p.key='brand.contracts.sign'$q$);
SELECT pg_temp.expect_fail('Creator cannot be their own manager',
  format($q$INSERT INTO creator_managers(creator_id,manager_user_id,invited_email,status,role_id,invited_by_user_id,accepted_at,verified_at)
     SELECT %L,%L,'x@x.test','active',id,%L,now(),now() FROM creator_roles WHERE name='Operator'$q$, pg_temp.id('cr'), pg_temp.id('u_cr'), pg_temp.id('u_cr')));
INSERT INTO creator_managers(id,creator_id,manager_user_id,invited_email,status,role_id,invited_by_user_id,accepted_at,verified_at,delegated_signing_enabled,delegated_signing_cap,delegated_signing_currency)
  SELECT pg_temp.put('mgr',gen_random_uuid()),pg_temp.id('cr'),pg_temp.id('u_mgr'),'mgr@x.test','active',id,pg_temp.id('u_cr'),now(),now(),false,NULL,NULL
    FROM creator_roles WHERE name='Operator';
SELECT pg_temp.expect_fail('Delegated signing needs a cap',
  format($q$UPDATE creator_managers SET delegated_signing_enabled=true WHERE id=%L$q$, pg_temp.id('mgr')));
SELECT pg_temp.expect_ok('Operator role includes deliverables.submit but not payout.change',
  (SELECT count(*) FROM v_creator_manager_permissions WHERE manager_id=pg_temp.id('mgr') AND permission_key='creator.deliverables.submit')=1
  AND (SELECT count(*) FROM v_creator_manager_permissions WHERE manager_id=pg_temp.id('mgr') AND permission_key='creator.payout.change')=0);
SELECT pg_temp.expect_ok('Marketing release limit comes from the role grant (limit_kind release)',
  EXISTS (SELECT 1 FROM v_org_member_permissions WHERE member_id=pg_temp.id('m_riya') AND permission_key='brand.payments.release' AND limit_kind='release'));
SELECT pg_temp.expect_ok('Marketing has NO sign / hold permission (deny by default)',
  NOT EXISTS (SELECT 1 FROM v_org_member_permissions WHERE member_id=pg_temp.id('m_riya') AND permission_key IN ('brand.contracts.sign','brand.payments.hold')));

-- ---------- brief + outreach: one brand, one voice -----------------------
INSERT INTO briefs(id,org_id,branch_id,owner_member_id,title,description,budget_amount,budget_cap,currency,status,published_at)
  VALUES (pg_temp.put('brief',gen_random_uuid()),pg_temp.id('org'),pg_temp.id('b_mum'),pg_temp.id('m_riya'),'Summer reel','desc',10000,20000,'INR','open',now());

SELECT pg_temp.expect_ok('Riya wins the claim',
  (SELECT granted FROM fn_claim_creator(pg_temp.id('org'),pg_temp.id('cr'),pg_temp.id('m_riya'),pg_temp.id('b_mum'),pg_temp.id('brief'))));
SELECT pg_temp.expect_ok('Aman is refused and told who owns it',
  (SELECT NOT granted AND owner_member_id=pg_temp.id('m_riya') AND owner_branch_id=pg_temp.id('b_mum') FROM fn_claim_creator(pg_temp.id('org'),pg_temp.id('cr'),pg_temp.id('m_aman'),pg_temp.id('b_del'))));
SELECT pg_temp.expect_fail('Raw second claim for the same brand+creator violates the unique lock',
  format($q$INSERT INTO outreach_claims(org_id,creator_id,owner_member_id,state,claim_expires_at) VALUES (%L,%L,%L,'claimed',now()+interval '30 min')$q$, pg_temp.id('org'),pg_temp.id('cr'),pg_temp.id('m_aman')));
SELECT pg_temp.put('claim',(SELECT id FROM outreach_claims WHERE org_id=pg_temp.id('org') AND creator_id=pg_temp.id('cr') AND released_at IS NULL));

SELECT pg_temp.expect_fail('Invite without a claim is impossible',
  format($q$INSERT INTO invitations(org_id,creator_id,target,brief_id,sent_by_member_id,status) VALUES (%L,%L,'brief',%L,%L,'invited')$q$, pg_temp.id('org'),pg_temp.id('cr'),pg_temp.id('brief'),pg_temp.id('m_riya')));
SELECT pg_temp.expect_fail('Aman cannot send using Riya''s claim',
  format($q$INSERT INTO invitations(org_id,creator_id,target,brief_id,claim_id,sent_by_member_id,status) VALUES (%L,%L,'brief',%L,%L,%L,'invited')$q$, pg_temp.id('org'),pg_temp.id('cr'),pg_temp.id('brief'),pg_temp.id('claim'),pg_temp.id('m_aman')));
INSERT INTO invitations(id,org_id,creator_id,target,brief_id,claim_id,sent_by_member_id,status)
  VALUES (pg_temp.put('inv',gen_random_uuid()),pg_temp.id('org'),pg_temp.id('cr'),'brief',pg_temp.id('brief'),pg_temp.id('claim'),pg_temp.id('m_riya'),'invited');
SELECT pg_temp.expect_ok('Claim moved to invited when the invite was sent',
  (SELECT state='invited' FROM outreach_claims WHERE id=pg_temp.id('claim')));
SELECT pg_temp.expect_ok('Discover chip shows owner+branch, never terms',
  (SELECT chip='being_contacted' AND owner_member_id=pg_temp.id('m_riya') FROM v_outreach_chip WHERE org_id=pg_temp.id('org') AND creator_id=pg_temp.id('cr')));

-- chat is locked until acceptance
INSERT INTO chat_threads(id,thread_type,org_id,creator_id) VALUES (pg_temp.put('thread',gen_random_uuid()),'brand_creator',pg_temp.id('org'),pg_temp.id('cr'));
SELECT pg_temp.expect_fail('Chat cannot open before the invite is accepted',
  format($q$INSERT INTO chat_thread_origins(thread_id,origin_type,invitation_id) VALUES (%L,'invitation',%L)$q$, pg_temp.id('thread'), pg_temp.id('inv')));
UPDATE invitations SET status='accepted', responded_by_user_id=pg_temp.id('u_cr') WHERE id=pg_temp.id('inv');
SELECT pg_temp.expect_ok('Claim became engaged on acceptance',(SELECT state='engaged' FROM outreach_claims WHERE id=pg_temp.id('claim')));
INSERT INTO chat_thread_origins(thread_id,origin_type,invitation_id) VALUES (pg_temp.id('thread'),'invitation',pg_temp.id('inv'));
SELECT pg_temp.expect_ok('Chat opened after acceptance',(SELECT count(*)=1 FROM chat_thread_origins WHERE thread_id=pg_temp.id('thread')));
SELECT pg_temp.expect_fail('Illegal invitation transition accepted -> invited',
  format($q$UPDATE invitations SET status='invited' WHERE id=%L$q$, pg_temp.id('inv')));

-- ---------- deal + contract + signing ------------------------------------
INSERT INTO deals(id,org_id,branch_id,creator_id,thread_id,title,source,source_brief_id,source_invitation_id,owner_member_id,currency,created_by_user_id)
  VALUES (pg_temp.put('deal',gen_random_uuid()),pg_temp.id('org'),pg_temp.id('b_mum'),pg_temp.id('cr'),pg_temp.id('thread'),'Summer reel deal','brief',pg_temp.id('brief'),pg_temp.id('inv'),pg_temp.id('m_riya'),'INR',pg_temp.id('u_riya'));
SELECT pg_temp.expect_fail('Deal cannot be active without signature and hold',
  format($q$UPDATE deals SET status='active' WHERE id=%L$q$, pg_temp.id('deal')));
INSERT INTO contract_versions(id,deal_id,creator_id,version_no,authored_by_user_id,authored_by_party,total_amount,currency,payee_payout_account_id,revision_rounds_included)
  VALUES (pg_temp.put('ver',gen_random_uuid()),pg_temp.id('deal'),pg_temp.id('cr'),1,pg_temp.id('u_riya'),'brand',10000,'INR',pg_temp.id('pay'),1);
SELECT pg_temp.expect_fail('Cannot send a contract with no deliverables/milestones',
  format($q$UPDATE contract_versions SET status='sent' WHERE id=%L$q$, pg_temp.id('ver')));
INSERT INTO contract_milestones(id,version_id,position,title,amount) VALUES (pg_temp.put('ms1',gen_random_uuid()),pg_temp.id('ver'),1,'Reel delivered',6000),(pg_temp.put('ms2',gen_random_uuid()),pg_temp.id('ver'),2,'Story delivered',3000);
INSERT INTO contract_deliverables(version_id,position,title,acceptance_criteria,milestone_id) VALUES
 (pg_temp.id('ver'),1,'Reel','30s reel with product in first 5s',pg_temp.id('ms1')),
 (pg_temp.id('ver'),2,'Story','3 frames with link sticker',pg_temp.id('ms2'));
SELECT pg_temp.expect_fail('Milestones that do not add up to the total are refused',
  format($q$UPDATE contract_versions SET status='sent' WHERE id=%L$q$, pg_temp.id('ver')));
UPDATE contract_milestones SET amount=4000 WHERE id=pg_temp.id('ms2');
UPDATE contract_versions SET status='sent' WHERE id=pg_temp.id('ver');
SELECT pg_temp.expect_fail('Sent contract content is locked (new version required)',
  format($q$UPDATE contract_milestones SET amount=1 WHERE id=%L$q$, pg_temp.id('ms1')));
UPDATE contract_versions SET status='accepted' WHERE id=pg_temp.id('ver');
UPDATE deals SET status='pending_signature' WHERE id=pg_temp.id('deal');

-- signatures need a fresh step-up (biometric) proof and the right authority
INSERT INTO auth_factors(id,user_id,factor_type,credential_id,public_key) VALUES (pg_temp.put('bio_cr',gen_random_uuid()),pg_temp.id('u_cr'),'webauthn_biometric','cred-cr','\x01');
INSERT INTO step_up_events(id,user_id,factor_id,purpose,method,succeeded) VALUES (pg_temp.put('su_cr',gen_random_uuid()),pg_temp.id('u_cr'),pg_temp.id('bio_cr'),'contract_signature','biometric',true);
INSERT INTO step_up_events(id,user_id,purpose,method,succeeded) VALUES (pg_temp.put('su_riya',gen_random_uuid()),pg_temp.id('u_riya'),'contract_signature','password',true);
INSERT INTO step_up_events(id,user_id,purpose,method,succeeded) VALUES (pg_temp.put('su_bm',gen_random_uuid()),pg_temp.id('u_bm'),'contract_signature','totp',true);
INSERT INTO step_up_events(id,user_id,purpose,method,succeeded) VALUES (pg_temp.put('su_own',gen_random_uuid()),pg_temp.id('u_owner'),'contract_signature','totp',true);

SELECT pg_temp.expect_fail('Marketing (no Authorized Signatory flag) cannot sign for the brand',
  format($q$INSERT INTO contract_signatures(deal_id,version_id,signer_user_id,party,capacity,org_id,org_member_id,authority_snapshot,content_hash,step_up_event_id,auth_method)
    VALUES (%L,%L,%L,'brand','authorized_signatory',%L,%L,'{}','\x00',%L,'password')$q$, pg_temp.id('deal'),pg_temp.id('ver'),pg_temp.id('u_riya'),pg_temp.id('org'),pg_temp.id('m_riya'),pg_temp.id('su_riya')));
SELECT pg_temp.expect_fail('Signing with someone else''s step-up proof is refused',
  format($q$INSERT INTO contract_signatures(deal_id,version_id,signer_user_id,party,capacity,creator_id,authority_snapshot,content_hash,step_up_event_id,auth_method)
    VALUES (%L,%L,%L,'creator','creator',%L,'{}','\x00',%L,'biometric')$q$, pg_temp.id('deal'),pg_temp.id('ver'),pg_temp.id('u_cr'),pg_temp.id('cr'),pg_temp.id('su_bm')));
INSERT INTO contract_signatures(deal_id,version_id,signer_user_id,party,capacity,creator_id,authority_snapshot,content_hash,step_up_event_id,auth_method)
  VALUES (pg_temp.id('deal'),pg_temp.id('ver'),pg_temp.id('u_cr'),'creator','creator',pg_temp.id('cr'),'{}','\x00',pg_temp.id('su_cr'),'biometric');
SELECT pg_temp.expect_fail('A step-up proof can be used only once',
  format($q$INSERT INTO contract_signatures(deal_id,version_id,signer_user_id,party,capacity,creator_id,authority_snapshot,content_hash,step_up_event_id,auth_method)
    VALUES (%L,%L,%L,'creator','creator',%L,'{}','\x00',%L,'biometric')$q$, pg_temp.id('deal'),pg_temp.id('ver'),pg_temp.id('u_cr'),pg_temp.id('cr'),pg_temp.id('su_cr')));
SELECT pg_temp.expect_fail('Cannot mark signed with only the creator signature',
  format($q$UPDATE contract_versions SET status='signed' WHERE id=%L$q$, pg_temp.id('ver')));
-- Brand Manager: signatory, signing limit 20000 >= 10000, so one signature is enough
INSERT INTO contract_signatures(deal_id,version_id,signer_user_id,party,capacity,org_id,org_member_id,authority_snapshot,content_hash,step_up_event_id,auth_method)
  VALUES (pg_temp.id('deal'),pg_temp.id('ver'),pg_temp.id('u_bm'),'brand','authorized_signatory',pg_temp.id('org'),pg_temp.id('m_bm'),'{}','\x00',pg_temp.id('su_bm'),'totp');
SELECT pg_temp.expect_ok('Authority snapshot recorded at signing time (X3)',
  (SELECT (authority_snapshot->>'signing_limit')::numeric = 20000 FROM contract_signatures WHERE capacity='authorized_signatory' AND version_id=pg_temp.id('ver')));
UPDATE contract_versions SET status='signed' WHERE id=pg_temp.id('ver');
SELECT pg_temp.expect_fail('Signed signature rows are immutable',
  $q$UPDATE contract_signatures SET capacity='second_signatory'$q$);
SELECT pg_temp.expect_fail('Signed contract version is immutable',
  format($q$UPDATE contract_versions SET total_amount=1 WHERE id=%L$q$, pg_temp.id('ver')));
SELECT pg_temp.expect_fail('Signed contract content cannot be edited',
  format($q$UPDATE contract_deliverables SET title='x' WHERE version_id=%L$q$, pg_temp.id('ver')));
UPDATE deals SET signed_version_id=pg_temp.id('ver'), current_version_id=pg_temp.id('ver'), status='pending_funding' WHERE id=pg_temp.id('deal');
SELECT pg_temp.expect_ok('Deal copied total + payee from the signed version',
  (SELECT total_amount=10000 AND payee_payout_account_id=pg_temp.id('pay') FROM deals WHERE id=pg_temp.id('deal')));
SELECT pg_temp.expect_ok('Live milestones and deliverables were created at signing',
  (SELECT count(*)=2 FROM milestones WHERE deal_id=pg_temp.id('deal')) AND (SELECT count(*)=2 FROM deliverables WHERE deal_id=pg_temp.id('deal')));
SELECT pg_temp.expect_fail('Payee of a signed deal cannot be redirected',
  format($q$UPDATE deals SET payee_payout_account_id=NULL WHERE id=%L$q$, pg_temp.id('deal')));
SELECT pg_temp.expect_fail('Active still needs a protected hold',
  format($q$UPDATE deals SET status='active' WHERE id=%L$q$, pg_temp.id('deal')));

-- ---------- funding + execution + release rules -------------------------
SELECT pg_temp.expect_fail('Hold larger than the contract total is refused',
  format($q$INSERT INTO payment_holds(deal_id,amount,currency,funder_member_id) VALUES (%L,10001,'INR',%L)$q$, pg_temp.id('deal'), pg_temp.id('m_fin')));
INSERT INTO payment_holds(id,deal_id,amount,currency,status,funder_member_id,authorized_at) VALUES (pg_temp.put('hold',gen_random_uuid()),pg_temp.id('deal'),10000,'INR','held',pg_temp.id('m_fin'),now());
INSERT INTO payment_ledger(deal_id,hold_id,entry_type,direction,amount,currency) VALUES (pg_temp.id('deal'),pg_temp.id('hold'),'hold_authorized','in',10000,'INR');
UPDATE deals SET funding_status='pending_authorization' WHERE id=pg_temp.id('deal');
UPDATE deals SET funding_status='held' WHERE id=pg_temp.id('deal');
UPDATE deals SET status='active' WHERE id=pg_temp.id('deal');
SELECT pg_temp.expect_ok('Deal active only after signature + hold',(SELECT status='active' AND activated_at IS NOT NULL FROM deals WHERE id=pg_temp.id('deal')));

SELECT pg_temp.expect_fail('Release before approval is blocked (money follows proof)',
  format($q$INSERT INTO payment_releases(deal_id,hold_id,milestone_id,deliverable_id,amount,currency,requested_by_member_id,approved_deliverable_by_member_id,payee_payout_account_id)
    SELECT %L,%L,d.milestone_id,d.id,6000,'INR',%L,%L,%L FROM deliverables d WHERE d.deal_id=%L AND d.position=1$q$,
    pg_temp.id('deal'),pg_temp.id('hold'),pg_temp.id('m_riya'),pg_temp.id('m_riya'),pg_temp.id('pay'),pg_temp.id('deal')));

-- deliverable 1: submit -> review -> approve
UPDATE deliverables SET status='in_progress' WHERE deal_id=pg_temp.id('deal') AND position=1;
SELECT pg_temp.put('del1',(SELECT id FROM deliverables WHERE deal_id=pg_temp.id('deal') AND position=1));
INSERT INTO deliverable_submissions(id,deliverable_id,submission_no,submitted_by_user_id,submitted_via_manager_id,link_url) VALUES (pg_temp.put('sub1',gen_random_uuid()),pg_temp.id('del1'),1,pg_temp.id('u_mgr'),pg_temp.id('mgr'),'https://x/reel');
UPDATE deliverables SET status='submitted' WHERE id=pg_temp.id('del1');
UPDATE deliverables SET status='under_review' WHERE id=pg_temp.id('del1');
UPDATE deliverables SET status='changes_requested' WHERE id=pg_temp.id('del1');
SELECT pg_temp.expect_ok('Revision counter incremented by the DB',(SELECT revisions_used=1 FROM deliverables WHERE id=pg_temp.id('del1')));
UPDATE deliverables SET status='in_progress' WHERE id=pg_temp.id('del1');
UPDATE deliverables SET status='submitted' WHERE id=pg_temp.id('del1');
UPDATE deliverables SET status='under_review' WHERE id=pg_temp.id('del1');
SELECT pg_temp.expect_fail('Revision rounds used up: a 2nd change request is refused (go to dispute)',
  format($q$UPDATE deliverables SET status='changes_requested' WHERE id=%L$q$, pg_temp.id('del1')));
SELECT pg_temp.expect_fail('Cannot skip review: not_started -> approved is illegal',
  format($q$UPDATE deliverables SET status='approved' WHERE deal_id=%L AND position=2$q$, pg_temp.id('deal')));
UPDATE deliverables SET status='approved', approved_by_member_id=pg_temp.id('m_riya') WHERE id=pg_temp.id('del1');

SELECT pg_temp.expect_fail('Releaser must equal the recorded approver snapshot / be a real approver',
  format($q$INSERT INTO payment_releases(deal_id,hold_id,milestone_id,deliverable_id,amount,currency,requested_by_member_id,approved_deliverable_by_member_id,payee_payout_account_id)
    SELECT %L,%L,d.milestone_id,d.id,6000,'INR',%L,%L,%L FROM deliverables d WHERE d.id=%L$q$,
    pg_temp.id('deal'),pg_temp.id('hold'),pg_temp.id('m_riya'),pg_temp.id('m_aman'),pg_temp.id('pay'),pg_temp.id('del1')));
-- Riya's release limit is 5000 and the milestone is 6000 => second approver required automatically
INSERT INTO payment_releases(id,deal_id,hold_id,milestone_id,deliverable_id,amount,currency,requested_by_member_id,approved_deliverable_by_member_id,payee_payout_account_id)
  SELECT pg_temp.put('rel1',gen_random_uuid()),pg_temp.id('deal'),pg_temp.id('hold'),d.milestone_id,d.id,6000,'INR',pg_temp.id('m_riya'),pg_temp.id('m_riya'),pg_temp.id('pay') FROM deliverables d WHERE d.id=pg_temp.id('del1');
SELECT pg_temp.expect_ok('Release above the limit auto-flags second approval',
  (SELECT requires_second_approval AND release_limit_snapshot=5000 FROM payment_releases WHERE id=pg_temp.id('rel1')));
SELECT pg_temp.expect_fail('Approver (Riya) cannot be the second approver of her own release',
  format($q$UPDATE payment_releases SET status='approved', second_approver_member_id=%L WHERE id=%L$q$, pg_temp.id('m_riya'), pg_temp.id('rel1')));
SELECT pg_temp.expect_fail('Cannot mark approved/paid without a second approver',
  format($q$UPDATE payment_releases SET status='approved' WHERE id=%L$q$, pg_temp.id('rel1')));
UPDATE payment_releases SET status='approved', second_approver_member_id=pg_temp.id('m_fin') WHERE id=pg_temp.id('rel1');
SELECT pg_temp.expect_fail('Release amount is immutable',
  format($q$UPDATE payment_releases SET amount=7000 WHERE id=%L$q$, pg_temp.id('rel1')));
SELECT pg_temp.expect_fail('Payee of an existing release cannot be changed',
  format($q$UPDATE payment_releases SET payee_payout_account_id=gen_random_uuid() WHERE id=%L$q$, pg_temp.id('rel1')));
SELECT pg_temp.expect_ok('Releases are bound to the contract payee by composite FK (deal_id, payee) -> deals(id, payee)',
  EXISTS (SELECT 1 FROM pg_constraint c WHERE c.contype='f' AND c.conrelid='payment_releases'::regclass AND c.confrelid='deals'::regclass
            AND (SELECT array_agg(a.attname::text ORDER BY a.attname) FROM pg_attribute a WHERE a.attrelid=c.conrelid AND a.attnum = ANY(c.conkey)) = ARRAY['deal_id','payee_payout_account_id']));

-- ---------- dispute -------------------------------------------------------
SELECT pg_temp.expect_fail('Dispute for exhausted rounds needs rounds actually used (deliverable 2 untouched)',
  format($q$INSERT INTO disputes(deal_id,org_id,creator_id,deliverable_id,reason,raised_by_party,requested_by_user_id)
    SELECT %L,%L,%L,d.id,'revision_rounds_exhausted','brand',%L FROM deliverables d WHERE d.deal_id=%L AND d.position=2$q$,
    pg_temp.id('deal'),pg_temp.id('org'),pg_temp.id('cr'),pg_temp.id('u_riya'),pg_temp.id('deal')));
INSERT INTO disputes(id,deal_id,org_id,creator_id,reason,raised_by_party,requested_by_user_id)
  VALUES (pg_temp.put('disp',gen_random_uuid()),pg_temp.id('deal'),pg_temp.id('org'),pg_temp.id('cr'),'unresponsive','brand',pg_temp.id('u_riya'));
SELECT pg_temp.expect_fail('Second open dispute on the same deal is refused',
  format($q$INSERT INTO disputes(deal_id,org_id,creator_id,reason,raised_by_party,requested_by_user_id) VALUES (%L,%L,%L,'unresponsive','brand',%L)$q$,
    pg_temp.id('deal'),pg_temp.id('org'),pg_temp.id('cr'),pg_temp.id('u_riya')));
SELECT pg_temp.expect_fail('Cannot jump pending_confirmation -> resolved',
  format($q$UPDATE disputes SET status='resolved' WHERE id=%L$q$, pg_temp.id('disp')));
UPDATE disputes SET status='evidence_open', confirmed_by_user_id=pg_temp.id('u_bm'), confirmed_at=now(), evidence_opens_at=now(), evidence_closes_at=now()+interval '3 days' WHERE id=pg_temp.id('disp');
SELECT pg_temp.expect_ok('Confirming the dispute froze deal and funds',
  (SELECT status='disputed' AND funding_status='frozen' AND status_before_dispute='active' FROM deals WHERE id=pg_temp.id('deal'))
  AND (SELECT status='frozen' FROM payment_holds WHERE id=pg_temp.id('hold')));
SELECT pg_temp.expect_fail('Ordinary milestone release is blocked while frozen',
  format($q$INSERT INTO payment_releases(deal_id,hold_id,milestone_id,deliverable_id,amount,currency,requested_by_member_id,approved_deliverable_by_member_id,payee_payout_account_id)
    SELECT %L,%L,d.milestone_id,d.id,100,'INR',%L,%L,%L FROM deliverables d WHERE d.id=%L$q$,
    pg_temp.id('deal'),pg_temp.id('hold'),pg_temp.id('m_riya'),pg_temp.id('m_riya'),pg_temp.id('pay'),pg_temp.id('del1')));
INSERT INTO platform_staff(user_id,staff_role) VALUES (pg_temp.id('u_staff'),'panel_reviewer');
INSERT INTO dispute_panel_members(dispute_id,staff_user_id) VALUES (pg_temp.id('disp'),pg_temp.id('u_staff'));
SELECT pg_temp.expect_fail('Split vote needs a share',
  format($q$UPDATE dispute_panel_members SET vote='split', voted_at=now() WHERE dispute_id=%L$q$, pg_temp.id('disp')));

-- ---------- reviews: reveal together ----------------------------------------
UPDATE disputes SET status='ai_review' WHERE id=pg_temp.id('disp');
INSERT INTO review_cycles(id,deal_id,creator_id,org_id,closes_at) VALUES (pg_temp.put('cyc',gen_random_uuid()),pg_temp.id('deal'),pg_temp.id('cr'),pg_temp.id('org'),now()+interval '14 days');
INSERT INTO reviews(cycle_id,creator_id,org_id,direction,author_user_id,author_member_id,overall_rating,body,status,submitted_at)
  VALUES (pg_temp.id('cyc'),pg_temp.id('cr'),pg_temp.id('org'),'brand_to_creator',pg_temp.id('u_riya'),pg_temp.id('m_riya'),5,'great','submitted',now());
SELECT pg_temp.expect_ok('One submitted review is NOT visible yet',(SELECT count(*)=0 FROM v_public_reviews));
INSERT INTO reviews(cycle_id,creator_id,org_id,direction,author_user_id,overall_rating,body,status,submitted_at)
  VALUES (pg_temp.id('cyc'),pg_temp.id('cr'),pg_temp.id('org'),'creator_to_brand',pg_temp.id('u_cr'),4,'ok','submitted',now());
SELECT fn_reveal_due_reviews();
SELECT pg_temp.expect_ok('Both in -> revealed together',(SELECT count(*)=2 FROM v_public_reviews));

-- ---------- audit log is append-only ------------------------------------------
INSERT INTO audit_log(actor_user_id,actor_capacity,action,entity_type) VALUES (pg_temp.id('u_riya'),'brand_member','test.event','test');
SELECT pg_temp.expect_fail('Audit log cannot be updated',$q$UPDATE audit_log SET action='x'$q$);
SELECT pg_temp.expect_fail('Audit log cannot be deleted',$q$DELETE FROM audit_log$q$);
SELECT pg_temp.expect_fail('Ledger cannot be edited',$q$UPDATE payment_ledger SET amount=1$q$);
SELECT pg_temp.expect_fail('Manager-on-behalf audit rows must name the manager',
  format($q$INSERT INTO audit_log(actor_user_id,actor_capacity,action,entity_type) VALUES (%L,'manager_on_behalf','x','y')$q$, pg_temp.id('u_mgr')));

-- ---------- events: capacity, verification, invite-only gate -----------------
INSERT INTO users(id,email,full_name,status) VALUES
 (pg_temp.put('u_c2',gen_random_uuid()),'c2@x.test','C2','active'),(pg_temp.put('u_c3',gen_random_uuid()),'c3@x.test','C3','active'),(pg_temp.put('u_c4',gen_random_uuid()),'c4@x.test','C4','active');
INSERT INTO creators(id,owner_user_id,display_name,handle,verification_status) VALUES
 (pg_temp.put('c2',gen_random_uuid()),pg_temp.id('u_c2'),'C2','c2','verified'),
 (pg_temp.put('c3',gen_random_uuid()),pg_temp.id('u_c3'),'C3','c3','not_started'),
 (pg_temp.put('c4',gen_random_uuid()),pg_temp.id('u_c4'),'C4','c4','verified');
INSERT INTO events(id,org_id,branch_id,owner_member_id,mode,title,starts_at,ends_at,capacity,status,published_at)
  VALUES (pg_temp.put('ev',gen_random_uuid()),pg_temp.id('org'),pg_temp.id('b_mum'),pg_temp.id('m_riya'),'walk_in','Launch party',now()+interval '10 days',now()+interval '10 days 3 hours',1,'published',now());
INSERT INTO events(id,org_id,branch_id,owner_member_id,mode,title,starts_at,ends_at,capacity,status,published_at)
  VALUES (pg_temp.put('ev_inv',gen_random_uuid()),pg_temp.id('org'),pg_temp.id('b_mum'),pg_temp.id('m_riya'),'invite_only','VIP dinner',now()+interval '12 days',now()+interval '12 days 3 hours',5,'published',now());
SELECT pg_temp.expect_fail('Unverified creator cannot join a verified-only walk-in event',
  format($q$INSERT INTO event_registrations(org_id,event_id,creator_id,status,joined_by_user_id) VALUES (%L,%L,%L,'confirmed',%L)$q$, pg_temp.id('org'),pg_temp.id('ev'),pg_temp.id('c3'),pg_temp.id('u_c3')));
INSERT INTO event_registrations(id,org_id,event_id,creator_id,status,joined_by_user_id) VALUES (pg_temp.put('reg2',gen_random_uuid()),pg_temp.id('org'),pg_temp.id('ev'),pg_temp.id('c2'),'confirmed',pg_temp.id('u_c2'));
SELECT pg_temp.expect_ok('Event flips to full when capacity is reached',(SELECT status='full' FROM events WHERE id=pg_temp.id('ev')));
SELECT pg_temp.expect_fail('Joining a full event is refused',
  format($q$INSERT INTO event_registrations(org_id,event_id,creator_id,status,joined_by_user_id) VALUES (%L,%L,%L,'confirmed',%L)$q$, pg_temp.id('org'),pg_temp.id('ev'),pg_temp.id('c4'),pg_temp.id('u_c4')));
UPDATE event_registrations SET status='cancelled' WHERE id=pg_temp.id('reg2');
SELECT pg_temp.expect_ok('A freed spot reopens the event (full -> published)',(SELECT status='published' FROM events WHERE id=pg_temp.id('ev')));
SELECT pg_temp.expect_fail('Invite-only event refuses a registration without an accepted invitation',
  format($q$INSERT INTO event_registrations(org_id,event_id,creator_id,status,joined_by_user_id) VALUES (%L,%L,%L,'confirmed',%L)$q$, pg_temp.id('org'),pg_temp.id('ev_inv'),pg_temp.id('c4'),pg_temp.id('u_c4')));

-- ---------- decline cooldown + inbound application never blocked -------------
SELECT pg_temp.expect_ok('Aman claims c2 (free)',(SELECT granted FROM fn_claim_creator(pg_temp.id('org'),pg_temp.id('c2'),pg_temp.id('m_aman'),pg_temp.id('b_del'),pg_temp.id('brief'))));
SELECT pg_temp.put('claim2',(SELECT id FROM outreach_claims WHERE org_id=pg_temp.id('org') AND creator_id=pg_temp.id('c2') AND released_at IS NULL));
INSERT INTO invitations(id,org_id,creator_id,target,brief_id,claim_id,sent_by_member_id,status)
  VALUES (pg_temp.put('inv2',gen_random_uuid()),pg_temp.id('org'),pg_temp.id('c2'),'brief',pg_temp.id('brief'),pg_temp.id('claim2'),pg_temp.id('m_aman'),'invited');
UPDATE invitations SET status='declined', responded_by_user_id=pg_temp.id('u_c2') WHERE id=pg_temp.id('inv2');
SELECT pg_temp.expect_ok('Decline -> claim released and 30 day cooldown created for the brand',
  (SELECT released_at IS NOT NULL AND release_reason='invite_rejected' FROM outreach_claims WHERE id=pg_temp.id('claim2'))
  AND (SELECT until > now() + interval '29 days' FROM outreach_cooldowns WHERE org_id=pg_temp.id('org') AND creator_id=pg_temp.id('c2') AND brief_id=pg_temp.id('brief')));
SELECT pg_temp.expect_ok('Chip shows cooling down',(SELECT chip='cooling_down' FROM v_outreach_chip WHERE org_id=pg_temp.id('org') AND creator_id=pg_temp.id('c2')));
SELECT pg_temp.expect_ok('Riya can now claim c2, but...',(SELECT granted FROM fn_claim_creator(pg_temp.id('org'),pg_temp.id('c2'),pg_temp.id('m_riya'),pg_temp.id('b_mum'))));
SELECT pg_temp.put('claim3',(SELECT id FROM outreach_claims WHERE org_id=pg_temp.id('org') AND creator_id=pg_temp.id('c2') AND released_at IS NULL));
SELECT pg_temp.expect_fail('...the whole brand cannot re-invite c2 to the same brief during cooldown',
  format($q$INSERT INTO invitations(org_id,creator_id,target,brief_id,claim_id,sent_by_member_id,status) VALUES (%L,%L,'brief',%L,%L,%L,'invited')$q$,
    pg_temp.id('org'),pg_temp.id('c2'),pg_temp.id('brief'),pg_temp.id('claim3'),pg_temp.id('m_riya')));
INSERT INTO applications(id,org_id,brief_id,creator_id,submitted_by_user_id,pitch) VALUES (pg_temp.put('app2',gen_random_uuid()),pg_temp.id('org'),pg_temp.id('brief'),pg_temp.id('c2'),pg_temp.id('u_c2'),'Pick me');
SELECT pg_temp.expect_ok('The creator can still apply during the cooldown',(SELECT status='applied' FROM applications WHERE id=pg_temp.id('app2')));

-- closing a brief rejects open applications
UPDATE briefs SET status='closed', closed_at=now(), closed_by_member_id=pg_temp.id('m_riya') WHERE id=pg_temp.id('brief');
SELECT pg_temp.expect_ok('Closing the brief rejected the open application',(SELECT status='rejected' FROM applications WHERE id=pg_temp.id('app2')));
SELECT pg_temp.expect_fail('Cannot apply to a closed brief',
  format($q$INSERT INTO applications(org_id,brief_id,creator_id,submitted_by_user_id,pitch) VALUES (%L,%L,%L,%L,'late')$q$, pg_temp.id('org'),pg_temp.id('brief'),pg_temp.id('c4'),pg_temp.id('u_c4')));


\echo ALL RULE TESTS PASSED
ROLLBACK;
