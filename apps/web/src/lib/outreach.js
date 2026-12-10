// Outreach ownership (design doc section 5): one relationship owner per (Brand, Creator).
import { TODAY } from "./data.js";

const live = (c) => c && ["invited", "engaged"].includes(c.status) || (c?.status === "claimed" && c.until > Date.now());

// What a Discover card shows, from the point of view of `person`. Brand-internal only.
export function outreachChip(state, creatorId, person) {
  const c = state.claims[creatorId] || { status: "available", delegations: [] };
  const mine = c.ownerId === person.id;
  if (c.needsReassign) return { kind: "unassigned", tone: "warn", label: "Unassigned, in reassignment queue", mine: false, ownerName: null, claim: c, canClaim: false, note: "A Brand Manager or Branch Manager reassigns this creator." };
  if (c.status === "cooldown" && c.cooldownUntil >= TODAY) return { kind: "cooldown", tone: "muted", label: `Declined us, cooling down until ${c.cooldownUntil}`, mine: false, claim: c, canClaim: false, note: "The creator can still apply on their own." };
  if (live(c)) {
    const who = `${c.ownerName}, ${c.branch}`;
    if (c.status === "engaged") return { kind: "engaged", tone: "info", label: mine ? "Engaged with you" : `Engaged with ${who}`, mine, ownerName: c.ownerName, branch: c.branch, claim: c, canClaim: mine, note: mine ? "" : "Ask the owner, or request a handoff or delegation." };
    return { kind: "contacted", tone: "warn", label: mine ? (c.status === "claimed" ? "Claimed by you" : "Invited by you") : `Being contacted by ${who}`, mine, ownerName: c.ownerName, branch: c.branch, claim: c, canClaim: mine, note: mine ? "" : "Ask the owner, request a handoff, or get notified when free." };
  }
  if (c.lastOwner) return { kind: "past", tone: "muted", label: `Worked with ${c.lastBranch} before`, mine: false, claim: c, canClaim: true, note: `The previous owner (${c.lastOwner}) gets a courtesy notice.` };
  return { kind: "available", tone: "ok", label: "Available", mine: false, claim: c, canClaim: true, note: "" };
}

// May `person` send outreach for this brief or event right now?
export function canSendOutreach(state, creatorId, person, refId) {
  const chip = outreachChip(state, creatorId, person);
  if (chip.mine) return true;
  const delegated = (chip.claim.delegations || []).some((d) => d.personId === person.id && d.briefId === refId);
  return delegated;
}
