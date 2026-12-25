-- 0006  Company kind (collabonet-flow-v3 section 7): the permission engine refuses keys not valid for the kind.
-- Every existing company is a brand. Agency onboarding comes later.
CREATE TYPE org_kind AS ENUM ('brand','agency');
ALTER TABLE organizations ADD COLUMN kind org_kind NOT NULL DEFAULT 'brand';
