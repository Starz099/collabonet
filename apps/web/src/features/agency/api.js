import { api } from "../messaging/api.js";
import { stepUp } from "../account/step-up.js";

const org = (id) => `/organizations/${id}`;
const qs = (params) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) if (v !== undefined && v !== null && String(v).trim() !== "") p.set(k, String(v).trim());
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const agencyApi = {
  dashboard: (orgId) => api(`${org(orgId)}/agency/dashboard`),
  dashboardItems: (orgId, key) => api(`${org(orgId)}/agency/dashboard/${encodeURIComponent(key)}/items`),
  creators: (orgId, params) => api(`${org(orgId)}/talent/creators${qs(params)}`),
  staffers: (orgId) => api(`${org(orgId)}/talent/staffers`),
  suggestedRoles: (orgId) => api(`${org(orgId)}/talent/role-templates`),
  sendRequest: (orgId, body) => api(`${org(orgId)}/talent/requests`, "POST", body),
  requests: (orgId, status) => api(`${org(orgId)}/talent/requests${qs({ status })}`),
  withdrawRequest: (orgId, id) => api(`${org(orgId)}/talent/requests/${id}/withdraw`, "POST"),
  roster: (orgId) => api(`${org(orgId)}/talent/roster`),
  talentDeals: (orgId, creatorId) => api(`/organizations/${orgId}/talent/${creatorId}/deals`),
  talentOpportunities: (orgId, creatorId) => api(`/organizations/${orgId}/talent/${creatorId}/opportunities`),
  proposeSwap: (repId, body) => api(`/representations/${repId}/swap`, "POST", body),
  withdrawSwap: (repId, swapId) => api(`/representations/${repId}/swap/${swapId}/withdraw`, "POST"),
  // Agency side: step-up purpose role_change on the organization.
  endAsAgency: async (orgId, repId, reason) => api(`/representations/${repId}/end`, "POST", { reason: reason || null, step_up_event_id: await stepUp("role_change", "organization", orgId) }),
};

export const creatorAgencyApi = {
  visibility: (creatorId) => api(`/creators/${creatorId}/agency-visibility`),
  setVisibility: (creatorId, body) => api(`/creators/${creatorId}/agency-visibility`, "PUT", body),
  state: (creatorId) => api(`/creators/${creatorId}/agency`),
  setOpen: (creatorId, open) => api(`/creators/${creatorId}/agency-openness`, "PUT", { open_to_agencies: open }),
  templates: () => api("/role-templates?kind=creator"),
  roles: (creatorId) => api(`/creators/${creatorId}/roles`),
  stepUp: (creatorId) => stepUp("role_change", "creator", creatorId),
  accept: (creatorId, id, body) => api(`/creators/${creatorId}/agency-requests/${id}/accept`, "POST", body),
  decline: (creatorId, id, reason) => api(`/creators/${creatorId}/agency-requests/${id}/decline`, "POST", { reason: reason || null }),
  acceptSwap: (repId, swapId, body) => api(`/representations/${repId}/swap/${swapId}/accept`, "POST", body),
  declineSwap: (repId, swapId) => api(`/representations/${repId}/swap/${swapId}/decline`, "POST"),
  end: async (creatorId, repId, reason) => api(`/representations/${repId}/end`, "POST", { reason: reason || null, step_up_event_id: await stepUp("role_change", "creator", creatorId) }),
};
