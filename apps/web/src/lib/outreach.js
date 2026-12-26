// Outreach ownership (design doc section 5): one relationship owner per (Brand, Creator).
import { TODAY } from "./data.js";

export const fmtLong = (s) => (s ? new Date(s + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "");

// Does this creator's cooldown stop an invite to `refId`? Brand-wide stops everything, per-brief only that brief.
export const cooldownBlocks = (claim, refId) => !!claim && claim.cooldownUntil >= TODAY && (claim.cooldownScope !== "brief" || !claim.cooldownRef || claim.cooldownRef === refId);

const live = (c) => c && ["invited", "engaged"].includes(c.status) || (c?.status === "claimed" && c.until > Date.now());

// What a Discover card shows, from the point of view of `person`. Brand-internal only.
export function outreachChip(state, creatorId, person) {
  const c = state.claims[creatorId] || { status: "available", delegations: [] };
  const mine = c.ownerId === person.id;
  if (c.needsReassign) return { kind: "unassigned", tone: "warn", label: "Unassigned, in reassignment queue", mine: false, ownerName: null, claim: c, canClaim: false, note: "An Owner or Brand Manager reassigns this creator." };
  if (c.status === "cooldown" && c.cooldownUntil >= TODAY) {
    // Cooldown is per brief or event. It is brand-wide only when the creator chose "Not interested in this brand".
    const scope = c.cooldownScope === "brief" && c.cooldownRef ? "brief" : "brand";
    const ref = [...(state.briefs || []), ...(state.events || [])].find((x) => x.id === c.cooldownRef);
    const until = fmtLong(c.cooldownUntil);
    return scope === "brief"
      ? { kind: "cooldown", scope, cooldownRef: c.cooldownRef, cooldownUntil: c.cooldownUntil, tone: "muted", label: `Declined ${ref?.title || "a brief or event"}, cooling down until ${until}`, mine: false, claim: c, canClaim: true, note: "Inviting to a different brief or event is allowed. The creator can still apply on their own." }
      : { kind: "cooldown", scope, cooldownRef: c.cooldownRef, cooldownUntil: c.cooldownUntil, tone: "muted", label: `Not interested in us, cooling down until ${until}`, mine: false, claim: c, canClaim: false, note: "The creator can still apply on their own." };
  }
  if (live(c)) {
    const who = `${c.ownerName}, ${c.branch}`;
    if (c.status === "engaged") return { kind: "engaged", tone: "info", label: mine ? "Engaged with you" : `Engaged with ${who}`, mine, ownerName: c.ownerName, branch: c.branch, claim: c, canClaim: mine, note: mine ? "" : "Ask the owner, or request a handoff or delegation." };
    return { kind: "contacted", tone: "warn", label: mine ? (c.status === "claimed" ? "Claimed by you" : "Invited by you") : `Being contacted by ${who}`, mine, ownerName: c.ownerName, branch: c.branch, claim: c, canClaim: mine, note: mine ? "" : "Ask the owner, request a handoff, or get notified when free." };
  }
  const m = c.managerContact;
  if (m && m.ownerId !== person.id) {
    const blocked = m.strict && !m.delegatedRefs.length;
    return { kind: "manager", tone: "warn", label: `Manager in contact with ${m.ownerName}, ${m.branch}`, mine: false, ownerName: m.ownerName, branch: m.branch, claim: c, strict: m.strict, delegatedRefs: m.delegatedRefs, canClaim: !blocked, note: blocked ? "Ask for delegation to reach this manager." : "Check with them before you write." };
  }
  if (c.lastOwner) return { kind: "past", tone: "muted", label: `Worked with ${c.lastBranch} before`, mine: false, claim: c, canClaim: true, note: `The previous owner (${c.lastOwner}) gets a courtesy notice.` };
  return { kind: "available", tone: "ok", label: "Available", mine: false, claim: c, canClaim: true, note: "" };
}

// May `person` send outreach for this brief or event right now?
export function canSendOutreach(state, creatorId, person, refId) {
  const chip = outreachChip(state, creatorId, person);
  if (chip.mine) return true;
  if (chip.kind === "manager") return !chip.strict || chip.delegatedRefs.length > 0 && (!refId || chip.delegatedRefs.includes(refId));
  const delegated = (chip.claim.delegations || []).some((d) => d.personId === person.id && d.briefId === refId);
  return delegated;
}
