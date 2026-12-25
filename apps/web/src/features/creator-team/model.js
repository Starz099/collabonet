// Pure helpers for the creator team screens (roles, managers, overrides, the Ask me first queue).
// Every label, module and dependency comes from the API catalog (GET /creators/{id}/roles/catalog).

// "findwork" -> "Findwork", "side_channel" -> "Side channel". Display only; the key stays the source.
export const moduleLabel = (key) => {
  const s = String(key || "").replace(/[_.]+/g, " ").trim();
  return s ? s[0].toUpperCase() + s.slice(1) : "Other";
};

// key -> { key, label, module, binding, requires_step_up, risk, requires }
export function catalogIndex(catalog) {
  const out = {};
  for (const m of catalog?.modules || []) for (const p of m.permissions || []) out[p.key] = { ...p, module: m.key, requires: p.requires || [] };
  return out;
}

// Adds everything the chosen keys need, transitively. Unknown keys are dropped.
export function withRequires(keys, index) {
  const out = new Set();
  const add = (key) => {
    if (out.has(key) || !index[key]) return;
    out.add(key);
    for (const r of index[key].requires) add(r);
  };
  for (const key of keys || []) add(key);
  return [...out];
}

// Removing a key also removes the keys that need it, transitively.
export function withoutDependents(keys, removed, index) {
  const out = new Set(keys || []);
  const drop = (key) => {
    if (!out.delete(key)) return;
    for (const other of [...out]) if (index[other]?.requires.includes(key)) drop(other);
  };
  drop(removed);
  return [...out];
}

// requiredKey -> labels of the chosen keys that need it ("needed by Apply with pitch and quote").
export function neededBy(keys, index) {
  const out = {};
  for (const key of keys || []) for (const r of index[key]?.requires || []) (out[r] ||= []).push(index[key].label);
  return out;
}

// Catalog modules filtered by plain words ("send file"), matching label, key and module.
export function filterCatalog(modules, query) {
  const words = String(query || "").toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return modules || [];
  return (modules || []).map((m) => ({
    ...m,
    permissions: m.permissions.filter((p) => {
      const text = `${p.label} ${p.key} ${m.key} ${p.feature || ""}`.toLowerCase();
      return words.every((w) => text.includes(w));
    }),
  })).filter((m) => m.permissions.length);
}

// A role in sentences (flow v3 21.6): one line per module, binding actions called out.
export function roleSummary(keys, index) {
  const byModule = {};
  for (const key of keys || []) if (index[key]) (byModule[index[key].module] ||= []).push(index[key]);
  const lines = Object.entries(byModule).map(([m, list]) => `${moduleLabel(m)}: ${list.map((p) => p.label).join(", ")}.`);
  const binding = (keys || []).filter((k) => index[k]?.binding).map((k) => index[k].label);
  return { lines, binding, stepUp: (keys || []).filter((k) => index[k]?.requires_step_up).map((k) => index[k].label) };
}

// Template from the catalog -> the permission keys it starts with (dependencies added).
export const templateKeys = (template, index) => withRequires((template?.permissions || []).map((p) => p.key), index);

// Dates: <input type="date"> values <-> API timestamps. An end date means the end of that local day.
const pad = (n) => String(n).padStart(2, "0");
export const dateInput = (iso) => {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};
export const endOfDayIso = (date) => {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date || "")) return null;
  const d = new Date(`${date}T23:59:59`);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
};
export const daysFromNow = (n, now = new Date()) => dateInput(new Date(now.getTime() + n * 86400000).toISOString());

// 202 from a binding manager action under Ask me first.
export const queuedMessage = (result, creatorName = "the creator") =>
  result && result.queued === true ? result.message || `Sent to ${creatorName} for approval.` : null;

// Locked items from GET /manager-context, grouped by module for display.
export function groupLocked(locked) {
  const out = {};
  for (const item of locked || []) (out[item.module] ||= []).push(item);
  return Object.entries(out).map(([module, items]) => ({ module, label: moduleLabel(module), items }));
}

// First locked item that a page guard's keys name, so "Request access" asks for a real permission.
export const lockedFor = (locked, keys) => (keys || []).map((k) => (locked || []).find((l) => l.key === k)).find(Boolean) || null;

// Outcome line for an answered Ask me first action.
export function actionOutcome(a) {
  if (!a) return "";
  if (a.status === "failed") return `Could not be done: ${a.result?.detail || "the request failed"}`;
  if (a.status === "approved") return "Approved and done.";
  if (a.status === "rejected") return a.decision_note ? `Rejected: ${a.decision_note}` : "Rejected.";
  if (a.status === "expired") return "Expired before anyone answered.";
  if (a.status === "cancelled") return "Withdrawn by the manager.";
  return "Waiting for the creator.";
}
