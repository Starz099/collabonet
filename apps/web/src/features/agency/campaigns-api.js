import { api } from "../messaging/api.js";
import { stepUp } from "../account/step-up.js";

const org = (id) => `/organizations/${id}`;
const qs = (params) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) if (v !== undefined && v !== null && String(v).trim() !== "") p.set(k, String(v).trim());
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const opportunitiesApi = {
  list: (o, params) => api(`${org(o)}/opportunities${qs(params)}`),
  events: (o) => api(`${org(o)}/opportunities/events`),
  save: (o, brief) => api(`${org(o)}/opportunities/${brief}/save`, "PUT"),
  unsave: (o, brief) => api(`${org(o)}/opportunities/${brief}/save`, "DELETE"),
  matches: (o, brief) => api(`${org(o)}/opportunities/${brief}/matches`),
};

export const brandsApi = {
  directory: (o, params) => api(`${org(o)}/brands${qs(params)}`),
  approach: (o, body) => api(`${org(o)}/approaches`, "POST", body),
  withdraw: (o, link) => api(`${org(o)}/approaches/${link}/withdraw`, "POST"),
  changeLead: (o, link, member_id) => api(`${org(o)}/brand-links/${link}/lead`, "PUT", { member_id }),
  staffers: (o) => api(`${org(o)}/talent/staffers`),
};

export const pitchesApi = {
  list: (o, status) => api(`${org(o)}/pitches${qs({ status })}`),
  create: (o, body) => api(`${org(o)}/pitches`, "POST", body),
  edit: (o, id, body) => api(`${org(o)}/pitches/${id}`, "PATCH", body),
  submit: (o, id) => api(`${org(o)}/pitches/${id}/submit`, "POST"),
  withdraw: (o, id) => api(`${org(o)}/pitches/${id}/withdraw`, "POST"),
  invites: (o) => api(`${org(o)}/brief-invites`),
  accept: (o, id) => api(`${org(o)}/brief-invites/${id}/accept`, "POST"),
  decline: (o, id) => api(`${org(o)}/brief-invites/${id}/decline`, "POST"),
  // Changing a fee needs a fresh step-up proof (purpose role_change on the organization).
  changeFee: async (o, id, body) => api(`${org(o)}/pitches/${id}/fee`, "PUT", { ...body, step_up_event_id: await stepUp("role_change", "organization", o) }),
};

export const campaignsApi = {
  list: (o, status) => api(`${org(o)}/campaigns${qs({ status })}`),
  get: (o, id) => api(`${org(o)}/campaigns/${id}`),
  search: (o, id, q) => api(`${org(o)}/campaigns/${id}/creator-search${qs({ q })}`),
  invite: (o, id, body) => api(`${org(o)}/campaigns/${id}/creators`, "POST", body),
  propose: (o, id, slot) => api(`${org(o)}/campaigns/${id}/creators/${slot}/propose`, "POST"),
  remove: (o, id, slot) => api(`${org(o)}/campaigns/${id}/creators/${slot}/remove`, "POST"),
  deals: (o, id) => api(`${org(o)}/campaigns/${id}/deals`),
  leave: async (o, id, reason) => api(`/mandates/${id}/end`, "POST", { reason: reason || null, step_up_event_id: await stepUp("role_change", "organization", o) }),
};
