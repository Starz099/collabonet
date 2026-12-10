-- =====================================================================
-- 14  Read models and helper views
-- =====================================================================

-- Discover card chip (brand-internal, section 5). 'available' = no row.
-- Never exposes rates, terms or message content: only owner, branch and dates.
CREATE VIEW v_outreach_chip AS
SELECT DISTINCT ON (org_id, creator_id) org_id, creator_id, chip, owner_member_id, branch_id, until_at
FROM (
  SELECT c.org_id, c.creator_id,
         CASE WHEN c.state = 'engaged' THEN 'engaged' ELSE 'being_contacted' END AS chip,
         CASE WHEN c.state = 'engaged' THEN 1 ELSE 2 END AS priority,
         c.owner_member_id, c.branch_id, NULL::timestamptz AS until_at
    FROM outreach_claims c
   WHERE c.released_at IS NULL AND NOT (c.state = 'claimed' AND c.claim_expires_at <= now())
  UNION ALL
  SELECT k.org_id, k.creator_id, 'cooling_down', 3, NULL, NULL, max(k.until)
    FROM outreach_cooldowns k WHERE k.until > now() GROUP BY k.org_id, k.creator_id
  UNION ALL
  SELECT r.org_id, r.creator_id, 'worked_with_before', 4, r.last_owner_member_id, r.last_owner_branch_id, r.preferred_contact_until
    FROM brand_creator_relationships r WHERE r.first_engaged_at IS NOT NULL
) x
ORDER BY org_id, creator_id, priority;

-- "Approvals" nav item: spend/publish/signing/release requests + handoff requests
CREATE VIEW v_org_approval_queue AS
SELECT a.org_id, a.branch_id, 'approval'::text AS queue_kind, a.id AS item_id, a.approval_type::text AS item_type,
       a.requested_by_member_id, a.amount, a.currency, a.required_role_keys, a.created_at, a.expires_at
  FROM approval_requests a WHERE a.status = 'pending'
UNION ALL
SELECT h.org_id, NULL, 'handoff', h.id, h.kind::text, h.requested_by_member_id, NULL, NULL,
       ARRAY[h.current_level::text], h.created_at, h.due_at
  FROM outreach_handoff_requests h WHERE h.status IN ('pending','escalated');

CREATE VIEW v_deal_balances AS
SELECT d.id AS deal_id, d.currency,
       COALESCE(sum(l.amount) FILTER (WHERE l.entry_type = 'hold_authorized'), 0) AS held_total,
       COALESCE(sum(l.amount) FILTER (WHERE l.entry_type = 'release'), 0)         AS released_total,
       COALESCE(sum(l.amount) FILTER (WHERE l.entry_type = 'refund'), 0)          AS refunded_total,
       COALESCE(sum(l.amount) FILTER (WHERE l.entry_type = 'hold_authorized'), 0)
       - COALESCE(sum(l.amount) FILTER (WHERE l.direction = 'out'), 0)            AS remaining_in_hold
  FROM deals d LEFT JOIN payment_ledger l ON l.deal_id = d.id
 GROUP BY d.id, d.currency;

-- B5: "keep at least two Owners" once the org has a second member
CREATE VIEW v_org_owner_health AS
SELECT o.id AS org_id,
       count(DISTINCT m.id) FILTER (WHERE m.status = 'active') AS active_members,
       count(DISTINCT m.id) FILTER (WHERE m.status = 'active' AND r.system_key = 'owner'
              AND mr.revoked_at IS NULL AND (mr.valid_until IS NULL OR mr.valid_until > now())) AS active_owners,
       (count(DISTINCT m.id) FILTER (WHERE m.status = 'active') > 1
        AND count(DISTINCT m.id) FILTER (WHERE m.status = 'active' AND r.system_key = 'owner'
              AND mr.revoked_at IS NULL AND (mr.valid_until IS NULL OR mr.valid_until > now())) < 2) AS needs_second_owner
  FROM organizations o
  LEFT JOIN org_members m ON m.org_id = o.id
  LEFT JOIN org_member_roles mr ON mr.member_id = m.id
  LEFT JOIN org_roles r ON r.id = mr.role_id
 WHERE o.status = 'active'
 GROUP BY o.id;

-- Effective brand permissions: member x role x branch. Deny by default: no row = no access.
CREATE VIEW v_org_member_permissions AS
SELECT m.org_id, m.id AS member_id, m.user_id, mr.branch_id AS role_branch_id, r.system_key, r.name AS role_name,
       p.key AS permission_key, rp.scope, rp.condition_key, rp.requires_flag, rp.limit_kind, p.requires_step_up
  FROM org_members m
  JOIN org_member_roles mr ON mr.member_id = m.id AND mr.revoked_at IS NULL
       AND mr.valid_from <= now() AND (mr.valid_until IS NULL OR mr.valid_until > now())
  JOIN org_roles r ON r.id = mr.role_id AND r.archived_at IS NULL
  JOIN org_role_permissions rp ON rp.role_id = r.id
  JOIN permissions p ON p.id = rp.permission_id
 WHERE m.status = 'active';

-- Effective manager permissions: role grants + override allows - global override denies
CREATE VIEW v_creator_manager_permissions AS
SELECT cm.creator_id, cm.id AS manager_id, cm.manager_user_id, p.key AS permission_key, NULL::uuid AS deal_id, NULL::numeric AS cap_amount, 'role'::text AS source
  FROM creator_managers cm
  JOIN creator_role_permissions rp ON rp.role_id = cm.role_id
  JOIN permissions p ON p.id = rp.permission_id
 WHERE cm.status = 'active' AND cm.revoked_at IS NULL
   AND NOT EXISTS (SELECT 1 FROM creator_manager_overrides o WHERE o.manager_id = cm.id AND o.permission_id = p.id
                    AND o.effect = 'deny' AND o.deal_id IS NULL AND o.item_key IS NULL AND (o.valid_until IS NULL OR o.valid_until > now()))
UNION ALL
SELECT cm.creator_id, cm.id, cm.manager_user_id, p.key, o.deal_id, o.cap_amount, 'override'
  FROM creator_managers cm
  JOIN creator_manager_overrides o ON o.manager_id = cm.id AND o.effect = 'allow' AND (o.valid_until IS NULL OR o.valid_until > now())
  JOIN permissions p ON p.id = o.permission_id
 WHERE cm.status = 'active' AND cm.revoked_at IS NULL;

-- C5: the brand sees overlap when one manager applies for several of their clients to the same brief
CREATE VIEW v_brief_manager_overlap AS
SELECT a.brief_id, a.submitted_via_manager_id AS manager_id, cm.manager_user_id, count(*) AS applications_from_manager,
       array_agg(a.creator_id) AS creator_ids
  FROM applications a JOIN creator_managers cm ON cm.id = a.submitted_via_manager_id
 WHERE a.status IN ('applied','accepted')
 GROUP BY a.brief_id, a.submitted_via_manager_id, cm.manager_user_id
HAVING count(*) > 1;

-- Public reviews: only after the cycle is revealed, never an employee name (B9)
CREATE VIEW v_public_reviews AS
SELECT r.id, r.cycle_id, c.deal_id, c.event_id, r.direction, r.creator_id, r.org_id, r.branch_id,
       r.overall_rating, r.body, r.submitted_at, c.revealed_at
  FROM reviews r JOIN review_cycles c ON c.id = r.cycle_id
 WHERE c.revealed_at IS NOT NULL AND r.status = 'submitted';

CREATE VIEW v_creator_rating_summary AS
SELECT creator_id, count(*) AS review_count, round(avg(overall_rating), 2) AS avg_rating
  FROM v_public_reviews WHERE direction = 'brand_to_creator' GROUP BY creator_id;

CREATE VIEW v_org_rating_summary AS
SELECT org_id, branch_id, count(*) AS review_count, round(avg(overall_rating), 2) AS avg_rating
  FROM v_public_reviews WHERE direction = 'creator_to_brand' GROUP BY org_id, branch_id;

-- Creator "Activity" tab: everything done for the creator, including by managers
CREATE VIEW v_creator_activity AS
SELECT a.on_behalf_of_creator_id AS creator_id, a.occurred_at, a.actor_user_id, a.actor_capacity, a.creator_manager_id,
       a.action, a.entity_type, a.entity_id, a.deal_id
  FROM audit_log a WHERE a.on_behalf_of_creator_id IS NOT NULL;
