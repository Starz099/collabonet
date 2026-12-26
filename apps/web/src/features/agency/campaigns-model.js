// Pure helpers for the Phase 12 agency screens. No business data lives here: stage labels, fee terms,
// day counts and metric labels all come from API responses.

export const FEE_NOTE = "The brand signs and pays the creator. Your agency is named as the source with these fee terms. Fees are settled outside CollaboNet.";
export const FEE_PAYERS = ["brand", "creator", "both", "none"];
export const PAYER_WORDS = { brand: "The brand pays the agency", creator: "The creator pays the agency", both: "The brand and the creator both pay the agency", none: "No agency fee" };

// A fee as the API returns it, either the deal shape {payer, creator_percent, brand_terms}
// or the pitch shape {fee_payer, creator_fee_percent, brand_fee_terms}. Returns display lines.
export function feeLines(fee) {
  if (!fee) return [];
  const payer = fee.payer ?? fee.fee_payer;
  const percent = fee.creator_percent ?? fee.creator_fee_percent;
  const terms = fee.brand_terms ?? fee.brand_fee_terms;
  if (!payer) return [];
  const lines = [PAYER_WORDS[payer] || String(payer)];
  if ((payer === "brand" || payer === "both") && terms) lines.push(`Brand fee terms: ${terms}`);
  if ((payer === "creator" || payer === "both") && percent !== null && percent !== undefined && percent !== "") lines.push(`Creator pays ${Number(percent)}% of the creator's rate`);
  if (fee.creator_amount !== null && fee.creator_amount !== undefined) lines.push(`That is ${fee.creator_amount} on the proposed rate`);
  return lines;
}
export const feeText = (fee) => feeLines(fee).join(". ");

// The same rules the API enforces in check_fee, as the same sentences.
export function validateFee({ fee_payer, brand_fee_terms, creator_fee_percent }) {
  const errors = {};
  const percentGiven = creator_fee_percent !== null && creator_fee_percent !== undefined && String(creator_fee_percent).trim() !== "";
  if ((fee_payer === "creator" || fee_payer === "both") && !percentGiven) errors.creator_fee_percent = "Say what percentage the creator pays.";
  else if (percentGiven && (fee_payer === "creator" || fee_payer === "both")) {
    const n = Number(creator_fee_percent);
    if (!Number.isFinite(n) || n < 0 || n > 100) errors.creator_fee_percent = "The percentage must be between 0 and 100.";
  }
  if ((fee_payer === "brand" || fee_payer === "both") && !String(brand_fee_terms || "").trim()) errors.brand_fee_terms = "Describe what the brand pays the agency.";
  return errors;
}
export const validatePitch = (form) => validateFee(form);

// Request body: send only the fee fields that apply to the chosen payer.
export function pitchBody(form, { brief_id } = {}) {
  const payer = form.fee_payer || "none";
  const body = {
    fee_payer: payer,
    approach: String(form.approach || "").trim() || null,
    timeline: String(form.timeline || "").trim() || null,
    brand_fee_terms: payer === "brand" || payer === "both" ? String(form.brand_fee_terms || "").trim() : null,
    creator_fee_percent: payer === "creator" || payer === "both" ? Number(form.creator_fee_percent) : null,
  };
  if (brief_id) body.brief_id = brief_id;
  return body;
}
export const formFromPitch = (p) => ({ approach: p?.approach || "", timeline: p?.timeline || "", fee_payer: p?.fee_payer || "none", brand_fee_terms: p?.brand_fee_terms || "", creator_fee_percent: p?.creator_fee_percent ?? "" });

export function validateInvite({ proposed_rate }) {
  const errors = {};
  const n = Number(proposed_rate);
  if (String(proposed_rate ?? "").trim() === "" || !Number.isFinite(n) || n <= 0) errors.proposed_rate = "Enter a rate greater than zero.";
  return errors;
}

export const TABS = ["pitches", "invites", "campaigns"];
export function parseTab(search, allowed = TABS, fallback = allowed[0]) {
  const value = new URLSearchParams(search || "").get("tab");
  return allowed.includes(value) ? value : fallback;
}

// Pitch statuses the agency sees in the Pitches tab.
export const PITCH_STATUSES = ["draft", "submitted", "active", "declined", "withdrawn"];
export const groupPitches = (rows) => Object.fromEntries(PITCH_STATUSES.map((s) => [s, (rows || []).filter((r) => r.status === s)]));

// Slots grouped by the API's stage key, in the order stages first appear.
export function groupByStage(slots) {
  const groups = [];
  for (const slot of slots || []) {
    let g = groups.find((x) => x.stage === slot.stage);
    if (!g) { g = { stage: slot.stage, items: [] }; groups.push(g); }
    g.items.push(slot);
  }
  return groups;
}
export const approvedCount = (slots) => (slots || []).filter((s) => s.status === "approved").length;
export const approvedText = (slots, brief) => `${approvedCount(slots)} of ${brief?.required_creator_count ?? (slots || []).length} creators approved`;
export const canPropose = (slot) => slot?.status === "consented";
export const canRemove = (slot) => ["invited", "consented", "proposed"].includes(slot?.status);
export const relationshipWord = (r) => (r === "represented" ? "Represented" : r === "campaign_only" ? "This campaign only" : String(r || ""));

export const pitchEditable = (p) => p?.status === "draft" || p?.status === "submitted";
export const pitchTone = (status) => ({ active: "ok", submitted: "warn", draft: "muted", declined: "bad", withdrawn: "muted", completed: "ok", ended: "muted" }[status] || "muted");

// Brand link chip: the state and the sentence next to it, all from the row.
export function linkSummary(link, fmt = (v) => v) {
  if (!link) return null;
  const parts = [];
  if (link.lead_name || link.agency_lead_name) parts.push(`Lead: ${link.lead_name || link.agency_lead_name}`);
  if (link.status === "declined" && link.cooldown_until) parts.push(`You can approach again after ${fmt(link.cooldown_until)}`);
  return { status: link.status, text: parts.join(". ") };
}
export const canApproach = (brand, now = Date.now()) => {
  const l = brand?.link;
  if (!l) return true;
  if (l.status === "requested" || l.status === "linked") return false;
  if (l.status === "declined" && l.cooldown_until) return new Date(l.cooldown_until).getTime() <= now;
  return true;
};

export const dealAccessNote = (deal) => (deal?.access === "full" ? null : "You can see status and fee only. The creator or the campaign has closed the rest.");
