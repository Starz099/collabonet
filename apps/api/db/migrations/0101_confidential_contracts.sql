-- Confidential contracts: money sums must not include deals whose contract details the viewer may not see.
-- The API passes those deal ids (modules/workspace/contract_access.hidden_deal_ids) as p_hidden_deals; the two
-- money metrics skip them. Everything else in the function is unchanged from 0020.

DROP FUNCTION fn_dashboard_metric(uuid, text, uuid, uuid, boolean, uuid[]);

CREATE FUNCTION fn_dashboard_metric(p_org uuid, p_metric text, p_user uuid, p_member uuid, p_own boolean,
                                    p_branches uuid[],
                                    p_hidden_deals uuid[] DEFAULT '{}') RETURNS numeric LANGUAGE plpgsql STABLE AS $$
DECLARE v numeric; cur currency_code;
BEGIN
  SELECT base_currency INTO cur FROM organizations WHERE id = p_org;
  CASE p_metric
  WHEN 'unread_notifications' THEN
    SELECT count(*) INTO v FROM notifications WHERE recipient_user_id = p_user AND org_id = p_org AND read_at IS NULL;
  WHEN 'deliverables_to_review' THEN
    SELECT count(*) INTO v FROM deliverables x JOIN deals d ON d.id = x.deal_id
      WHERE d.org_id = p_org AND x.status IN ('submitted','under_review')
        AND (NOT p_own OR d.owner_member_id = p_member OR d.backup_owner_member_id = p_member)
        AND (p_branches IS NULL OR d.branch_id = ANY(p_branches));
  WHEN 'approvals_waiting' THEN
    SELECT count(*) INTO v FROM approval_requests a WHERE a.org_id = p_org AND a.status = 'pending'
      AND a.requested_by_member_id <> p_member
      AND (p_branches IS NULL OR a.branch_id IS NULL OR a.branch_id = ANY(p_branches));
  WHEN 'open_briefs' THEN
    SELECT count(*) INTO v FROM briefs b WHERE b.org_id = p_org AND b.status = 'open'
      AND (NOT p_own OR b.owner_member_id = p_member) AND (p_branches IS NULL OR b.branch_id = ANY(p_branches));
  WHEN 'applicants_waiting' THEN
    SELECT count(*) INTO v FROM applications a JOIN briefs b ON b.id = a.brief_id AND b.org_id = a.org_id
      WHERE a.org_id = p_org AND a.status = 'applied'
        AND (NOT p_own OR b.owner_member_id = p_member) AND (p_branches IS NULL OR b.branch_id = ANY(p_branches));
  WHEN 'invites_pending' THEN
    SELECT count(*) INTO v FROM invitations i JOIN org_members m ON m.id = i.sent_by_member_id
      WHERE i.org_id = p_org AND i.status = 'invited'
        AND (NOT p_own OR i.sent_by_member_id = p_member) AND (p_branches IS NULL OR m.home_branch_id = ANY(p_branches));
  WHEN 'live_deals' THEN
    SELECT count(*) INTO v FROM deals d WHERE d.org_id = p_org
      AND d.status IN ('negotiating','pending_signature','pending_funding','active','disputed')
      AND (NOT p_own OR d.owner_member_id = p_member OR d.backup_owner_member_id = p_member)
      AND (p_branches IS NULL OR d.branch_id = ANY(p_branches));
  WHEN 'funds_held' THEN
    SELECT COALESCE(sum(CASE l.direction WHEN 'in' THEN l.amount ELSE -l.amount END), 0) INTO v
      FROM payment_ledger l JOIN deals d ON d.id = l.deal_id
      WHERE d.org_id = p_org AND l.currency = cur AND (p_branches IS NULL OR d.branch_id = ANY(p_branches))
        AND NOT d.id = ANY(p_hidden_deals);
  WHEN 'funds_released' THEN
    SELECT COALESCE(sum(l.amount), 0) INTO v FROM payment_ledger l JOIN deals d ON d.id = l.deal_id
      WHERE d.org_id = p_org AND l.currency = cur AND l.entry_type = 'release'
        AND (p_branches IS NULL OR d.branch_id = ANY(p_branches)) AND NOT d.id = ANY(p_hidden_deals);
  WHEN 'active_members' THEN
    SELECT count(*) INTO v FROM org_members m WHERE m.org_id = p_org AND m.status = 'active'
      AND (p_branches IS NULL OR m.home_branch_id = ANY(p_branches));
  WHEN 'invited_members' THEN
    SELECT count(*) INTO v FROM org_members m WHERE m.org_id = p_org AND m.status = 'invited'
      AND (p_branches IS NULL OR m.home_branch_id = ANY(p_branches));
  WHEN 'actions_last_7_days' THEN
    SELECT count(*) INTO v FROM audit_log a WHERE a.on_behalf_of_org_id = p_org AND a.occurred_at > now() - interval '7 days'
      AND (p_branches IS NULL OR a.actor_user_id IN
           (SELECT m.user_id FROM org_members m WHERE m.org_id = p_org AND m.home_branch_id = ANY(p_branches)));
  ELSE v := NULL;
  END CASE;
  RETURN v;
END $$;
