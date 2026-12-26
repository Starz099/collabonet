-- Fixes from the backend review.

-- The creator's deal Activity tab shows only these actions (SQL LIKE patterns), never the brand's internal ones.
ALTER TABLE deal_room_settings ADD COLUMN creator_activity_actions text[] NOT NULL
  DEFAULT ARRAY['deal.cancelled','deal.completed','contract.%','deliverable.%','dispute.%','release.paid',
                'payment.hold_placed','review.%'];

-- Portfolio section kinds were free text before 0010. Register the ones already in use so they stay editable.
INSERT INTO portfolio_section_kinds(kind, label, scope, edit_permission, max_sections, max_media, allows_creator, sort_order)
SELECT s.kind, initcap(replace(s.kind, '_', ' ')),
       CASE WHEN bool_or(s.branch_id IS NOT NULL) THEN 'branch' ELSE 'organization' END,
       CASE WHEN bool_or(s.branch_id IS NOT NULL) THEN 'org.portfolio.branch_section.edit'
            ELSE 'org.portfolio.case_studies.edit' END,
       greatest(count(*), 1)::integer, 8, false, 100
  FROM org_portfolio_sections s
 WHERE s.kind ~ '^[a-z][a-z0-9_]*$' AND NOT EXISTS (SELECT 1 FROM portfolio_section_kinds k WHERE k.kind = s.kind)
 GROUP BY s.kind;

-- No job deletes old data yet: say so where the value is edited.
UPDATE company_setting_definitions SET description = COALESCE(description || ' ', '') || 'Saved now; nothing is deleted automatically yet.'
 WHERE key IN ('audit_retention_months', 'chat_retention_months', 'export_link_days');
