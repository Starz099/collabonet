-- The Negotiator creator-role template had briefs, chat and terms but no way to open a deal: its contract
-- permissions already depend on creator.deals.overview.view, which depends on creator.deals.list.view.
INSERT INTO role_template_items(template_kind, template_key, position, permission_key) VALUES
  ('creator', 'negotiator', 21, 'creator.deals.list.view'),
  ('creator', 'negotiator', 22, 'creator.deals.overview.view');
