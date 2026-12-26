-- Company centre: settings, dashboard widgets, setup checklist, audit categories, close blockers.
-- Definitions are reference data (like genres): the API reads them, nothing is listed in code.
-- Permission keys named here are checked by the API on every request (modules/company).

-- ------------------------------------------------------------------------------------ settings
CREATE TABLE company_setting_definitions (
  key             text PRIMARY KEY,
  group_key       text NOT NULL,
  label           text NOT NULL,
  description     text,
  kind            text NOT NULL CHECK (kind IN ('text','int','bool','choice','timezone')),
  options         jsonb,                       -- choice: [{"value":"en-IN","label":"English (India)"}]
  min_value       integer,
  max_value       integer,
  default_value   jsonb NOT NULL,
  edit_permission text NOT NULL REFERENCES permissions(key),
  requires_step_up boolean NOT NULL DEFAULT false,
  sort_order      integer NOT NULL DEFAULT 0,
  CHECK (kind <> 'choice' OR options IS NOT NULL)
);
CREATE TABLE company_setting_groups (
  key             text PRIMARY KEY,
  label           text NOT NULL,
  description     text,
  view_permission text NOT NULL REFERENCES permissions(key),
  sort_order      integer NOT NULL DEFAULT 0
);
ALTER TABLE company_setting_definitions
  ADD CONSTRAINT company_setting_group_fk FOREIGN KEY (group_key) REFERENCES company_setting_groups(key);

CREATE TABLE company_setting_values (
  org_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  key         text NOT NULL REFERENCES company_setting_definitions(key),
  value       jsonb NOT NULL,
  updated_by_user_id uuid REFERENCES users(id),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (org_id, key)
);

INSERT INTO company_setting_groups(key, label, description, view_permission, sort_order) VALUES
  ('general',   'General',   'How dates, money and language appear for your team.', 'org.settings.general.view', 1),
  ('retention', 'Data retention', 'How long records are kept and how often the log may be exported.', 'org.settings.general.view', 2);

INSERT INTO company_setting_definitions(key, group_key, label, description, kind, options, min_value, max_value,
                                        default_value, edit_permission, requires_step_up, sort_order) VALUES
  ('timezone', 'general', 'Company time zone', 'Used for reports and deadlines shown to the team.', 'timezone', NULL, NULL, NULL,
   '"UTC"', 'org.settings.general.edit', false, 1),
  ('currency_display', 'general', 'Show money as', 'Display only. Contracts keep their own currency.', 'choice',
   '[{"value":"symbol","label":"Symbol (₹ 1,000)"},{"value":"code","label":"Code (INR 1,000)"}]', NULL, NULL,
   '"symbol"', 'org.settings.general.edit', false, 2),
  ('locale', 'general', 'Language and number format', NULL, 'choice',
   '[{"value":"en-IN","label":"English (India)"},{"value":"en-US","label":"English (US)"},{"value":"en-GB","label":"English (UK)"}]',
   NULL, NULL, '"en-IN"', 'org.settings.general.edit', false, 3),
  ('single_location', 'general', 'We work from one location', 'Marks the "add branches" setup step as done.', 'bool', NULL, NULL, NULL,
   'false', 'org.settings.general.edit', false, 4),
  ('audit_retention_months', 'retention', 'Keep the audit log for (months)', 'Entries older than this may be archived.', 'int', NULL, 12, 120,
   '36', 'org.settings.retention.edit', true, 1),
  ('chat_retention_months', 'retention', 'Keep chat history for (months)', '0 keeps it for as long as the company exists.', 'int', NULL, 0, 120,
   '0', 'org.settings.retention.edit', true, 2),
  ('export_link_days', 'retention', 'Keep generated exports for (days)', NULL, 'int', NULL, 1, 30,
   '7', 'org.settings.retention.edit', true, 3),
  ('audit_export_daily_limit', 'retention', 'Audit log exports allowed per day', 'Every export is logged.', 'int', NULL, 0, 20,
   '3', 'org.settings.retention.edit', true, 4),
  ('audit_export_max_rows', 'retention', 'Rows in one audit export', NULL, 'int', NULL, 100, 50000,
   '10000', 'org.settings.retention.edit', true, 5);

-- --------------------------------------------------------------------------- audit categories
-- The longest matching prefix decides the category. Anything unmatched is "activity".
CREATE TABLE audit_categories (
  key             text PRIMARY KEY,
  label           text NOT NULL,
  view_permission text NOT NULL REFERENCES permissions(key),
  sort_order      integer NOT NULL
);
INSERT INTO audit_categories(key, label, view_permission, sort_order) VALUES
  ('activity', 'Activity',  'org.audit.activity.view', 1),
  ('money',    'Payments',  'org.audit.money.view', 2),
  ('security', 'Security and access', 'org.audit.security.view', 3);

CREATE TABLE audit_action_prefixes (
  prefix       text PRIMARY KEY,
  category_key text NOT NULL REFERENCES audit_categories(key)
);
INSERT INTO audit_action_prefixes(prefix, category_key) VALUES
  ('payment.', 'money'), ('payout.', 'money'), ('release.', 'money'), ('refund.', 'money'), ('budget.', 'money'),
  ('member.', 'security'), ('role.', 'security'), ('access.', 'security'), ('manager.', 'security'),
  ('creator_role.', 'security'), ('login.', 'security'), ('password.', 'security'), ('org.', 'security'),
  ('audit.', 'security'), ('settings.', 'security'), ('step_up.', 'security');

-- A grant that carries one of these conditions shows the named category instead of its own
-- (Finance holds org.audit.activity.view with "payments_only": it sees payment entries).
CREATE TABLE audit_condition_limits (
  condition_key text PRIMARY KEY REFERENCES permission_conditions(key),
  category_key  text NOT NULL REFERENCES audit_categories(key)
);
INSERT INTO audit_condition_limits(condition_key, category_key) VALUES ('payments_only', 'money');

CREATE FUNCTION fn_audit_category(p_action text) RETURNS text LANGUAGE sql STABLE AS $$
  SELECT COALESCE((SELECT category_key FROM audit_action_prefixes WHERE p_action LIKE prefix || '%'
                   ORDER BY length(prefix) DESC LIMIT 1), 'activity')
$$;

-- ----------------------------------------------------------------------------- dashboard
CREATE TABLE dashboard_widgets (
  key             text PRIMARY KEY,
  label           text NOT NULL,
  description     text,
  permission_key  text NOT NULL REFERENCES permissions(key),
  org_kinds       text[] NOT NULL DEFAULT '{brand,agency}',
  link            text,
  sort_order      integer NOT NULL
);
CREATE TABLE dashboard_widget_metrics (
  widget_key      text NOT NULL REFERENCES dashboard_widgets(key) ON DELETE CASCADE,
  metric_key      text NOT NULL,
  label           text NOT NULL,
  format          text NOT NULL DEFAULT 'number' CHECK (format IN ('number','currency')),
  permission_key  text REFERENCES permissions(key),     -- extra key some metrics need (for example amounts)
  link            text,
  sort_order      integer NOT NULL,
  PRIMARY KEY (widget_key, metric_key)
);

INSERT INTO dashboard_widgets(key, label, description, permission_key, org_kinds, link, sort_order) VALUES
  ('tasks',    'My pending actions', 'Things waiting for you.', 'org.dashboard.tasks.view', '{brand,agency}', NULL, 1),
  ('pipeline', 'Pipeline', 'Briefs, invites and deals in your view.', 'org.dashboard.pipeline.view', '{brand}', '/brand/deals', 2),
  ('money',    'Money', 'Protected funds in your view.', 'org.dashboard.money.view', '{brand}', NULL, 3),
  ('team',     'Team', 'People and recent activity.', 'org.dashboard.team.view', '{brand,agency}', '/brand/team', 4);

INSERT INTO dashboard_widget_metrics(widget_key, metric_key, label, format, permission_key, link, sort_order) VALUES
  ('tasks', 'unread_notifications', 'Unread notifications', 'number', NULL, NULL, 1),
  ('tasks', 'deliverables_to_review', 'Deliverables to review', 'number', 'org.deliverables.list.view', '/brand/deals', 2),
  ('tasks', 'approvals_waiting', 'Approvals waiting', 'number', 'org.approvals.queue.view', '/brand/approvals', 3),
  ('pipeline', 'open_briefs', 'Open briefs', 'number', 'org.briefs.list.view', '/brand/briefs', 1),
  ('pipeline', 'applicants_waiting', 'Applicants to review', 'number', 'org.briefs.applicants.view', '/brand/briefs', 2),
  ('pipeline', 'invites_pending', 'Invites awaiting an answer', 'number', 'org.briefs.invitees.view', NULL, 3),
  ('pipeline', 'live_deals', 'Deals in progress', 'number', 'org.deals.list.view', '/brand/deals', 4),
  ('money', 'funds_held', 'Held for creators', 'currency', 'org.payments.summary.view', NULL, 1),
  ('money', 'funds_released', 'Released so far', 'currency', 'org.payments.summary.view', NULL, 2),
  ('team', 'active_members', 'Active members', 'number', 'org.team.members.view', '/brand/team', 1),
  ('team', 'invited_members', 'Invited, not joined yet', 'number', 'org.team.members.view', '/brand/team', 2),
  ('team', 'actions_last_7_days', 'Logged actions in 7 days', 'number', 'org.audit.activity.view', '/brand/audit', 3);

-- p_own: restrict to the member's own work. p_branches: restrict to these branches. Both NULL: whole company.
CREATE FUNCTION fn_dashboard_metric(p_org uuid, p_metric text, p_user uuid, p_member uuid, p_own boolean,
                                    p_branches uuid[]) RETURNS numeric LANGUAGE plpgsql STABLE AS $$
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
      WHERE d.org_id = p_org AND l.currency = cur AND (p_branches IS NULL OR d.branch_id = ANY(p_branches));
  WHEN 'funds_released' THEN
    SELECT COALESCE(sum(l.amount), 0) INTO v FROM payment_ledger l JOIN deals d ON d.id = l.deal_id
      WHERE d.org_id = p_org AND l.currency = cur AND l.entry_type = 'release'
        AND (p_branches IS NULL OR d.branch_id = ANY(p_branches));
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

-- ------------------------------------------------------------------------------ setup checklist
CREATE TABLE setup_checklist_items (
  key             text PRIMARY KEY,
  label           text NOT NULL,
  hint            text,
  org_kinds       text[] NOT NULL DEFAULT '{brand,agency}',
  permission_key  text REFERENCES permissions(key),   -- who sees the step; NULL: the company owner only
  link            text,
  sort_order      integer NOT NULL
);
INSERT INTO setup_checklist_items(key, label, hint, org_kinds, permission_key, link, sort_order) VALUES
  ('branches', 'Add branches', 'A second branch, or tick "we work from one location" in Settings.', '{brand,agency}', 'org.branches.branch.create', '/brand/team', 1),
  ('first_role', 'Create the first role', 'Roles decide what each person can do.', '{brand,agency}', 'org.team.roles.create', '/brand/team', 2),
  ('first_staff', 'Add the first employee', 'Create a staff account with a role.', '{brand,agency}', 'org.team.staff.create', '/brand/team', 3),
  ('two_factor', 'Turn on two-step verification', 'Owner enrols an authenticator.', '{brand,agency}', NULL, '/workspace', 4),
  ('portfolio', 'Complete the company profile', 'Logo, description and website.', '{brand,agency}', 'org.portfolio.basics.edit', '/brand/portfolio', 5),
  ('first_brief', 'Create the first brief or event', 'A draft is enough.', '{brand}', 'org.briefs.draft.create', '/brand/briefs', 6);

CREATE FUNCTION fn_setup_check(p_org uuid, p_key text) RETURNS boolean LANGUAGE plpgsql STABLE AS $$
BEGIN
  RETURN CASE p_key
    WHEN 'branches' THEN
      (SELECT count(*) FROM org_branches WHERE org_id = p_org AND status = 'active') > 1
      OR COALESCE((SELECT (value)::text = 'true' FROM company_setting_values WHERE org_id = p_org AND key = 'single_location'), false)
    WHEN 'first_role' THEN EXISTS (SELECT 1 FROM org_roles WHERE org_id = p_org AND archived_at IS NULL)
    WHEN 'first_staff' THEN EXISTS (SELECT 1 FROM org_members m JOIN users u ON u.id = m.user_id
                                    WHERE m.org_id = p_org AND u.account_kind = 'company_staff' AND m.status <> 'removed')
    WHEN 'two_factor' THEN EXISTS (SELECT 1 FROM organizations o JOIN auth_factors f ON f.user_id = o.owner_user_id
                                   WHERE o.id = p_org AND f.disabled_at IS NULL AND f.factor_type IN ('totp','webauthn_biometric'))
    WHEN 'portfolio' THEN EXISTS (SELECT 1 FROM organizations o WHERE o.id = p_org AND o.logo_file_id IS NOT NULL
                                  AND COALESCE(o.description, '') <> '' AND COALESCE(o.website_url, '') <> '')
    WHEN 'first_brief' THEN EXISTS (SELECT 1 FROM briefs WHERE org_id = p_org) OR EXISTS (SELECT 1 FROM events WHERE org_id = p_org)
    ELSE false
  END;
END $$;

-- ------------------------------------------------------------------------------ close blockers
CREATE TABLE company_close_blockers (
  key        text PRIMARY KEY,
  label      text NOT NULL,
  sort_order integer NOT NULL
);
INSERT INTO company_close_blockers(key, label, sort_order) VALUES
  ('live_deals', 'Deals that are not finished or cancelled', 1),
  ('held_funds', 'Funds still held for creators', 2),
  ('open_disputes', 'Open disputes', 3),
  ('pending_releases', 'Payments waiting to be released', 4);

CREATE FUNCTION fn_close_blocker_count(p_org uuid, p_key text) RETURNS integer LANGUAGE plpgsql STABLE AS $$
DECLARE v integer;
BEGIN
  CASE p_key
  WHEN 'live_deals' THEN
    SELECT count(*) INTO v FROM deals WHERE org_id = p_org AND status NOT IN ('draft','completed','cancelled');
  WHEN 'held_funds' THEN
    SELECT count(*) INTO v FROM (
      SELECT l.deal_id FROM payment_ledger l JOIN deals d ON d.id = l.deal_id WHERE d.org_id = p_org
      GROUP BY l.deal_id, l.currency HAVING sum(CASE l.direction WHEN 'in' THEN l.amount ELSE -l.amount END) > 0) t;
  WHEN 'open_disputes' THEN
    SELECT count(*) INTO v FROM disputes WHERE org_id = p_org AND status NOT IN ('resolved','cancelled');
  WHEN 'pending_releases' THEN
    SELECT count(*) INTO v FROM payment_releases r JOIN deals d ON d.id = r.deal_id
      WHERE d.org_id = p_org AND r.status IN ('requested','pending_second_approval','approved','processing');
  ELSE v := 0;
  END CASE;
  RETURN v;
END $$;
