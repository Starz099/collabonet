import { api } from "../messaging/api.js";

// Company centre endpoints (notifications, audit, settings, dashboard, ownership). The server decides what each
// person may see or change; these calls only carry the request.
const org = (id) => `/organizations/${id}`;

function query(params) {
  const q = new URLSearchParams();
  Object.entries(params || {}).forEach(([k, v]) => { if (v !== "" && v != null && v !== false) q.set(k, String(v)); });
  const s = q.toString();
  return s ? `?${s}` : "";
}

// `base` is `/organizations/{id}` or `/creators/{id}`: both sides serve the same shape.
export const notifications = {
  list: (base, params) => api(`${base}/notifications${query(params)}`),
  count: (base) => api(`${base}/notifications/unread-count`),
  mark: (base, nid, read = true) => api(`${base}/notifications/${nid}/read`, "POST", { read }),
  readAll: (base) => api(`${base}/notifications/read-all`, "POST"),
};

export const audit = {
  list: (id, params) => api(`${org(id)}/audit-log${query(params)}`),
  filters: (id) => api(`${org(id)}/audit-log/filters`),
  export: (id, body) => api(`${org(id)}/audit-log/export`, "POST", body),
};

export const settings = {
  get: (id) => api(`${org(id)}/settings`),
  save: (id, values, stepUpEventId) => api(`${org(id)}/settings`, "PATCH", { values, ...(stepUpEventId ? { step_up_event_id: stepUpEventId } : {}) }),
  saveRules: (id, rules) => api(`${org(id)}/settings/notifications`, "PUT", { rules }),
};

export const dashboard = {
  widgets: (id) => api(`${org(id)}/dashboard`),
  checklist: (id) => api(`${org(id)}/setup-checklist`),
};

export const owner = {
  panel: (id) => api(`${org(id)}/owner`),
  transfer: (id, body) => api(`${org(id)}/owner/transfer`, "POST", body),
  close: (id, body) => api(`${org(id)}/owner/close`, "POST", body),
};

// Only follow links that stay inside the app.
export const safeLink = (link) => (typeof link === "string" && /^\/(brand|agency|creator|messages)(\/[^\s?#\\]*)?$/.test(link) && !link.includes("//") ? link : null);

export function download(filename, content, type = "text/csv") {
  const url = URL.createObjectURL(new Blob([content], { type: `${type};charset=utf-8` }));
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
