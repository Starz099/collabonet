-- =====================================================================
-- 15  Seed: allowed state transitions (one block per stateDiagram in the doc)
-- =====================================================================
INSERT INTO state_transitions(machine, from_state, to_state) VALUES
-- Brief status (section 11)
('brief','draft','open'),('brief','open','filled'),('brief','open','closed'),('brief','filled','closed'),('brief','filled','open'),
-- Event status (section 10)
('event','draft','published'),('event','published','full'),('event','full','published'),('event','published','live'),
('event','full','live'),('event','live','ended'),('event','published','cancelled'),('event','full','cancelled'),('event','ended','reviewed'),
-- Invitation (section 9 lifecycle; 'held' = outreach check pending)
('invitation','held','invited'),('invitation','held','withdrawn'),('invitation','invited','accepted'),('invitation','invited','declined'),
('invitation','invited','expired'),('invitation','invited','withdrawn'),
-- Application
('application','applied','accepted'),('application','applied','rejected'),('application','applied','withdrawn'),
-- Outreach claim state (section 5). 'available' = released row. claimed->engaged covers an inbound acceptance by the claim holder.
('claim','claimed','invited'),('claim','claimed','engaged'),('claim','invited','engaged'),
-- Deal status
('deal','draft','negotiating'),('deal','draft','pending_signature'),('deal','negotiating','pending_signature'),('deal','pending_signature','negotiating'),
('deal','pending_signature','pending_funding'),('deal','pending_funding','active'),('deal','active','disputed'),
('deal','disputed','active'),('deal','disputed','completed'),('deal','disputed','cancelled'),('deal','active','completed'),
('deal','draft','cancelled'),('deal','negotiating','cancelled'),('deal','pending_signature','cancelled'),('deal','pending_funding','cancelled'),('deal','active','cancelled'),
-- Funding status (section 14)
('funding','unfunded','pending_authorization'),('funding','pending_authorization','held'),('funding','pending_authorization','unfunded'),
('funding','held','partially_released'),('funding','partially_released','released'),('funding','held','released'),
('funding','held','frozen'),('funding','partially_released','frozen'),
('funding','frozen','held'),('funding','frozen','partially_released'),('funding','frozen','released'),('funding','frozen','refunded'),
('funding','held','refunded'),('funding','partially_released','refunded'),
-- Contract version (section 13)
('contract_version','draft','pending_internal_approval'),('contract_version','draft','sent'),
('contract_version','pending_internal_approval','sent'),('contract_version','pending_internal_approval','internal_rejected'),
('contract_version','internal_rejected','draft'),
('contract_version','sent','changes_requested'),('contract_version','sent','accepted'),('contract_version','sent','superseded'),
('contract_version','changes_requested','superseded'),('contract_version','accepted','signed'),
('contract_version','draft','withdrawn'),('contract_version','sent','withdrawn'),('contract_version','changes_requested','withdrawn'),('contract_version','accepted','withdrawn'),
-- Change request
('change_request','open','resolved'),('change_request','open','withdrawn'),
-- Deliverable status (section 14)
('deliverable','not_started','in_progress'),('deliverable','in_progress','submitted'),('deliverable','submitted','under_review'),
('deliverable','under_review','changes_requested'),('deliverable','changes_requested','in_progress'),('deliverable','under_review','approved'),
('deliverable','under_review','disputed'),('deliverable','changes_requested','disputed'),('deliverable','disputed','approved'),('deliverable','disputed','rejected'),
-- Dispute
('dispute','pending_confirmation','evidence_open'),('dispute','pending_confirmation','cancelled'),('dispute','evidence_open','ai_review'),
('dispute','ai_review','awaiting_responses'),('dispute','ai_review','panel_review'),('dispute','awaiting_responses','resolved'),
('dispute','awaiting_responses','panel_review'),('dispute','panel_review','resolved');
