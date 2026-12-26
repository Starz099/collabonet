-- Deal room, creator side: earnings history and invoice lists.
-- Page size and filter options live with the other deal room settings (0030) and reach the UI through the API.
ALTER TABLE deal_room_settings
  ADD COLUMN earnings_page_size       integer NOT NULL DEFAULT 25 CHECK (earnings_page_size BETWEEN 1 AND 200),
  ADD COLUMN earnings_status_options  jsonb   NOT NULL DEFAULT '["paid","upcoming"]'
    CHECK (jsonb_typeof(earnings_status_options) = 'array');

-- Earnings read payment_releases by deal; the creator's deals are found through deals.creator_id.
CREATE INDEX IF NOT EXISTS idx_payment_releases_deal_status ON payment_releases(deal_id, status);
