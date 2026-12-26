import { api } from "../messaging/api.js";
import { stepUp } from "../account/step-up.js";

const o = (id) => `/organizations/${id}`;

export const brandAgencyApi = {
  agencies: (org, q) => api(`${o(org)}/agencies${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  links: (org) => api(`${o(org)}/agency-links`),
  invite: (org, briefId, body) => api(`${o(org)}/briefs/${briefId}/agency-invites`, "POST", body),
  requests: (org) => api(`${o(org)}/agency-requests`),
  decideRequest: (org, id, body) => api(`${o(org)}/agency-requests/${id}/decision`, "POST", body),
  settings: (org) => api(`${o(org)}/agency-settings`),
  setSettings: (org, value) => api(`${o(org)}/agency-settings`, "PUT", { accepts_agency_approaches: value }),
  pitches: (org, status) => api(`${o(org)}/agency-pitches${status ? `?status=${status}` : ""}`),
  discuss: (org, id) => api(`${o(org)}/pitches/${id}/discuss`, "POST"),
  decidePitch: (org, id, body) => api(`${o(org)}/pitches/${id}/decision`, "POST", body),
  decideFee: (org, id, decision) => api(`${o(org)}/mandates/${id}/fee-change/decision`, "POST", { decision }),
  proposals: (org) => api(`${o(org)}/proposals`),
  decideProposal: (org, slot, body) => api(`${o(org)}/proposals/${slot}/decision`, "POST", body),
  endMandate: (id, reason) => api(`/mandates/${id}/end`, "POST", { reason: reason || null }),
  endLink: async (org, id, { block, reason }) => api(`${o(org)}/agency-links/${id}/end`, "POST", {
    block: !!block, reason: reason || null, step_up_event_id: await stepUp("role_change", "organization", org),
  }),
  setOwner: (org, id, memberId) => api(`${o(org)}/agency-links/${id}/owner`, "PUT", { member_id: memberId }),
  setAudience: (org, briefId, body) => api(`${o(org)}/briefs/${briefId}/audience`, "PUT", body),
};

export const creatorCampaignApi = {
  list: (creatorId) => api(`/creators/${creatorId}/campaign-invites`),
  setOpen: (creatorId, open) => api(`/creators/${creatorId}/campaign-openness`, "PUT", { open_to_campaign_invites: open }),
  agree: async (creatorId, slot, feeVersion) => api(`/creators/${creatorId}/campaign-invites/${slot}/agree`, "POST", {
    fee_version: feeVersion, step_up_event_id: await stepUp("role_change", "creator", creatorId),
  }),
  decline: (creatorId, slot, reason) => api(`/creators/${creatorId}/campaign-invites/${slot}/decline`, "POST", { reason: reason || null }),
  withdraw: (creatorId, slot, reason) => api(`/creators/${creatorId}/campaign-invites/${slot}/withdraw`, "POST", { reason: reason || null }),
};
