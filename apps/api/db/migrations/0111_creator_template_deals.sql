-- The Operator and Content Uploader creator-role templates had deliverable (and for Operator, contract) permissions
-- but no way to open a deal. Those permissions depend on creator.deals.overview.view and creator.deals.list.view.
-- Same gap that 0110 closed for Negotiator. Roles already saved from a template are not changed.
INSERT INTO role_template_items(template_kind, template_key, position, permission_key) VALUES
  ('creator', 'operator', 44, 'creator.deals.list.view'),
  ('creator', 'operator', 45, 'creator.deals.overview.view'),
  ('creator', 'content-uploader', 6, 'creator.deals.list.view'),
  ('creator', 'content-uploader', 7, 'creator.deals.overview.view');