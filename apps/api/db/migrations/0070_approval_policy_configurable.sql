-- Some approvals are safeguards a company cannot switch off or raise a threshold for: the second approval on a
-- release follows the releaser's own limit, and an event approval stands in for the missing publish permission.
-- Only their escalation amount (where they have one) is configurable.
ALTER TABLE approval_policy_types ADD COLUMN configurable boolean NOT NULL DEFAULT true;
UPDATE approval_policy_types SET configurable=false WHERE approval_type IN ('release_second_approval','event_publish');
