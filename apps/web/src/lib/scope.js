// Role- and branch-scoped views of the data, plus the "needs your action" lists for Home.
import { creatorById, TODAY } from "./data.js";
import { canDecideApproval, canSeeDeal, brandMay, creatorCan } from "./perms.js";
import { brandSigned, latest, nextAction, releaseFor } from "./deal.js";

export const inBranch = (session, branch) => !session.branch || session.branch === "All branches" || session.branch === branch;

export function brandScope(state, session) {
  const f = (x) => inBranch(session, x.branch);
  return {
    briefs: state.briefs.filter(f),
    events: state.events.filter(f),
    deals: state.deals.filter((d) => canSeeDeal(session, d) && f(d)),
    invites: state.invites.filter(f),
    approvals: state.approvals.filter((a) => (!a.branch || inBranch(session, a.branch)) && canSeeApproval(session, a)),
  };
}
const canSeeApproval = (session, a) => {
  const p = session.person;
  if (["owner", "brand_manager"].includes(p.role)) return true;
  if (p.role === "finance") return a.type === "release";
  if (p.role === "branch_manager") return a.branch === p.branch || a.requesterId === p.id;
  return a.requesterId === p.id || a.ownerId === p.id;
};

export function brandTasks(state, session) {
  const p = session.person;
  const sc = brandScope(state, session);
  const out = [];
  const can = (a) => brandMay(p, a);
  if (can("handleApplications")) {
    sc.briefs.forEach((b) => {
      const n = state.applications.filter((x) => x.briefId === b.id && x.status === "applied").length;
      if (n && (p.role !== "marketing" || b.ownerId === p.id)) out.push({ tone: "info", label: `${n} application${n > 1 ? "s" : ""} to review`, sub: b.title, to: `/brand/briefs/${b.id}` });
    });
    sc.events.forEach((e) => {
      const n = e.attendees.filter((x) => x.status === "pending").length;
      if (n && (p.role !== "marketing" || e.ownerId === p.id)) out.push({ tone: "info", label: `${n} walk-in request${n > 1 ? "s" : ""} to approve`, sub: e.title, to: `/brand/events/${e.id}` });
    });
  }
  state.approvals.filter((a) => canDecideApproval(state, session, a) && inBranch(session, a.branch || "")).forEach((a) => out.push({ tone: "warn", label: a.title, sub: "Waiting for your approval", to: "/brand/approvals" }));
  sc.deals.forEach((d) => {
    const mine = p.role !== "marketing" || d.ownerId === p.id;
    if (d.status === "pending_funding" && p.flags.funder) out.push({ tone: "warn", label: "Needs funding", sub: `${d.title}, ${creatorById(d.creatorId).name}`, to: `/brand/deals/${d.id}` });
    if (d.status === "signing" && p.flags.signatory && !brandSigned(d)) out.push({ tone: "warn", label: "Waiting for your signature", sub: d.title, to: `/brand/deals/${d.id}` });
    if (!mine) return;
    if (d.status === "active") {
      d.deliverables.filter((x) => ["submitted", "under_review"].includes(x.status)).forEach((x) => can("approveDeliverable") && out.push({ tone: "info", label: "Deliverable to review", sub: `${x.title}, ${d.title}`, to: `/brand/deals/${d.id}` }));
      d.deliverables.filter((x) => x.status === "approved" && releaseFor(d, x.milestoneId)?.status === "ready").forEach((x) => can("release") && out.push({ tone: "warn", label: "Ready to release", sub: `${x.title}, ${d.title}`, to: `/brand/deals/${d.id}` }));
      d.deliverables.filter((x) => x.due < TODAY && !["approved", "rejected", "submitted", "under_review"].includes(x.status)).forEach((x) => out.push({ tone: "bad", label: "Deadline missed", sub: `${x.title}, ${d.title}`, to: `/brand/deals/${d.id}` }));
    }
    if (["draft", "negotiating"].includes(d.status) && d.contract.turn === "brand" && !d.contract.pendingApproval && can("draftContract")) out.push({ tone: "info", label: d.status === "draft" ? "Finish the contract draft" : "Creator countered", sub: d.title, to: `/brand/deals/${d.id}` });
    if (d.status === "completed" && !d.reviews.brand && !d.reviews.revealed && can("writeReview")) out.push({ tone: "info", label: "Write your review", sub: d.title, to: `/brand/deals/${d.id}` });
  });
  Object.entries(state.claims).forEach(([cid, c]) => c.needsReassign && ["owner", "brand_manager"].includes(p.role) && out.push({ tone: "warn", label: "Engagement needs a new owner", sub: creatorById(cid).name, to: "/brand/roster" }));
  return out;
}

export function creatorTasks(state, session) {
  const out = [];
  const me = session.creatorId;
  const can = (c) => creatorCan(state, session, c) !== "n";
  if (can("invitesView")) {
    state.invites.filter((i) => i.creatorId === me && i.status === "invited").forEach((i) => out.push({ tone: "info", label: "Invite waiting for a reply", sub: `${i.kind === "event" ? "Event" : "Brief"} ${i.title || i.refId}, from ${i.orgName || "a brand"}`, to: "/creator/invites" }));
  }
  state.deals.filter((d) => d.creatorId === me).forEach((d) => {
    const to = `/creator/deals/${d.id}`;
    if (d.status === "negotiating" && d.contract.turn === "creator" && can("contract")) out.push({ tone: "warn", label: "Contract version to review", sub: d.title, to });
    if (d.status === "signing" && !d.contract.signatures.creator) out.push({ tone: "warn", label: "Ready for your signature", sub: d.title, to });
    if (d.status === "pending_funding") out.push({ tone: "muted", label: "Waiting for the brand to fund", sub: d.title, to });
    if (d.status === "active" && can("payStatus")) d.deliverables.forEach((x) => {
      if (["not_started", "in_progress", "changes_requested"].includes(x.status)) out.push({ tone: x.due < TODAY ? "bad" : "info", label: x.status === "changes_requested" ? "Changes requested" : `Due ${x.due}`, sub: `${x.title}, ${d.title}`, to });
    });
    if (d.status === "completed" && !d.reviews.creator && !d.reviews.revealed && creatorCan(state, session, "review") === "y") out.push({ tone: "info", label: "Leave your review", sub: d.title, to });
  });
  if (!session.isManager) state.confirmations.filter((c) => c.status === "pending").forEach((c) => out.push({ tone: "warn", label: "Manager action waits for you", sub: `${c.by}: ${c.label}`, to: "/creator/activity" }));
  state.collab.requests.filter((r) => r.toId === me && r.status === "pending").forEach((r) => can("network") && out.push({ tone: "info", label: "Collaboration request", sub: `From ${creatorById(r.fromId).name}`, to: "/creator/network" }));
  return out;
}

export { latest, nextAction };
