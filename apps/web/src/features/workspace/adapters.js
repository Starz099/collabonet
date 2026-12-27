// Pure mapping from API responses to the shapes the workspace pages render. No fetching here.
import { termsExtrasBody, termsExtrasFromApi } from "../deal-room/terms.js";

export const PLATFORM_LABEL = { instagram: "Instagram", youtube: "YouTube", tiktok: "TikTok", x: "X", linkedin: "LinkedIn", facebook: "Facebook", twitch: "Twitch", snapchat: "Snapchat", pinterest: "Pinterest", podcast: "Podcast", blog: "Blog", other: "Other" };
export const platformKey = (label) => Object.keys(PLATFORM_LABEL).find((k) => PLATFORM_LABEL[k] === label) || String(label).toLowerCase();
const num = (v) => (v == null || v === "" ? 0 : Number(v));
const limit = (v) => (v == null ? Infinity : Number(v));
// Calendar day in the viewer's time zone, as YYYY-MM-DD.
export const dateOf = (ts) => {
  if (!ts) return "";
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return "";
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const title = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1).replace(/_/g, " ") : "");

// ---------------------------------------------------------------- creators
export function creator(row, extra = {}) {
  const platforms = (row.platforms || []).map((p) => [PLATFORM_LABEL[p.platform] || title(p.platform), num(p.followers)]);
  return {
    id: row.id, name: row.display_name || row.name || "Creator", handle: row.handle ? `@${row.handle}` : "",
    city: row.city || "", genres: row.genres || [], platforms, rates: {}, floor: 0,
    rating: row.rating != null ? Number(row.rating) : 0, deals: num(row.review_count), verified: row.verification_status === "verified",
    bio: row.bio || row.headline || "", headline: row.headline || "", languages: row.languages || [],
    outreachStatus: row.outreach_status, ...extra,
  };
}

// Extra discovery facts for Discover filters and the Media Kit drawer, keyed by creator id.
export function discoveryProfile(row) {
  const metrics = {}, accounts = {};
  for (const p of row.platforms || []) {
    const label = PLATFORM_LABEL[p.platform] || title(p.platform);
    accounts[label] = p.verified ? "verified" : "connected";
    metrics[label] = { er: p.engagement_rate != null ? Number(p.engagement_rate) : undefined, views: p.average_views != null ? num(p.average_views) : undefined };
  }
  const langs = (row.languages || []).map((l) => ({ en: "English", hi: "Hindi", mr: "Marathi", ta: "Tamil", te: "Telugu", bn: "Bengali" }[l] || l));
  return { langs, accounts, metrics, portfolio: (row.portfolio || []).map((p) => p.title) };
}

// ---------------------------------------------------------------- campaigns
export function brief(row) {
  return {
    id: row.id, title: row.title, description: row.description || "", orgName: row.organization_name,
    branch: row.branch || "Org-wide", branchId: row.branch_id, ownerId: row.owner_member_id, ownerName: row.owner_name,
    status: row.status, audience: row.audience || "open", budget: num(row.budget_amount), cap: num(row.budget_cap), currency: row.currency,
    deadline: dateOf(row.deadline), genre: (row.genres || [])[0] || "", genres: row.genres || [],
    platforms: (row.platforms || []).map((p) => PLATFORM_LABEL[p] || title(p)),
    deliverables: (row.deliverables || []).map((d) => d.title).join(", "), deliverableItems: row.deliverables || [],
    needed: row.required_creator_count || 1, approvalId: row.approval_request_id,
  };
}

const REG_STATUS = { pending_approval: "pending", confirmed: "confirmed", attended: "confirmed", rejected: "rejected", cancelled: "cancelled", no_show: "rejected" };
export function event(row) {
  return {
    id: row.id, title: row.title, description: row.description || "", orgName: row.organization_name,
    mode: row.mode === "walk_in" ? "walkin" : "invite", branch: row.branch || "Org-wide", branchId: row.branch_id,
    ownerId: row.owner_member_id, ownerName: row.owner_name, status: row.status, date: dateOf(row.starts_at),
    startsAt: row.starts_at, endsAt: row.ends_at, venue: [row.venue_name, row.city].filter(Boolean).join(", "),
    capacity: row.capacity, approval: !!row.requires_approval, paid: !!row.is_paid,
    confirmedCount: num(row.confirmed_count), approvalId: row.approval_request_id, canDecideWalkins: !!row.can_decide_walkins,
    attendees: (row.registrations || []).map((r) => ({ creatorId: r.creator_id, registrationId: r.id, status: REG_STATUS[r.status] || r.status, via: r.via === "walk_in" ? "walkin" : "invite" })),
  };
}

export function invite(row, branchOf = () => "") {
  return {
    id: row.id, creatorId: row.creator_id, kind: row.target, refId: row.brief_id || row.event_id, title: row.campaign_title,
    orgName: row.organization_name, fromName: row.contact_name, branch: branchOf(row.brief_id || row.event_id),
    status: row.status, sentAt: row.sent_at, expires: dateOf(row.expires_at), message: row.message || "", threadId: row.thread_id,
    cooldownDays: row.cooldown_days,
  };
}

export function application(row) {
  return {
    id: row.id, creatorId: row.creator_id, creatorName: row.creator_name, briefId: row.brief_id, briefTitle: row.brief_title,
    orgName: row.organization_name, pitch: row.pitch, rate: num(row.proposed_rate), status: row.status, at: row.created_at,
    by: row.submitted_via_manager_id ? "Manager" : "creator", threadId: row.thread_id,
  };
}

// Outreach ownership per creator, in the shape lib/outreach.js reads.
export function claims(rel, creatorIds) {
  const out = {};
  const base = () => ({ status: "available", ownerId: null, delegations: [], watchers: [] });
  for (const id of creatorIds) out[id] = base();
  for (const p of rel?.past || []) {
    out[p.creator_id] = { ...(out[p.creator_id] || base()), lastOwner: p.last_owner_name, lastBranch: p.last_branch };
  }
  for (const k of rel?.cooldowns || []) {
    const cur = out[k.creator_id] || base();
    const until = dateOf(k.until);
    if (!cur.cooldownUntil || until > cur.cooldownUntil) {
      out[k.creator_id] = { ...cur, status: "cooldown", cooldownUntil: until, cooldownScope: "brief", cooldownRef: k.brief_id || k.event_id };
    }
  }
  for (const c of rel?.claims || []) {
    const cur = out[c.creator_id] || base();
    out[c.creator_id] = {
      ...cur, status: c.state, ownerId: c.owner_member_id, ownerName: c.owner_name, branch: c.branch || "Org",
      until: c.claim_expires_at ? Date.parse(c.claim_expires_at) : undefined,
      delegations: (c.delegations || []).map((d) => ({ briefId: d.brief_id || d.event_id, personId: d.delegate_member_id, name: d.name })),
      watchers: c.watchers || [], needsReassign: !!c.needs_reassignment,
    };
  }
  for (const m of rel?.manager_contacts || []) {
    out[m.creator_id] = {
      ...(out[m.creator_id] || base()),
      managerContact: { ownerId: m.owner_member_id, ownerName: m.owner_name, branch: m.branch || "Org", strict: m.mode === "strict", delegatedRefs: m.delegated_refs || [] },
    };
  }
  return out;
}

// ---------------------------------------------------------------- disputes and reviews
const DISPUTE_STATUS = { pending_confirmation: "pending", evidence_open: "evidence", ai_review: "evidence", awaiting_responses: "recommended", panel_review: "panel", resolved: "resolved" };
const ANSWER = { accept: true, reject: false };
const OUTCOME_SHARE = { creator_favor: 100, brand_favor: 0 };
const answer = (v) => ANSWER[v] ?? null;

export function dispute(row) {
  if (!row) return null;
  const evidence = { brand: [], creator: [] };
  for (const e of row.evidence || []) {
    evidence[e.party]?.push({ id: e.id, text: e.statement || e.url || "", by: (e.submitted_by_name || "") + (e.via_manager ? " (Manager)" : ""), at: e.created_at });
  }
  const a = row.assessment;
  const res = row.resolution;
  const amount = row.amount_in_dispute == null ? null : num(row.amount_in_dispute);
  return {
    id: row.id, apiStatus: row.status, status: DISPUTE_STATUS[row.status] || row.status, side: row.raised_by_party,
    reason: row.summary || "", kind: row.reason, hidden: row.can_view_details === false, amount,
    requestedBy: row.requested_by_name || "", requestedAt: row.requested_at, closesAt: row.evidence_closes_at || null,
    evidence,
    ai: a ? {
      scores: { creator: num(a.creator_score), brand: num(a.brand_score) }, summary: a.rationale || "",
      creatorPct: a.recommended_creator_share != null ? Number(a.recommended_creator_share) : OUTCOME_SHARE[a.recommended_outcome] ?? 50,
      amount: amount ?? 0, confidence: Number(a.confidence) >= 0.8 ? "high" : "low", auto: !!a.auto_eligible,
    } : null,
    decisions: { brand: answer(row.responses?.brand), creator: answer(row.responses?.creator) },
    outcome: res ? { toCreator: num(res.creator_amount), toBrand: num(res.brand_refund_amount) } : null,
    approvalRequestId: row.approval_request_id || null,
  };
}

// The caller's own review is always full; the other side's is { hidden: true } until the cycle is revealed.
const review = (r) => (!r ? null : r.rating == null ? { hidden: true } : { rating: Number(r.rating), text: r.body || "", at: r.submitted_at, by: r.by || "" });
export function reviews(row) {
  return { brand: review(row?.brand), creator: review(row?.creator), revealed: !!row?.revealed, closesAt: row?.closes_at || null };
}

// ---------------------------------------------------------------- deals
const DEAL_STATUS = { pending_signature: "signing", cancelled: "closed" };
const RELEASE_STATUS = { paid: "released", approved: "released", processing: "released", pending_second_approval: "awaiting_second", requested: "awaiting_second", cancelled: "cancelled", failed: "cancelled" };
const CAPACITY = { creator: "Creator", manager_delegated: "Manager with delegated signing, on behalf of creator", authorized_signatory: "Authorized signatory", second_signatory: "Second signatory, above signing limit" };

function versionOf(v, payee) {
  const items = [...(v.deliverables || [])].sort((a, b) => a.position - b.position);
  const ms = [...(v.milestones || [])].sort((a, b) => a.position - b.position);
  const deliverables = items.map((d) => ({ id: `DL-${d.position}`, contractId: d.id, title: d.title, due: dateOf(d.due_at), milestoneRef: d.milestone_id }));
  return {
    v: v.version_no, id: v.id, status: v.status, by: v.authored_by_party, at: v.sent_at || v.accepted_at || v.signed_at,
    total: num(v.total_amount), rounds: v.revision_rounds_included, contentHash: v.content_hash, payee,
    deliverables, note: "", ...termsExtrasFromApi(v),
    milestones: ms.map((m) => ({ id: m.id, label: m.title, amount: num(m.amount), deliverableId: deliverables.find((d) => d.milestoneRef === m.id)?.id, funded: false })),
  };
}

export function deal(w) {
  const payee = w.party === "creator" ? "Your verified payout account" : "Creator's verified payout account";
  const versions = (w.versions || []).map((v) => versionOf(v, payee));
  if (!versions.length) versions.push({ v: 0, id: null, status: "none", by: "brand", at: w.created_at, total: num(w.total_amount), rounds: 2, deliverables: [], milestones: [], payee, note: "" });
  const current = versions.find((v) => v.id === w.current_version_id) || versions[versions.length - 1];
  const held = (w.holds || []).filter((h) => ["held", "partially_released", "released", "frozen"].includes(h.status));
  const heldTotal = held.reduce((n, h) => n + num(h.amount), 0);
  const releasesByMilestone = {};
  for (const r of w.releases || []) releasesByMilestone[r.milestone_id] = r;

  // Signed deals run on the live milestones and deliverables created at signing.
  const live = (w.milestones || []).length > 0;
  const deliverables = (w.deliverables || []).map((d) => {
    const subs = d.submissions || [];
    return {
      id: d.id, title: d.title, due: dateOf(d.due_at), status: d.status, criteria: d.acceptance_criteria,
      milestoneId: d.milestone_id, revisionsUsed: d.revisions_used || 0, rounds: d.rounds_included,
      approvedBy: d.approved_by_name, approvedById: d.approved_by_member_id, latestSubmissionId: subs.length ? subs[subs.length - 1].id : null,
      submissions: subs.map((s) => ({ id: s.id, link: s.link_url, note: s.note || "", at: s.submitted_at, by: s.submitted_by_name + (s.via_manager ? " (Manager)" : "") })),
      comments: subs.filter((s) => s.decision === "changes_requested").map((s) => ({ id: `c-${s.id}`, by: s.reviewed_by_name, text: s.comments || "Please revise.", t: s.reviewed_at })),
    };
  });
  if (live) {
    let covered = 0;
    current.milestones = (w.milestones || []).map((m) => {
      covered += num(m.amount);
      // Holds fund milestones in order (POST /deals/{id}/fund), so a milestone is funded once the
      // running milestone total fits inside the held amount.
      const funded = held.some((h) => h.milestone_id === m.id) || covered <= heldTotal;
      return { id: m.id, label: m.title, amount: num(m.amount), deliverableId: deliverables.find((d) => d.milestoneId === m.id)?.id, funded, status: m.status };
    });
  }
  const releases = [];
  for (const m of current.milestones) {
    const r = releasesByMilestone[m.id];
    if (r) releases.push({ id: r.id, milestoneId: m.id, amount: num(r.amount), status: RELEASE_STATUS[r.status] || r.status, approverId: r.requested_by_member_id, approverName: r.requested_by_name, requestedBy: r.requested_by_name, releasedBy: r.second_approver_name ? `${r.requested_by_name} and ${r.second_approver_name}` : r.requested_by_name, at: r.paid_at || r.created_at });
    else if (live && (m.status === "ready_for_release" || deliverables.some((d) => d.milestoneId === m.id && d.status === "approved"))) {
      const d = deliverables.find((x) => x.milestoneId === m.id);
      releases.push({ id: `ready-${m.id}`, milestoneId: m.id, amount: m.amount, status: "ready", approverId: d?.approvedById, approverName: d?.approvedBy });
    }
  }

  const disputeRow = dispute(w.dispute);
  const sigs = (w.signatures || []).filter((s) => s.version_id === (w.signed_version_id || current.id));
  const creatorSig = sigs.find((s) => s.party === "creator");
  const brandSigs = sigs.filter((s) => s.party === "brand");
  const signed = current.status === "signed";
  // A brand signature on an accepted, unsigned version that the creator also signed means a second signatory is needed.
  const needsSecond = !signed && current.status === "accepted" && creatorSig && brandSigs.length === 1;
  let status = DEAL_STATUS[w.status] || w.status;
  const draftish = ["draft", "internal_rejected", "pending_internal_approval", "none"].includes(current.status);
  if (status === "negotiating" && draftish && versions.filter((v) => v.status !== "withdrawn").length <= 1) status = "draft";
  const turn = status === "draft" ? "brand"
    : current.status === "sent" ? (current.by === "brand" ? "creator" : "brand")
    : ["changes_requested", "draft", "internal_rejected"].includes(current.status) ? current.by : null;

  return {
    id: w.id, createdAt: w.created_at, number: w.deal_number, creatorId: w.creator_id, creatorName: w.creator_name, orgId: w.org_id, orgName: w.organization_name,
    title: w.title, branch: w.branch || "Org-wide", branchId: w.branch_id, ownerId: w.owner_member_id, ownerName: w.owner_name,
    backupName: w.backup_owner_name || "None named", threadId: w.thread_id, party: w.party,
    participants: (w.participants || []).filter((p) => p.party === "brand" && p.org_member_id).map((p) => p.org_member_id),
    source: { kind: w.source, refId: w.source_brief_id || w.source_event_id, title: w.source_title || w.title },
    status, apiStatus: w.status, fundingStatus: w.funding_status,
    fundMode: held.some((h) => h.milestone_id) ? "milestone" : "full", managerOnDeal: [],
    canViewTerms: w.can_view_terms, canViewPayments: w.can_view_payments,
    confidential: !!w.contract_confidential, restricted: !!w.contract_restricted,
    contract: {
      versions: versions.filter((v) => v.status !== "withdrawn" || v === current), turn,
      pendingApproval: current.status === "pending_internal_approval", accepted: ["accepted", "signed"].includes(current.status), locked: signed,
      currentVersionId: current.id,
      signatures: {
        creator: creatorSig ? { by: creatorSig.signer_name, capacity: CAPACITY[creatorSig.capacity] || creatorSig.capacity, at: creatorSig.signed_at } : null,
        brand: brandSigs.map((s, i) => ({ by: s.signer_name, capacity: CAPACITY[s.capacity] || s.capacity, at: s.signed_at, limit: i === 0 && needsSecond ? 0 : null })),
      },
      changeRequests: [],
    },
    deliverables, releases, dispute: disputeRow, reviews: reviews(w.reviews), settled: disputeRow?.outcome ? { ...disputeRow.outcome } : null,
    completedAt: w.completed_at,
    money: w.money ? { paidIn: num(w.money.held_in), released: num(w.money.released_out), refunded: num(w.money.refunded_out), held: num(w.money.balance) } : null,
  };
}

// ---------------------------------------------------------------- approvals, audit, calendar, team
const APPROVAL_TYPE = { brief_publish: "publish", event_publish: "publish", contract_send: "contract", release_second_approval: "release", second_signatory: "contract" };
const APPROVAL_LABEL = { brief_publish: "Publish brief", event_publish: "Publish event", contract_send: "Approve contract", release_second_approval: "Second approval: release" };
export function approval(row) {
  const isDispute = row.subject_type === "dispute";
  const label = isDispute ? "Confirm dispute" : APPROVAL_LABEL[row.type] || title(row.type);
  return {
    id: row.id, type: isDispute ? "dispute" : APPROVAL_TYPE[row.type] || "publish", apiType: row.type, subjectType: row.subject_type, status: row.status,
    refId: row.deal_id || row.subject_id, subjectId: row.subject_id, dealId: row.deal_id,
    title: `${label}: ${row.subject_title || ""}`.trim(), detail: row.reason || "",
    amount: num(row.amount), branch: row.branch || "", requesterId: row.requested_by_member_id, requesterName: row.requested_by_name,
    decidedBy: row.decided_by_name, at: row.created_at, canDecide: !!row.can_decide,
  };
}

const ACTION_TEXT = {
  "deal.created": "Opened the deal", "deal.completed": "Marked the deal complete", "contract.sent": "Sent a contract version",
  "deliverable.submitted": "Submitted a deliverable", "invitation.sent": "Sent an invite", "brief.drafted": "Drafted a brief",
  "brief.published": "Published a brief", "brief.publish_requested": "Asked to publish a brief", "brief.closed": "Closed a brief",
  "event.drafted": "Drafted an event", "event.published": "Published an event", "event.publish_requested": "Asked to publish an event",
  "event.cancelled": "Cancelled an event", "event.joined": "Joined an event", "application.submitted": "Applied to a brief",
  "application.withdrawn": "Withdrew an application", "application.accepted": "Accepted an application", "application.rejected": "Rejected an application",
  "registration.confirmed": "Confirmed a walk-in spot", "registration.rejected": "Rejected a walk-in request",
  "payment.hold_placed": "Placed a protected payment hold", "release.paid": "Released a milestone payment",
  "release.second_approval_requested": "Requested a second approval for a release", "approval.approved": "Approved a request",
  "approval.rejected": "Rejected a request", "collab.requested": "Sent a collaboration request", "collab.accepted": "Accepted a collaboration request",
  "collab.declined": "Declined a collaboration request", "manager.updated": "Changed a manager's scope", "manager.revoked": "Revoked a manager",
  "dispute.requested": "Asked to raise a dispute", "dispute.raised": "Raised a dispute", "dispute.cancelled": "Cancelled a dispute request",
  "dispute.evidence_added": "Added dispute evidence", "dispute.ai_assessed": "Closed the evidence window for AI mediation",
  "dispute.responded": "Answered the AI mediator's recommendation", "dispute.resolved": "Applied the dispute outcome", "review.submitted": "Submitted a review",
  "member.invited": "Invited a team member", "member.role_changed": "Changed a team member's role", "member.suspended": "Suspended a team member",
  "member.reactivated": "Reactivated a team member", "member.offboarded": "Offboarded a team member", "member.staff_created": "Added an employee",
  "member.updated": "Edited a team member", "member.authority_changed": "Changed a team member's authority",
  "member.override_added": "Gave a team member personal access", "member.override_revoked": "Revoked a team member's personal access",
  "branch.created": "Created a branch", "branch.updated": "Edited a branch", "branch.archived": "Archived a branch",
  "budget.set": "Set a budget", "budget.updated": "Changed a budget", "budget.archived": "Archived a budget",
  "role.created": "Created a custom role", "outreach.reassigned": "Reassigned a creator relationship", "manager.invited": "Invited a manager",
  "payout.changed": "Changed the payout account", "access.requested": "Asked the creator for access",
  "access.approved": "Approved an access request", "access.denied": "Denied an access request",
  "manager.accepted": "Accepted the manager invite", "manager.declined": "Declined the manager invite",
  "manager.override_added": "Added a manager override", "manager.override_removed": "Ended a manager override",
  "manager_action.queued": "Sent an action for the creator's approval", "manager_action.approved": "Approved a manager's action",
  "manager_action.failed": "Approved a manager's action, which could not be done", "manager_action.rejected": "Rejected a manager's action",
  "manager_action.cancelled": "Withdrew an action waiting for approval", "creator_role.created": "Created a manager role",
  "creator_role.updated": "Edited a manager role", "creator_role.archived": "Archived a manager role",
};
const CAPACITY_LABEL = { brand_member: "Brand member", manager_on_behalf: "Manager", self: "Creator", platform_staff: "CollaboNet staff", system: "System", ai: "AI" };
export function auditEntry(row) {
  return {
    id: String(row.id), t: row.occurred_at, dealId: row.deal_id, actor: row.actor_name || "CollaboNet",
    role: CAPACITY_LABEL[row.actor_capacity] || row.actor_capacity, onBehalfOf: row.on_behalf_of_creator || null,
    byManager: row.by_manager ?? row.actor_capacity === "manager_on_behalf", text: ACTION_TEXT[row.action] || title(row.action.replace(".", " ")),
    managerId: row.manager_id || null, label: row.label || null, detail: row.metadata?.label || null,
  };
}

export function task(row, persona, ownerId) {
  const d = new Date(row.starts_at);
  const time = row.all_day ? "" : `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  return { id: row.id, title: row.title, date: dateOf(row.starts_at), time, note: row.description || "", persona, ownerId };
}

export function person(row, authority) {
  const scope = row.branch ? "branch" : "org";
  return {
    id: row.member_id, key: row.member_id, name: row.name, role: row.role || row.role_key || "Member",
    roleLabel: row.role || row.role_key || "Member", scope,
    branch: row.branch || row.home_branch || undefined,
    flags: { signatory: !!authority?.is_authorized_signatory, funder: !!authority?.is_funder },
    limits: { approval: authority ? limit(authority.approval_limit) : 0, signing: authority ? limit(authority.signing_limit) : 0, release: authority ? limit(authority.release_limit) : 0 },
  };
}

export function manager(row) {
  return {
    key: row.id, id: row.id, name: row.name || row.invited_email, email: row.invited_email || "", role: row.role, roleId: row.role_id,
    status: row.status, accessEndsAt: row.access_ends_at || null, inviteExpiresAt: row.invite_expires_at || null,
    toggles: { amounts: !!row.sees_amounts, earnings: !!row.sees_earnings, disputes: !!row.sees_disputes, delegatedSigning: !!row.delegated_signing_enabled, signCap: row.delegated_signing_cap != null ? Number(row.delegated_signing_cap) : 100000, askFirst: !!row.ask_me_first },
  };
}

// Team & Access rows. A member may hold any number of custom roles; `role` is the first for display.
export function member(row) {
  const roles = row.custom_roles || [];
  return { id: row.member_id, name: row.name, role: row.role || row.role_key || "No access yet",
           roles, branch: row.branch || row.home_branch || "All branches",
           customRole: roles[0]?.name || null, customRoleId: roles[0]?.id || null,
           status: row.status || "active", isOwner: !!row.is_owner };
}

// UI permission keys (the Team page checkboxes) -> API permission keys. A UI key reads back as
// checked when its first API key is granted.
export const PERM_KEYS = {
  manageTeam: ["brand.members.manage", "brand.team.view"], setLimits: ["brand.budgets.set"], editPortfolio: ["brand.portfolio.edit"],
  discover: ["brand.creators.discover"], claimInvite: ["brand.outreach.claim_invite"], draftBrief: ["brand.briefs.draft", "brand.events.draft"],
  publishBrief: ["brand.briefs.publish", "brand.events.publish"], handleApplications: ["brand.applications.decide"],
  chat: ["brand.chat.participate", "brand.chat.view"], draftContract: ["brand.contracts.draft_send", "brand.deals.view"],
  signContract: ["brand.contracts.sign", "brand.deals.view"], fund: ["brand.payments.hold", "brand.deals.view"],
  approveDeliverable: ["brand.deliverables.approve", "brand.deals.view"], release: ["brand.payments.release", "brand.deals.view"],
  raiseDispute: ["brand.disputes.raise", "brand.deals.view"], resolveDispute: ["brand.disputes.decide_outcome", "brand.deals.view"],
  writeReview: ["brand.reviews.write", "brand.deals.view"], viewPayments: ["brand.payments.view_amounts", "brand.payments.view_summary", "brand.deals.view"],
  exportData: ["brand.data.export_roster"], viewAudit: ["brand.audit.view"],
};
export const apiPermissions = (uiKeys) => [...new Set((uiKeys || []).flatMap((k) => PERM_KEYS[k] || []))];
export function uiPermissions(apiKeys) {
  const granted = new Set(apiKeys || []);
  return Object.keys(PERM_KEYS).filter((k) => granted.has(PERM_KEYS[k][0]));
}
export const customRole = (row) => ({ id: row.id, name: row.name, description: row.description || "", perms: uiPermissions(row.permissions) });

// ---------------------------------------------------------------- creator settings
// The cooling-off shows only while the new primary account is not usable yet.
export function payout(row, now = Date.now()) {
  if (!row) return { account: "Not set up", cooldownUntil: null };
  const account = [row.provider === "demo_psp" ? "Demo bank" : row.provider, row.account_mask].filter(Boolean).join(" ");
  const from = row.usable_from ? Date.parse(row.usable_from) : NaN;
  return { account, cooldownUntil: from > now ? dateOf(row.usable_from) : null };
}

// "HDFC Bank 4821", "HDFC Bank •• 4821" or "HDFC Bank ****4821" -> the payout-account request fields, or null.
export function payoutInput(text) {
  const m = String(text || "").trim().match(/^(.*\D)?(\d{4})$/u);
  if (!m) return null;
  const bank = (m[1] || "").replace(/[^\p{L}\p{N})]+$/u, "").trim();
  if (!/\p{L}/u.test(bank) || bank.length > 60) return null;
  return { bank_name: bank, account_last4: m[2] };
}

// A manager's request for one permission. The label is the catalog's description of the key.
export const accessRequest = (row) => {
  const label = row.label || row.permission_key || row.item || "Access";
  return {
    id: row.id, permissionKey: row.permission_key || null, label, module: row.module || null, reason: row.reason || "",
    dealId: row.deal_id || null, dealTitle: row.deal_title || null, item: row.deal_title ? `${label} on ${row.deal_title}` : label,
    by: row.requested_by_name, at: row.created_at, status: row.status, decidedBy: row.decided_by_name || null,
    decidedAt: row.decided_at || null, validUntil: row.valid_until || null,
  };
};

// An "Ask me first" request from GET /creators/{id}/manager-actions.
export const managerAction = (row) => ({
  id: row.id, managerId: row.manager_id, by: row.manager_name, permissionKey: row.permission_key, permissionLabel: row.label,
  label: row.summary || row.label, dealId: row.deal_id || null, dealTitle: row.deal_title || null, status: row.status,
  at: row.created_at, expiresAt: row.expires_at, decidedBy: row.decided_by_name || null, decidedAt: row.decided_at || null,
  note: row.decision_note || "", result: row.result || null,
});

// GET /creators/{id}/manager-context: who the caller acts as, and what their role leaves locked.
export const managerContext = (row) => (row ? {
  owner: !!row.owner, actingAs: row.acting_as, managerId: row.manager_id || null, role: row.role || null,
  askMeFirst: !!row.ask_me_first, accessEndsAt: row.access_ends_at || null, pending: Number(row.pending_actions) || 0,
  allowed: row.allowed || [], dealAllowed: row.deal_allowed || [], locked: row.locked || [],
} : null);

// The manager's own team entry when GET /team is not in their role: only what the context tells.
export const managerFromContext = (c) => ({
  key: c.managerId, id: c.managerId, name: "", email: "", role: c.role?.name || "", roleId: c.role?.id || null, status: "active",
  accessEndsAt: c.accessEndsAt, inviteExpiresAt: null,
  toggles: { amounts: false, earnings: false, disputes: false, delegatedSigning: false, signCap: 0, askFirst: c.askMeFirst },
});

// Rates object keyed by a readable label ("Reel", "YouTube video"), with the API rows kept for saving.
export function rates(rows) {
  const byType = {};
  for (const r of rows || []) (byType[r.deliverable_type.toLowerCase()] ||= []).push(r);
  const out = {}, source = {};
  for (const r of rows || []) {
    const many = byType[r.deliverable_type.toLowerCase()].length > 1;
    // Rows that share a deliverable differ by platform (case aside); the platform-less one is "any platform".
    const label = !many ? title(r.deliverable_type) : r.platform ? `${PLATFORM_LABEL[r.platform] || r.platform} ${r.deliverable_type}` : `${title(r.deliverable_type)} (any platform)`;
    out[label] = num(r.amount);
    source[label] = r;
  }
  return { rates: out, source };
}

export function collab(network, me) {
  const requests = (network?.requests || []).map((r) => ({ id: r.id, fromId: r.from_creator_id, toId: r.to_creator_id, text: r.message ? `${r.title}: ${r.message}` : r.title, status: r.status === "requested" ? "pending" : r.status, at: r.created_at, threadId: r.thread_id }));
  return {
    requests, connections: (network?.connections || []).map((c) => c.id),
    collabs: (network?.collaborations || []).map((x) => ({ id: x.id, withId: x.with_creator_id, title: x.title, status: x.status, at: x.started_at, threadId: x.thread_id })),
    me,
  };
}

// UI contract terms -> API Terms body. Milestones are one per deliverable (see TermsForm.buildMilestones).
export function termsBody(party, terms) {
  const at = (d) => (d ? `${d}T12:00:00Z` : null);
  return {
    party, total_amount: String(terms.total), revision_rounds_included: Number(terms.rounds) || 0, ...termsExtrasBody(terms),
    milestones: terms.milestones.map((m, i) => ({ title: m.label || `${terms.deliverables[i]?.title || "Milestone"} approved`, amount: String(m.amount), due_at: at(terms.deliverables[i]?.due) })),
    deliverables: terms.deliverables.map((d, i) => ({ title: d.title, acceptance_criteria: d.criteria || "Matches the brief, brand tag and link present, no competing brand shown.", milestone: i + 1, due_at: at(d.due) })),
  };
}
