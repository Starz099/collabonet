// Find Work API calls (creator side). Every call goes to the API, which re-checks the permission; a binding action by a
// manager with "Ask me first" comes back 202 { queued, message } and waits in the creator's queue.
import { api } from "../messaging/api.js";

const base = (creatorId) => `/creators/${creatorId}`;

export const findWorkApi = {
  page: (c, query, signal) => api(`${base(c)}/opportunities?${query}`, "GET", undefined, signal),
  options: (c) => api(`${base(c)}/opportunities/options`),
  brief: (c, id, signal) => api(`${base(c)}/opportunities/briefs/${id}`, "GET", undefined, signal),
  event: (c, id, signal) => api(`${base(c)}/opportunities/events/${id}`, "GET", undefined, signal),
  file: (c, fileId) => api(`${base(c)}/opportunities/files/${fileId}`),
  saved: (c, signal) => api(`${base(c)}/saved-briefs?include=cards`, "GET", undefined, signal),
  applications: (c, signal) => api(`${base(c)}/applications?include=brief`, "GET", undefined, signal),

  saveBrief: (c, id, on) => api(`${base(c)}/saved-briefs/${id}`, on ? "PUT" : "DELETE"),
  saveEvent: (c, id, on) => api(`${base(c)}/saved-events/${id}`, on ? "PUT" : "DELETE"),
  apply: (c, body) => api(`${base(c)}/applications`, "POST", body),
  withdraw: (c, applicationId) => api(`${base(c)}/applications/${applicationId}/withdraw`, "POST", {}),
  join: (c, eventId) => api(`${base(c)}/events/${eventId}/join`, "POST", {}),
  waitlist: (c, eventId) => api(`${base(c)}/events/${eventId}/waitlist`, "POST", {}),
  leave: (c, eventId) => api(`${base(c)}/events/${eventId}/leave`, "POST", {}),
  hideBrand: (c, orgId, on) => api(`${base(c)}/findwork/hidden-brands/${orgId}`, on ? "PUT" : "DELETE"),
  dismiss: (c, briefId, on) => api(`${base(c)}/findwork/dismissed/${briefId}`, on ? "PUT" : "DELETE"),

  searches: (c) => api(`${base(c)}/findwork/searches`),
  createSearch: (c, body) => api(`${base(c)}/findwork/searches`, "POST", body),
  updateSearch: (c, id, body) => api(`${base(c)}/findwork/searches/${id}`, "PATCH", body),
  deleteSearch: (c, id) => api(`${base(c)}/findwork/searches/${id}`, "DELETE"),
  duplicateSearch: (c, id) => api(`${base(c)}/findwork/searches/${id}/duplicate`, "POST"),
  toggleAlerts: (c, id, enabled) => api(`${base(c)}/findwork/searches/${id}/alerts`, "PUT", { enabled }),
  alerts: (c) => api(`${base(c)}/findwork/searches/alerts`),
  alertsSeen: (c, id) => api(`${base(c)}/findwork/searches/${id}/alerts/seen`, "POST"),
  recent: (c) => api(`${base(c)}/findwork/recent`),
  addRecent: (c, q, filters) => api(`${base(c)}/findwork/recent`, "POST", { q, filters }),
  clearRecent: (c) => api(`${base(c)}/findwork/recent`, "DELETE"),
  templates: (c) => api(`${base(c)}/findwork/pitch-templates`),
  addTemplate: (c, name, body) => api(`${base(c)}/findwork/pitch-templates`, "POST", { name, body }),
  deleteTemplate: (c, id) => api(`${base(c)}/findwork/pitch-templates/${id}`, "DELETE"),
};

// 202 from a manager action under Ask me first.
export const queued = (result) => (result && result.queued === true ? result.message || "Sent to the creator for approval." : null);
