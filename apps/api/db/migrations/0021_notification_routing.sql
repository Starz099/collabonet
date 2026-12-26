-- Company notifications: who is told about what. Triggers write one outbox row per event; the API turns each
-- row into notifications for the owners named on it and for the people who hold the permission (X4: routed,
-- not broadcast). Types, wording, links and routing live here.

CREATE TABLE notification_types (
  type            text PRIMARY KEY,
  label           text NOT NULL,                -- shown in Settings
  title           text NOT NULL,                -- {name} placeholders are filled from the outbox payload
  body            text,
  link_template   text,                         -- {deal_id} {entity_id}
  routed_reason   text NOT NULL,
  permission_key  text REFERENCES permissions(key),   -- NULL: the message goes to the named owners only
  holders_mode    text NOT NULL DEFAULT 'none' CHECK (holders_mode IN ('none','fallback','always')),
  grant_flag      text CHECK (grant_flag IN ('authorized_signatory','funder')),
  grant_limit     text CHECK (grant_limit IN ('approval','signing','release','budget')),
  can_disable     boolean NOT NULL DEFAULT true, -- false: security-critical, always delivered
  default_enabled boolean NOT NULL DEFAULT true,
  sort_order      integer NOT NULL
);

CREATE TABLE org_notification_rules (
  org_id  uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  type    text NOT NULL REFERENCES notification_types(type),
  enabled boolean NOT NULL,
  updated_by_user_id uuid REFERENCES users(id),
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (org_id, type)
);

CREATE TABLE notification_outbox (
  id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  type             text NOT NULL REFERENCES notification_types(type),
  org_id           uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  branch_id        uuid,
  entity_type      text,
  entity_id        uuid,
  deal_id          uuid,
  owner_member_ids uuid[] NOT NULL DEFAULT '{}',
  exclude_member_ids uuid[] NOT NULL DEFAULT '{}',
  permission_key   text,                        -- overrides the type's key (approvals name theirs)
  payload          jsonb NOT NULL DEFAULT '{}',
  created_at       timestamptz NOT NULL DEFAULT now(),
  processed_at     timestamptz
);
CREATE INDEX idx_outbox_pending ON notification_outbox(org_id, id) WHERE processed_at IS NULL;
CREATE INDEX idx_notifications_org_inbox ON notifications(recipient_user_id, org_id, created_at DESC);

INSERT INTO notification_types(type, label, title, body, link_template, routed_reason, permission_key, holders_mode,
                               grant_flag, grant_limit, can_disable, sort_order) VALUES
  ('invite.responded', 'A creator answers an invite', 'Invite {response}', '{creator_name} {response} your invite.',
   '/brand/roster', 'relationship_owner', 'org.outreach.invite.withdraw', 'fallback', NULL, NULL, true, 1),
  ('application.received', 'A creator applies to a brief', 'New application', '{creator_name} applied to {subject}.',
   '/brand/briefs/{entity_id}', 'brief_owner', 'org.briefs.applicants.view', 'fallback', NULL, NULL, true, 2),
  ('approval.needed', 'An approval needs a decision', 'Approval needed', '{subject}',
   '/brand/approvals', 'approver', 'org.approvals.queue.view', 'always', NULL, NULL, true, 3),
  ('contract.ready_to_sign', 'A contract is ready to sign', 'Contract ready to sign', '{subject} is waiting for signatures.',
   '/brand/deals/{deal_id}', 'deal_owner', 'org.contracts.signature.sign', 'fallback', 'authorized_signatory', 'signing', true, 4),
  ('contract.changes_requested', 'A creator asks for contract changes', 'Contract changes requested', '{subject}',
   '/brand/deals/{deal_id}', 'deal_owner', NULL, 'none', NULL, NULL, true, 5),
  ('contract.signed', 'A contract is signed', 'Contract signed', '{subject} is signed by both sides.',
   '/brand/deals/{deal_id}', 'deal_owner', NULL, 'none', NULL, NULL, true, 6),
  ('deliverable.submitted', 'A deliverable is submitted', 'Deliverable submitted', '{subject}',
   '/brand/deals/{deal_id}', 'deal_owner', 'org.deliverables.review.approve', 'fallback', NULL, NULL, true, 7),
  ('payment.funding_needed', 'A deal needs funding', 'Funding needed', '{subject} needs a protected hold.',
   '/brand/deals/{deal_id}', 'finance', 'org.payments.hold.place', 'always', 'funder', NULL, true, 8),
  ('payment.held', 'Funds are held', 'Funds held', '{subject}',
   '/brand/deals/{deal_id}', 'deal_owner', NULL, 'none', NULL, NULL, true, 9),
  ('payment.failed', 'A payment fails', 'Payment failed', '{subject}',
   '/brand/deals/{deal_id}', 'finance', 'org.payments.hold.place', 'always', 'funder', NULL, false, 10),
  ('payment.released', 'A payment is released', 'Payment released', '{subject}',
   '/brand/deals/{deal_id}', 'deal_owner', NULL, 'none', NULL, NULL, true, 11),
  ('dispute.raised', 'A dispute is raised', 'Dispute raised', '{subject}',
   '/brand/deals/{deal_id}', 'deal_owner', 'org.disputes.outcome.decide', 'always', NULL, 'approval', false, 12),
  ('dispute.resolved', 'A dispute is resolved', 'Dispute resolved', '{subject}',
   '/brand/deals/{deal_id}', 'deal_owner', 'org.disputes.details.view', 'fallback', NULL, NULL, true, 13),
  ('ownership.transferred', 'Ownership of the company changes', 'Company ownership changed', '{subject}',
   '/brand/settings', 'owner', NULL, 'none', NULL, NULL, false, 14);

-- ------------------------------------------------------------------------------------ triggers
CREATE FUNCTION fn_outbox_emit(p_type text, p_org uuid, p_branch uuid, p_entity_type text, p_entity uuid,
                               p_deal uuid, p_owners uuid[], p_exclude uuid[], p_permission text, p_payload jsonb)
RETURNS void LANGUAGE sql AS $$
  INSERT INTO notification_outbox(type, org_id, branch_id, entity_type, entity_id, deal_id, owner_member_ids,
                                  exclude_member_ids, permission_key, payload)
  VALUES (p_type, p_org, p_branch, p_entity_type, p_entity, p_deal,
          array_remove(COALESCE(p_owners, '{}'), NULL), array_remove(COALESCE(p_exclude, '{}'), NULL),
          p_permission, COALESCE(p_payload, '{}'))
$$;

CREATE FUNCTION fn_outbox_invitation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status IN ('accepted','declined') AND OLD.status IS DISTINCT FROM NEW.status THEN
    PERFORM fn_outbox_emit('invite.responded', NEW.org_id, (SELECT home_branch_id FROM org_members WHERE id = NEW.sent_by_member_id),
      'invitation', NEW.id, NULL, ARRAY[NEW.sent_by_member_id], NULL, NULL,
      jsonb_build_object('response', NEW.status::text,
        'creator_name', (SELECT display_name FROM creators WHERE id = NEW.creator_id)));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_outbox_invitation AFTER UPDATE OF status ON invitations
  FOR EACH ROW EXECUTE FUNCTION fn_outbox_invitation();

CREATE FUNCTION fn_outbox_application() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE b briefs%ROWTYPE;
BEGIN
  SELECT * INTO b FROM briefs WHERE id = NEW.brief_id;
  PERFORM fn_outbox_emit('application.received', NEW.org_id, b.branch_id, 'brief', NEW.brief_id, NULL,
    ARRAY[b.owner_member_id], NULL, NULL,
    jsonb_build_object('subject', b.title, 'creator_name', (SELECT display_name FROM creators WHERE id = NEW.creator_id)));
  RETURN NULL;
END $$;
CREATE TRIGGER trg_outbox_application AFTER INSERT ON applications
  FOR EACH ROW EXECUTE FUNCTION fn_outbox_application();

CREATE FUNCTION fn_outbox_approval() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status = 'pending' THEN
    PERFORM fn_outbox_emit('approval.needed', NEW.org_id, NEW.branch_id, NEW.subject_type, NEW.subject_id, NULL,
      NULL, ARRAY[NEW.requested_by_member_id], NEW.required_permission,
      jsonb_build_object('subject', COALESCE(NEW.reason, replace(NEW.approval_type::text, '_', ' ') || ' request')));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_outbox_approval AFTER INSERT ON approval_requests
  FOR EACH ROW EXECUTE FUNCTION fn_outbox_approval();

CREATE FUNCTION fn_outbox_deal() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE owners uuid[] := ARRAY[NEW.owner_member_id, NEW.backup_owner_member_id];
        label jsonb := jsonb_build_object('subject', NEW.title);
BEGIN
  IF NEW.status = 'pending_signature' THEN
    PERFORM fn_outbox_emit('contract.ready_to_sign', NEW.org_id, NEW.branch_id, 'deal', NEW.id, NEW.id, owners, NULL, NULL, label);
  ELSIF NEW.status IN ('pending_funding','active') AND OLD.status = 'pending_signature' THEN
    PERFORM fn_outbox_emit('contract.signed', NEW.org_id, NEW.branch_id, 'deal', NEW.id, NEW.id, owners, NULL, NULL, label);
  END IF;
  IF NEW.status = 'pending_funding' THEN
    PERFORM fn_outbox_emit('payment.funding_needed', NEW.org_id, NEW.branch_id, 'deal', NEW.id, NEW.id, NULL, NULL, NULL, label);
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_outbox_deal AFTER UPDATE OF status ON deals
  FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status) EXECUTE FUNCTION fn_outbox_deal();

CREATE FUNCTION fn_outbox_change_request() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d deals%ROWTYPE;
BEGIN
  SELECT d2.* INTO d FROM deals d2 JOIN contract_versions v ON v.deal_id = d2.id WHERE v.id = NEW.version_id;
  IF d.id IS NOT NULL AND NEW.requested_by_party = 'creator' THEN
    PERFORM fn_outbox_emit('contract.changes_requested', d.org_id, d.branch_id, 'deal', d.id, d.id,
      ARRAY[d.owner_member_id, d.backup_owner_member_id], NULL, NULL, jsonb_build_object('subject', d.title));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_outbox_change_request AFTER INSERT ON contract_change_requests
  FOR EACH ROW EXECUTE FUNCTION fn_outbox_change_request();

CREATE FUNCTION fn_outbox_submission() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d deals%ROWTYPE; x deliverables%ROWTYPE;
BEGIN
  SELECT * INTO x FROM deliverables WHERE id = NEW.deliverable_id;
  SELECT * INTO d FROM deals WHERE id = x.deal_id;
  PERFORM fn_outbox_emit('deliverable.submitted', d.org_id, d.branch_id, 'deliverable', x.id, d.id,
    ARRAY[d.owner_member_id, d.backup_owner_member_id], NULL, NULL,
    jsonb_build_object('subject', x.title || ' on ' || d.title));
  RETURN NULL;
END $$;
CREATE TRIGGER trg_outbox_submission AFTER INSERT ON deliverable_submissions
  FOR EACH ROW EXECUTE FUNCTION fn_outbox_submission();

CREATE FUNCTION fn_outbox_hold() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d deals%ROWTYPE;
BEGIN
  SELECT * INTO d FROM deals WHERE id = NEW.deal_id;
  IF NEW.status = 'held' AND OLD.status IS DISTINCT FROM 'held' THEN
    PERFORM fn_outbox_emit('payment.held', d.org_id, d.branch_id, 'payment_hold', NEW.id, d.id,
      ARRAY[d.owner_member_id, d.backup_owner_member_id, NEW.funder_member_id], NULL, NULL,
      jsonb_build_object('subject', 'Funds are held for ' || d.title));
  ELSIF NEW.status = 'failed' AND OLD.status IS DISTINCT FROM 'failed' THEN
    PERFORM fn_outbox_emit('payment.failed', d.org_id, d.branch_id, 'payment_hold', NEW.id, d.id,
      ARRAY[NEW.funder_member_id], NULL, NULL, jsonb_build_object('subject', 'The hold for ' || d.title || ' failed'));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_outbox_hold AFTER UPDATE OF status ON payment_holds
  FOR EACH ROW EXECUTE FUNCTION fn_outbox_hold();

CREATE FUNCTION fn_outbox_release() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d deals%ROWTYPE;
BEGIN
  SELECT * INTO d FROM deals WHERE id = NEW.deal_id;
  IF NEW.status = 'paid' AND OLD.status IS DISTINCT FROM 'paid' THEN
    PERFORM fn_outbox_emit('payment.released', d.org_id, d.branch_id, 'payment_release', NEW.id, d.id,
      ARRAY[d.owner_member_id, d.backup_owner_member_id, NEW.requested_by_member_id], NULL, NULL,
      jsonb_build_object('subject', 'A payment was released for ' || d.title));
  ELSIF NEW.status = 'failed' AND OLD.status IS DISTINCT FROM 'failed' THEN
    PERFORM fn_outbox_emit('payment.failed', d.org_id, d.branch_id, 'payment_release', NEW.id, d.id,
      ARRAY[NEW.requested_by_member_id], NULL, NULL, jsonb_build_object('subject', 'A release for ' || d.title || ' failed'));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_outbox_release AFTER UPDATE OF status ON payment_releases
  FOR EACH ROW EXECUTE FUNCTION fn_outbox_release();

CREATE FUNCTION fn_outbox_dispute() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d deals%ROWTYPE;
BEGIN
  SELECT * INTO d FROM deals WHERE id = NEW.deal_id;
  IF TG_OP = 'INSERT' THEN
    PERFORM fn_outbox_emit('dispute.raised', d.org_id, d.branch_id, 'dispute', NEW.id, d.id,
      ARRAY[d.owner_member_id, d.backup_owner_member_id], NULL, NULL,
      jsonb_build_object('subject', 'Dispute on ' || d.title));
  ELSIF NEW.status = 'resolved' THEN
    PERFORM fn_outbox_emit('dispute.resolved', d.org_id, d.branch_id, 'dispute', NEW.id, d.id,
      ARRAY[d.owner_member_id, d.backup_owner_member_id], NULL, NULL,
      jsonb_build_object('subject', 'Dispute on ' || d.title || ' is resolved'));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER trg_outbox_dispute_insert AFTER INSERT ON disputes
  FOR EACH ROW EXECUTE FUNCTION fn_outbox_dispute();
CREATE TRIGGER trg_outbox_dispute_status AFTER UPDATE OF status ON disputes
  FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status) EXECUTE FUNCTION fn_outbox_dispute();
