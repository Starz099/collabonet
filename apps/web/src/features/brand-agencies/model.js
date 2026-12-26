// Pure helpers for the brand Agencies page, the brief audience setting and the creator campaign invites.
// Labels such as stage names, fee terms and day counts come from the API. This file only formats them.

export const PERM = {
  directory: "org.agencies.directory.view",
  requests: "org.agencies.requests.decide",
  invite: "org.agencies.brief.invite",
  setAccess: "org.agencies.brief.set_access",
  pitches: "org.agencies.pitches.view",
  pitchDecide: "org.agencies.pitches.decide",
  creators: "org.agencies.creators.view",
  creatorDecide: "org.agencies.creators.decide",
  mandateEnd: "org.agencies.mandate.end",
  leadChange: "org.agencies.lead.change",
  linkEnd: "org.agencies.link.end",
};

// Each tab is shown when the user holds one of its keys. Order is the display order.
export const AGENCY_TABS = [
  { key: "directory", label: "Directory", keys: [PERM.directory] },
  { key: "requests", label: "Requests", keys: [PERM.requests] },
  { key: "pitches", label: "Pitches", keys: [PERM.pitches] },
  { key: "proposals", label: "Proposed creators", keys: [PERM.creators] },
  { key: "campaigns", label: "Campaigns", keys: [PERM.pitches] },
];

// ?tab=pitches -> "pitches". Anything unknown, or a tab the user cannot open, falls back to the first allowed tab.
export function parseTab(search, allowed = AGENCY_TABS.map((t) => t.key)) {
  const raw = new URLSearchParams(String(search || "").replace(/^\?/, "")).get("tab");
  if (raw && allowed.includes(raw)) return raw;
  return allowed[0] || null;
}
export const allowedTabs = (can) => AGENCY_TABS.filter((t) => t.keys.some((k) => can(k)));

// ---- who can see a brief (flow doc 15A.3)
export const AUDIENCES = [
  { value: "open", label: "Everyone", help: "All verified agencies and creators can see this brief." },
  { value: "invited_only", label: "Invited only", help: "Only the creators and agencies you invite can see it." },
  { value: "creators_only", label: "Creators only", help: "Only creators see it. Agencies never see it." },
];
export const isAudience = (value) => AUDIENCES.some((a) => a.value === value);
export const audienceLabel = (value) => AUDIENCES.find((a) => a.value === value)?.label || "Everyone";
export const audienceHelp = (value) => AUDIENCES.find((a) => a.value === value)?.help || "";
export const audienceBody = (value) => {
  if (!isAudience(value)) throw new Error("Choose who can see this brief.");
  return { audience: value };
};

// ---- fees. The brand signs and pays the creator; agency fees are settled outside the platform.
export const FEE_NOTE = "The brand signs the contract and pays the creator. The agency is named as the source and its fees are settled outside the platform.";

// A pitch or proposal row carries flat fee_* fields; an invite or proposal also has a `fee` object.
export const feeOf = (row) => row?.fee || { payer: row?.fee_payer, creator_percent: row?.creator_fee_percent, brand_terms: row?.brand_fee_terms, creator_amount: null };

const money = (amount, currency) => {
  const n = Number(amount);
  return Number.isFinite(n) ? `${currency ? `${currency} ` : ""}${n.toLocaleString("en-IN", { maximumFractionDigits: 2 })}` : "";
};

// Fee lines for both sides, one short sentence each. Used on brand and creator cards so they always agree.
export function feeLines(fee, currency) {
  if (!fee || !fee.payer) return [];
  const pct = fee.creator_percent !== null && fee.creator_percent !== undefined && fee.creator_percent !== "" ? `${Number(fee.creator_percent)}%` : "";
  const amount = fee.creator_amount !== null && fee.creator_amount !== undefined ? money(fee.creator_amount, currency) : "";
  const creatorLine = `The creator pays the agency ${pct}${amount ? ` (${amount})` : ""}`.trim();
  const brandLine = `The brand pays the agency: ${fee.brand_terms || "terms not stated"}`;
  if (fee.payer === "none") return ["No agency fee."];
  if (fee.payer === "brand") return [brandLine, "The creator pays the agency nothing."];
  if (fee.payer === "creator") return ["The brand pays the agency nothing.", creatorLine];
  return [brandLine, creatorLine];
}

// ---- proposal approval conflict (409)
// "Riya in Mumbai is already talking to this creator. Ask for a handoff ..." -> { person, branch, message }.
export function conflictInfo(message) {
  const text = String(message || "").trim();
  const m = text.match(/^(.+?)(?: in (.+?))? is already talking to this creator/);
  return { person: m ? m[1] : null, branch: m && m[2] ? m[2] : null, message: text };
}

export const LINK_TONE = { linked: "ok", requested: "warn", declined: "bad", blocked: "bad", ended: "muted" };
export const linkLabel = (status) => (status ? String(status).replace(/^./, (c) => c.toUpperCase()) : "Not connected");

export const PITCH_TONE = { submitted: "warn", active: "ok", declined: "bad", withdrawn: "muted", completed: "info", ended: "muted" };
export const SLOT_TONE = { proposed: "warn", approved: "ok", rejected: "bad" };

// Where the "Open handoff inbox" link goes. There is no separate handoff route, so use the roster.
export const HANDOFF_PATH = "/brand/roster";
export const threadPath = (threadId) => (threadId ? `/brand/inbox/${threadId}` : "/brand/inbox");
