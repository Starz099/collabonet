-- Reference data: content genres used by creators, briefs and events.
-- Permissions, roles and state machines are already seeded by the design schema (files 15 and 16).
INSERT INTO genres (slug, name) VALUES
  ('beauty',        'Beauty & Skincare'),
  ('fashion',       'Fashion'),
  ('food',          'Food & Beverage'),
  ('travel',        'Travel'),
  ('fitness',       'Fitness & Wellness'),
  ('tech',          'Tech & Gadgets'),
  ('gaming',        'Gaming'),
  ('lifestyle',     'Lifestyle'),
  ('parenting',     'Parenting & Family'),
  ('finance',       'Finance & Business'),
  ('education',     'Education'),
  ('entertainment', 'Entertainment & Comedy'),
  ('music',         'Music'),
  ('sports',        'Sports'),
  ('automotive',    'Automotive'),
  ('home',          'Home & Decor')
ON CONFLICT (slug) DO NOTHING;
