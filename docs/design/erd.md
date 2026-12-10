# CollaboNet ERD (Mermaid)

One diagram per domain. Tenancy rule used everywhere: child tables of an organization carry `org_id`
and reference parents through composite keys `(org_id, id)`, so a row can never point at another
organization's member, branch, brief or event.

## 1. Identity, organization and brand RBAC

```mermaid
erDiagram
  users ||--o{ user_sessions : has
  users ||--o{ user_devices : has
  users ||--o{ auth_factors : has
  users ||--o{ step_up_events : proves
  users ||--o{ org_members : "named seat"
  organizations ||--o{ org_branches : has
  organizations ||--|| org_settings : tunes
  organizations ||--o{ org_members : employs
  organizations ||--o{ org_roles : "custom roles"
  org_roles ||--o{ org_role_permissions : grants
  permissions ||--o{ org_role_permissions : "in"
  org_members ||--o{ org_member_roles : holds
  org_roles ||--o{ org_member_roles : "assigned as"
  org_branches ||--o{ org_member_roles : "scope"
  org_members ||--|| org_member_authority : "flags and limits"
  org_members ||--o{ org_member_permission_overrides : "exceptions"
  organizations ||--o{ approval_requests : queues
  organizations ||--o{ branch_budgets : funds
  organizations ||--o{ reassignment_queue : offboarding
  organizations ||--o{ org_portfolio_sections : publishes
```

## 2. Creator, managers and creator RBAC

```mermaid
erDiagram
  users ||--|| creators : "owns (owner_user_id)"
  creators ||--o{ creator_platforms : has
  creator_platforms ||--o{ creator_audience_breakdown : has
  creators ||--o{ creator_portfolio_items : has
  creators ||--o{ creator_rates : "public rate card"
  creators ||--|| creator_private_settings : "floor, notes, routing"
  creators ||--|| creator_tax_details : has
  creators ||--o{ creator_payout_accounts : "48h cooling-off"
  creators ||--o{ creator_roles : "custom manager roles"
  creator_roles ||--o{ creator_role_permissions : grants
  permissions ||--o{ creator_role_permissions : "only is_delegable = true"
  creators ||--o{ creator_managers : "invites"
  creator_roles ||--o{ creator_managers : "scope"
  creator_managers ||--o{ creator_manager_overrides : "per item / per deal"
  creators ||--o{ creator_genres : tagged
```

## 3. Engage: briefs, events, outreach lock, invitations, applications

```mermaid
erDiagram
  organizations ||--o{ briefs : owns
  organizations ||--o{ events : hosts
  briefs ||--o{ brief_deliverables : lists
  events ||--o{ event_deliverables : lists
  organizations ||--o{ outreach_claims : "ONE live claim per (org, creator)"
  creators ||--o{ outreach_claims : "is claimed"
  outreach_claims ||--o{ outreach_claim_transfers : "handoffs"
  outreach_claims ||--o{ outreach_handoff_requests : asks
  outreach_claims ||--o{ outreach_delegations : "per brief / event"
  outreach_claims ||--o{ outreach_watchers : "inbound"
  organizations ||--o{ outreach_cooldowns : "after decline"
  organizations ||--o{ brand_creator_relationships : "roster"
  outreach_claims ||--o{ invitations : "required to send"
  briefs ||--o{ invitations : ""
  events ||--o{ invitations : ""
  briefs ||--o{ applications : receives
  creators ||--o{ applications : submits
  events ||--o{ event_registrations : "capacity enforced"
  invitations ||--o| event_registrations : "invite-only"
  creators ||--o{ creator_connections : networks
  creators ||--o{ collab_requests : sends
  collab_requests ||--o| collaborations : "accepted"
```

## 4. Chat and the acceptance gate

```mermaid
erDiagram
  chat_threads ||--o{ chat_thread_origins : "context banner"
  invitations ||--o| chat_thread_origins : "accepted"
  applications ||--o| chat_thread_origins : "accepted"
  event_registrations ||--o| chat_thread_origins : "confirmed"
  collab_requests ||--o| chat_thread_origins : "accepted"
  chat_threads ||--o{ chat_participants : "labeled"
  chat_participants ||--o{ chat_messages : sends
  chat_messages ||--o{ chat_message_attachments : has
  chat_threads ||--o{ chat_internal_notes : "one side only"
  chat_threads ||--o{ chat_read_state : tracks
  chat_threads ||--o{ chat_ai_summaries : summarizes
  chat_threads ||--o{ thread_privileged_access : "logged Owner/BM reads"
```

## 5. Deal, contract, execution and money

```mermaid
erDiagram
  deals }o--|| organizations : "party 1"
  deals }o--|| creators : "party 2"
  deals ||--|| chat_threads : "Chat tab"
  deals ||--o{ deal_participants : "People and Access"
  deals ||--o{ contract_versions : versions
  contract_versions ||--o{ contract_clauses : has
  contract_versions ||--o{ contract_milestones : splits
  contract_versions ||--o{ contract_deliverables : lists
  contract_milestones ||--o{ contract_deliverables : "released by"
  contract_versions ||--o{ contract_change_requests : "field-level diff"
  contract_change_requests ||--o{ contract_change_request_items : has
  contract_versions ||--o{ contract_signatures : "append-only"
  contract_versions ||--o| contract_snapshots : "locked at signing"
  deals ||--o{ milestones : "live copy at signing"
  deals ||--o{ deliverables : "live copy at signing"
  milestones ||--o{ deliverables : releases
  deliverables ||--o{ deliverable_submissions : "by creator side"
  deliverable_submissions ||--o| deliverable_reviews : "by brand side"
  deals ||--o{ payment_holds : "protected hold"
  payment_holds ||--o{ payment_releases : "on approved deliverable"
  payment_holds ||--o{ payment_refunds : returns
  deals ||--o{ payment_ledger : "append-only"
  creator_payout_accounts ||--o{ deals : "payee fixed at signing"
```

## 6. Disputes, reviews, audit

```mermaid
erDiagram
  deals ||--o{ disputes : "max one open"
  disputes ||--o{ dispute_evidence : "window"
  disputes ||--o{ dispute_ai_assessments : "scores"
  dispute_ai_assessments ||--o{ dispute_party_responses : "accept / reject"
  disputes ||--o{ dispute_panel_members : "human panel"
  disputes ||--o| dispute_resolutions : final
  deals ||--o| review_cycles : "reveal together"
  review_cycles ||--o{ reviews : "two directions"
  reviews ||--o{ review_ratings : has
  users ||--o{ audit_log : "actor"
  organizations ||--o{ audit_log : "on behalf of"
  creators ||--o{ audit_log : "on behalf of"
  organizations ||--o{ data_exports : requests
```
