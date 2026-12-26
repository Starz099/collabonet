// Pure helpers for the agency screens. Labels, templates and day counts come from the API; this only formats them.

const STATUS = {
  pending: "Waiting for the creator",
  active: "Representing",
  declined: "Declined",
  withdrawn: "Withdrawn",
  expired: "Expired",
  ended: "Ended",
};
export const statusLabel = (status) => STATUS[status] || String(status || "").replace(/_/g, " ");
export const statusTone = (status) => ({ active: "ok", pending: "warn", declined: "bad", expired: "muted", withdrawn: "muted", ended: "muted" }[status] || "muted");

const DAY = 86400000;
// "Expires in 6 days" from an ISO timestamp (the server's expires_at).
export function expiryText(expiresAt, now = Date.now()) {
  const t = Date.parse(expiresAt);
  if (Number.isNaN(t)) return "";
  const ms = t - now;
  if (ms <= 0) return "Expired";
  const days = Math.ceil(ms / DAY);
  return days === 1 ? "Expires in 1 day" : `Expires in ${days} days`;
}

// The creator can be asked again after cooldown_until. Null when no cooldown applies.
export function cooldownText(until, now = Date.now()) {
  const t = Date.parse(until);
  if (Number.isNaN(t) || t <= now) return "";
  return `Can be asked again on ${new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}`;
}

// What a Request button should say and whether it is usable.
export function requestState(creator, now = Date.now()) {
  if (creator?.request_pending) return { disabled: true, label: "Request sent", note: "Waiting for the creator to answer." };
  const note = cooldownText(creator?.cooldown_until, now);
  if (note) return { disabled: true, label: "Request", note };
  return { disabled: false, label: "Request", note: "" };
}

// How a failed API call is shown. 404 and 403 mean the role (or step-up) is missing, 409 carries a plain sentence.
export function errorKind(error) {
  const status = error?.status;
  if (status === 404) return "locked";
  if (status === 403) return "forbidden";
  if (status === 409) return "conflict";
  if (status === 422) return "invalid";
  return "error";
}

// "Maya Rao, Talent Manager" from a staffer or request row.
export const stafferLine = (row) => [row?.staffer_name || row?.full_name, row?.staffer_title || row?.job_title].filter(Boolean).join(", ");

// The API sends Decimal caps as strings or numbers; send a number, or null when the box is empty.
export const capValue = (text) => {
  const n = Number(String(text ?? "").trim());
  return String(text ?? "").trim() && Number.isFinite(n) && n > 0 ? n : null;
};

// Body for POST .../agency-requests/{id}/accept. A role id wins over a template key.
export function acceptBody({ roleId, templateKey, askMeFirst, signing, cap, currency, stepUpEventId }) {
  const body = { ask_me_first: !!askMeFirst, step_up_event_id: stepUpEventId, delegated_signing_enabled: !!signing };
  if (roleId) body.role_id = roleId; else if (templateKey) body.template_key = templateKey;
  if (signing) { body.delegated_signing_cap = capValue(cap); body.delegated_signing_currency = currency || null; }
  return body;
}

// Body for POST .../swaps/{id}/accept (SwapAccept forbids delegated_signing_* fields).
export function swapAcceptBody({ roleId, templateKey, askMeFirst, stepUpEventId }) {
  const body = { ask_me_first: !!askMeFirst, step_up_event_id: stepUpEventId };
  if (roleId) body.role_id = roleId; else if (templateKey) body.template_key = templateKey;
  return body;
}

// ---- What agencies see (Phase 11)
const HIDDEN = {
  not_shared: "The creator has not shared this.",
  no_access: "Your role cannot see this.",
  confidential: "The brand marked this contract confidential.",
};
export const hiddenReason = (value) => HIDDEN[value] || "This is not available to you.";

// A switch is disabled while its parent (requires_key) is off.
export const parentOf = (switches, sw) => (sw?.requires_key ? (switches || []).find((s) => s.key === sw.requires_key) : null);
export const isSwitchDisabled = (switches, sw) => { const p = parentOf(switches, sw); return !!p && !p.enabled; };
export const disabledHint = (switches, sw) => { const p = parentOf(switches, sw); return p && !p.enabled ? `Turn on "${p.label}" first.` : ""; };

// The optimistic result of setting one switch: turning a parent off turns all its descendants off. Never mutates.
export function applyToggle(switches, key, value) {
  const off = new Set();
  const next = (switches || []).map((s) => (s.key === key ? { ...s, enabled: !!value } : s));
  if (!value) {
    off.add(key);
    for (let grew = true; grew;) {
      grew = false;
      for (const s of next) if (s.requires_key && off.has(s.requires_key) && !off.has(s.key)) { off.add(s.key); grew = true; }
    }
  }
  return next.map((s) => (off.has(s.key) ? { ...s, enabled: false } : s));
}

// Dates and times from the API: "3 Mar 2026", or a dash when empty or invalid.
export function fmtDay(value) {
  const t = Date.parse(value);
  if (!value || Number.isNaN(t)) return "-";
  return new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
}

export function fmtAmount(amount, currency) {
  const n = Number(amount);
  if (amount === null || amount === undefined || amount === "" || !Number.isFinite(n)) return "-";
  return `${currency ? `${currency} ` : ""}${n.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}

export const humanize = (s) => { const t = String(s || "").replace(/_/g, " "); return t.charAt(0).toUpperCase() + t.slice(1); };
export const dealTone = (status) => ({ active: "ok", completed: "ok", cancelled: "bad", disputed: "bad" }[status] || "warn");
