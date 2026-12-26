// Deal selectors and the pipeline. One deal, one source of truth (design doc section 13).
import { TODAY, inr } from "./data.js";

export const STAGES = ["Engage", "Converse", "Contract", "Fund", "Execute", "Close"];

export const latest = (deal) => deal.contract.versions[deal.contract.versions.length - 1];
export const dealTotal = (deal) => latest(deal).total;
export const milestones = (deal) => latest(deal).milestones;
export const fundedAmount = (deal) => milestones(deal).filter((m) => m.funded).reduce((s, m) => s + m.amount, 0);
export const releasedAmount = (deal) => deal.money?.released ?? deal.releases.filter((r) => r.status === "released").reduce((s, r) => s + r.amount, 0);
export const heldAmount = (deal) => deal.money?.held ?? (deal.settled ? 0 : fundedAmount(deal) - releasedAmount(deal));
export const releaseFor = (deal, milestoneId) => deal.releases.find((r) => r.milestoneId === milestoneId);

export function fundingStatus(deal) {
  if (deal.settled) return deal.settled.toCreator === 0 ? "refunded" : deal.settled.toBrand === 0 ? "released" : "split";
  if (deal.status === "disputed") return "frozen";
  if (deal.money?.refunded && !deal.money.held && !deal.money.released) return "refunded";
  const funded = fundedAmount(deal);
  if (!funded) return "unfunded";
  const rel = releasedAmount(deal);
  if (rel >= dealTotal(deal)) return "released";
  return rel > 0 ? "partially_released" : "held";
}

// Pipeline stage (0..5) of a deal.
export function stageOf(deal) {
  switch (deal.status) {
    case "draft": case "negotiating": case "signing": return 2;
    case "pending_funding": return 3;
    case "active": return 4;
    case "disputed": return 4;
    default: return 5;
  }
}

export const STATUS_LABEL = {
  draft: "Drafting", negotiating: "Negotiating", signing: "Awaiting signatures", pending_funding: "Pending funding",
  active: "Active", disputed: "Disputed", completed: "Completed", closed: "Closed",
};

export function allDeliverablesDone(deal) {
  return deal.deliverables.every((d) => d.status === "approved" || d.status === "rejected");
}
export function allReleased(deal) {
  return milestones(deal).every((m) => releaseFor(deal, m.id)?.status === "released");
}

export function disputeEligibility(deal) {
  if (!["active"].includes(deal.status)) return { ok: false, reason: "A dispute can be raised on an active deal." };
  const rounds = latest(deal).rounds;
  const missed = deal.deliverables.find((d) => !["approved", "rejected"].includes(d.status) && d.due < TODAY);
  if (missed) return { ok: true, reason: `Deadline missed: ${missed.title}` };
  const used = deal.deliverables.find((d) => d.status === "changes_requested" && d.revisionsUsed >= rounds);
  if (used) return { ok: true, reason: `Revision rounds used up: ${used.title}` };
  return { ok: false, reason: "Disputes open only after the included revision rounds are used or a deadline is missed." };
}

// What happens next, from the point of view of each side.
export function nextAction(deal) {
  const c = deal.contract;
  switch (deal.status) {
    case "draft":
      return c.pendingApproval ? { who: "brand", text: "Waiting for internal approval before the version goes to the creator." } : { who: "brand", text: "Finish the draft and send it to the creator." };
    case "negotiating":
      return c.turn === "creator" ? { who: "creator", text: "Review the version: accept it or counter with changes." } : { who: "brand", text: "Review the creator's counter: accept it, or edit and send a new version." };
    case "signing": {
      const miss = [];
      if (!c.signatures.creator) miss.push("creator");
      if (!brandSigned(deal)) miss.push("brand");
      return { who: miss.length === 2 ? "both" : miss[0], text: `Waiting for signature: ${miss.join(" and ")}.` };
    }
    case "pending_funding":
      return { who: "brand", text: "Finance or an authorized funder places the protected payment hold." };
    case "active": {
      const sub = deal.deliverables.find((d) => ["submitted", "under_review"].includes(d.status));
      if (sub) return { who: "brand", text: `Review "${sub.title}".` };
      const pendingRel = deal.releases.find((r) => r.status === "awaiting_second");
      if (pendingRel) return { who: "brand", text: "A second approver releases the milestone." };
      const apprUnreleased = deal.deliverables.find((d) => d.status === "approved" && releaseFor(deal, d.milestoneId)?.status !== "released");
      if (apprUnreleased) return { who: "brand", text: `Release the milestone for "${apprUnreleased.title}".` };
      const todo = deal.deliverables.find((d) => ["not_started", "in_progress", "changes_requested"].includes(d.status));
      if (todo) return { who: "creator", text: `${todo.status === "changes_requested" ? "Resubmit" : "Submit"} "${todo.title}"${todo.due ? `, due ${todo.due}` : ""}.` };
      return { who: "brand", text: "All deliverables are resolved. Mark the deal complete." };
    }
    case "disputed":
      return { who: "both", text: "Funds are frozen while the dispute is resolved." };
    case "completed":
      return { who: "both", text: deal.reviews.revealed ? "Reviews revealed." : "Both sides leave feedback. Reviews are revealed together." };
    default:
      return { who: "both", text: "Closed." };
  }
}

export function brandSigned(deal) {
  const sigs = deal.contract.signatures.brand;
  if (!sigs.length) return false;
  const total = dealTotal(deal);
  const first = sigs[0];
  return !(first.limit != null && total > first.limit) || sigs.length >= 2;
}

// The AI mediator: reads submissions, deadlines, chat and evidence, scores both sides.
export function aiMediate(deal, thread) {
  const subs = deal.deliverables.reduce((n, d) => n + d.submissions.length, 0);
  const overdueNoSub = deal.deliverables.some((d) => d.due < TODAY && d.submissions.length === 0 && !["approved", "rejected"].includes(d.status));
  const exhausted = deal.deliverables.some((d) => d.status === "changes_requested" && d.revisionsUsed >= latest(deal).rounds);
  const creatorMsgs = (thread?.messages || []).filter((m) => m.from === "creator").length;
  const brandMsgs = (thread?.messages || []).filter((m) => m.from === "brand").length;
  const ev = deal.dispute.evidence;
  let creator = 50 + (subs ? 22 : 0) + (creatorMsgs > 1 ? 8 : 0) + (ev.creator.length ? 10 : 0) - (overdueNoSub ? 28 : 0);
  let brand = 58 + (brandMsgs > 1 ? 8 : 0) + (ev.brand.length ? 10 : 0) - (subs && !exhausted ? 14 : 0) - (exhausted ? 10 : 0);
  creator = Math.max(5, Math.min(98, creator));
  brand = Math.max(5, Math.min(98, brand));
  const diff = creator - brand;
  let creatorPct = 50;
  let summary;
  if (overdueNoSub && !subs) { creatorPct = 0; summary = "No submission was made by the deadline. The held amount returns to the brand."; }
  else if (diff >= 15) { creatorPct = 100; summary = "The creator delivered against the contract and the brand did not complete review. Release to the creator."; }
  else if (diff <= -15) { creatorPct = 0; summary = "The deliverable does not meet the acceptance criteria and rounds were used. Refund the brand."; }
  else { creatorPct = Math.max(20, Math.min(80, Math.round(50 + diff))); summary = "Both sides share responsibility. A split follows the work delivered."; }
  const amount = heldAmount(deal);
  const confidence = Math.abs(diff) >= 15 ? "high" : "low";
  return { scores: { creator, brand }, creatorPct, confidence, summary, amount, auto: confidence === "high" && amount < 300000 };
}

export const money = inr;
