// Every workspace action is an API call. The server re-checks permissions and the database rules;
// the page only shows the result. Handlers return { text, tone } for the toast, or throw.
import { api as rawApi } from "../messaging/api.js";
import { demoMode } from "../../auth.js";
import { ORG, PEOPLE } from "../../lib/data.js";
import { can } from "../../lib/perms.js";
import { isPastDay, isPastMoment } from "../../lib/dates.js";
import { apiPermissions, payoutInput, platformKey, termsBody } from "./adapters.js";
import { endOfDayIso, queuedMessage } from "../creator-team/model.js";
import { creatorProfileHandlers } from "../creator-profile/handlers.js";

const NOT_YET = "is not available in the API yet";
const fail = (message) => { throw Object.assign(new Error(message), { status: 409 }); };
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// Ask me first: a manager's binding action answers 202 { queued, message } instead of its result.
// The handler stops there and the toast says who approves it (see the wrapper at the end of the file).
class Queued extends Error {}
const api = async (...args) => {
  const result = await rawApi(...args);
  const queued = queuedMessage(result);
  if (queued) throw new Queued(queued);
  return result;
};

// The deal room's biometric prompt is simulated locally; the API records a single-use verification.
async function stepUp(purpose, entityType, entityId) {
  if (!demoMode) fail("Step-up verification needs the identity provider, which is not set up for this account.");
  return (await api("/demo/step-up", "POST", { purpose, entity_type: entityType, entity_id: entityId })).id;
}

const localStart = (date, time) => new Date(`${date}T${time || "00:00"}:00`).toISOString();
const findDeal = (ctx, id) => ctx.state.deals.find((d) => d.id === id) || fail("Deal not found. Reload and try again.");
const currentVersion = (deal) => deal.contract.versions.find((v) => v.id === deal.contract.currentVersionId) || fail("There is no contract version to act on.");
const disputeOf = (ctx, dealId) => findDeal(ctx, dealId).dispute || fail("This deal has no open dispute. Reload and try again.");
const disputePath = (ctx, dealId) => `/deals/${dealId}/disputes/${disputeOf(ctx, dealId).id}`;
const ORIGIN_FIELD = { invitation: "invitation_id", application: "application_id", event_registration: "registration_id" };

async function draftAndSend(dealId, party, terms) {
  const version = await api(`/deals/${dealId}/contracts`, "POST", termsBody(party, terms));
  return api(`/deals/${dealId}/contracts/${version.id}/send`, "POST", {});
}

function portfolioItems(lines, existing) {
  return lines.map((line) => {
    const [title, url] = line.split("|").map((x) => x.trim());
    const match = existing.find((p) => p.title === title && (!url || p.external_url === url));
    const link = url || match?.external_url;
    if (!link) fail(`Add a link for "${title}" as: ${title} | https://...`);
    return { ...(match && match.external_url === link ? { id: match.id } : {}), title, url: link };
  });
}

export const HANDLERS = {
  // ---------- outreach ----------
  CLAIM: async (ctx, a) => {
    const campaign = a.refId && a.kind ? { target: a.kind, campaign_id: a.refId } : {};
    const claim = await api(`${ctx.org}/outreach/${a.creatorId}/claim`, "POST", campaign);
    const contact = claim?.manager_contact;
    return contact ? { text: `${contact.owner_name} is already in contact with this creator's manager.`, tone: "warn" } : { toast: false };
  },
  RELEASE_CLAIM: async (ctx, a) => {
    try { await api(`${ctx.org}/outreach/${a.creatorId}/claim`, "DELETE"); } catch { /* an invite or engagement keeps the claim */ }
    return { toast: false };
  },
  CLAIM_MANY: async (ctx, a) => {
    const check = { claimed: [], conflicts: [] };
    for (const id of a.creatorIds) {
      const campaign = a.refId && a.kind ? { target: a.kind, campaign_id: a.refId } : {};
      try { await api(`${ctx.org}/outreach/${id}/claim`, "POST", campaign); check.claimed.push(id); }
      catch (e) { check.conflicts.push({ creatorId: id, reason: e.message }); }
    }
    ctx.setExtra({ lastCheck: check });
    return check.conflicts.length
      ? { text: `${check.claimed.length} free, ${check.conflicts.length} in conflict. Resolve conflicts first.`, tone: "warn" }
      : { text: `All ${check.claimed.length} are free to invite.` };
  },
  SEND_INVITES: async (ctx, a) => {
    let sent = 0;
    const blocked = [];
    for (const id of a.creatorIds) {
      try { await api(`${ctx.org}/invitations`, "POST", { creator_id: id, target: a.kind, campaign_id: a.refId, ...(a.message?.trim() ? { message: a.message.trim() } : {}) }); sent++; }
      catch (e) { blocked.push(e.message); }
    }
    if (!sent) fail(blocked[0] || "No invites were sent.");
    return blocked.length ? { text: `Sent ${sent}. ${blocked.length} not sent: ${blocked[0]}`, tone: "warn" } : { text: `${sent} invite${sent === 1 ? "" : "s"} sent.` };
  },
  INVITE_WITHDRAW: async (ctx, a) => { await api(`${ctx.org}/invitations/${a.inviteId}/withdraw`, "POST", {}); return { text: "Invite withdrawn. The claim is released." }; },
  INVITE_RESPOND: async (ctx, a) => {
    await api(`${ctx.creator}/invitations/${a.inviteId}/respond`, "POST", { decision: a.accept ? "accepted" : "declined" });
    return a.accept ? { text: "Accepted. Chat is now open in your Inbox." } : { text: "Declined. The brand is told.", tone: "warn" };
  },
  REQUEST_HANDOFF: async (ctx, a) => {
    const kind = { ask: "ask_owner", handoff: "handoff", delegation: "delegation", notify: "notify_when_free" }[a.mode];
    await api(`${ctx.org}/outreach/${a.creatorId}/handoff-requests`, "POST", {
      kind, ...(a.reason?.trim() ? { reason: a.reason.trim() } : {}), ...(a.mode === "delegation" ? { target: a.target || "brief", campaign_id: a.campaignId || a.briefId } : {}),
    });
    return { text: a.mode === "notify" ? "You will be notified when this creator is free." : "Sent to the relationship owner." };
  },
  APPROVAL_DECIDE: async (ctx, a) => {
    // Confirming a dispute freezes funds, so it carries a fresh verification for the deal.
    const ap = ctx.state.approvals.find((x) => x.id === a.approvalId);
    const purpose = ap?.subjectType === "dispute" ? "dispute_action" : ap?.subjectType === "payment_release" ? "release_funds" : null;
    const proof = a.approve && purpose ? await stepUp(purpose, "deal", ap.dealId || fail("This request has no deal. Reload and try again.")) : null;
    await api(`${ctx.org}/approvals/${a.approvalId}/decision`, "POST", { decision: a.approve ? "approved" : "rejected", ...(proof ? { step_up_event_id: proof } : {}) });
    return a.approve ? { text: "Approved." } : { text: "Rejected. The requester is told.", tone: "warn" };
  },
  FORCE_REASSIGN: async (ctx, a) => {
    if (!a.toPersonId) fail("Pick who takes over the relationship.");
    const proof = await stepUp("owner_change", "creator", a.creatorId);
    const claim = await api(`${ctx.org}/outreach/${a.creatorId}/reassign`, "POST", { to_member_id: a.toPersonId, step_up_event_id: proof });
    return { text: `Reassigned to ${claim?.owner_name || PEOPLE[a.toPersonId]?.name || "the new owner"}. Logged.` };
  },

  // ---------- briefs and events ----------
  BRIEF_SAVE: async (ctx, a) => {
    const b = a.brief;
    if (isPastDay(b.deadline)) fail("The deadline cannot be in the past.");
    await api(`${ctx.org}/briefs`, "POST", {
      title: b.title.trim(), description: b.description.trim() || b.title.trim(), budget_amount: String(b.budget),
      deadline: b.deadline ? localStart(b.deadline, "23:59") : null, branch_id: ORG.branchIds[b.branch] || null,
      platforms: (b.platforms || []).map(platformKey), genres: b.genre ? [b.genre] : [],
      deliverables: b.deliverables.split(",").map((t) => t.trim()).filter(Boolean).map((title) => ({ title, ...(b.formats?.[title] ? { format: b.formats[title] } : {}) })),
      required_creator_count: Number(b.needed) || 1,
      ...(b.extra || {}),
    });
    return { text: "Brief saved as a draft." };
  },
  BRIEF_PUBLISH: async (ctx, a) => {
    const b = await api(`${ctx.org}/briefs/${a.briefId}/publish`, "POST", {});
    return b.status === "pending_approval" ? { text: "Above your budget cap. Sent to a Branch or Brand Manager.", tone: "warn" } : { text: "Brief published. It now shows in Find Work." };
  },
  BRIEF_CLOSE: async (ctx, a) => { await api(`${ctx.org}/briefs/${a.briefId}/close`, "POST", {}); return { text: "Brief closed. Open applications were rejected and pending invites expired." }; },
  EVENT_SAVE: async (ctx, a) => {
    const e = a.event;
    const starts = localStart(e.date, "18:00");
    if (isPastMoment(starts)) fail("The event cannot start in the past. Pick a later date.");
    await api(`${ctx.org}/events`, "POST", {
      title: e.title.trim(), mode: e.mode === "walkin" ? "walk_in" : "invite_only", starts_at: starts,
      ends_at: new Date(new Date(starts).getTime() + 3 * 3600000).toISOString(), venue_name: e.venue.trim(), capacity: Number(e.capacity),
      requires_approval: e.mode === "walkin" && !!e.approval, is_paid: !!e.paid, branch_id: ORG.branchIds[e.branch] || null,
      ...(e.description?.trim() ? { description: e.description.trim() } : {}),
      ...(e.extra || {}),
    });
    return { text: "Event saved as a draft." };
  },
  EVENT_PUBLISH: async (ctx, a) => {
    const e = await api(`${ctx.org}/events/${a.eventId}/publish`, "POST", {});
    return e.status === "pending_approval" ? { text: "Sent to a Branch Manager to publish.", tone: "warn" } : { text: "Event published." };
  },
  EVENT_CANCEL: async (ctx, a) => { await api(`${ctx.org}/events/${a.eventId}/cancel`, "POST", {}); return { text: "Event cancelled. Attendees are notified.", tone: "warn" }; },
  EVENT_DECIDE: async (ctx, a) => {
    const reg = ctx.state.events.find((e) => e.id === a.eventId)?.attendees.find((x) => x.creatorId === a.creatorId && x.status === "pending");
    if (!reg) fail("This request was already decided.");
    await api(`${ctx.org}/events/${a.eventId}/registrations/${reg.registrationId}/decision`, "POST", { decision: a.approve ? "confirmed" : "rejected" });
    return a.approve ? { text: "Spot confirmed. Chat opened." } : { text: "Rejected. The creator is told.", tone: "warn" };
  },
  EVENT_JOIN: async (ctx, a) => {
    const r = await api(`${ctx.creator}/events/${a.eventId}/join`, "POST", {});
    return r.status === "confirmed" ? { text: "Spot confirmed. Chat is open in your Inbox." } : { text: "Request sent. The host approves or rejects." };
  },
  APPLY: async (ctx, a) => {
    await api(`${ctx.creator}/applications`, "POST", { brief_id: a.briefId, pitch: a.pitch.trim(), ...(Number(a.rate) > 0 ? { proposed_rate: String(a.rate) } : {}) });
    return { text: "Application sent." };
  },
  APPLICATION_WITHDRAW: async (ctx, a) => { await api(`${ctx.creator}/applications/${a.applicationId}/withdraw`, "POST", {}); return { text: "Application withdrawn.", tone: "warn" }; },
  APPLICATION_DECIDE: async (ctx, a) => {
    await api(`${ctx.org}/applications/${a.applicationId}/decision`, "POST", { decision: a.accept ? "accepted" : "rejected" });
    return a.accept ? { text: "Accepted. Chat is open. Use Open deal room to propose a contract." } : { text: "Application rejected.", tone: "warn" };
  },
  TASK_ADD: async (ctx, a) => {
    const t = a.task || {};
    if (!t.title?.trim()) fail("Give the task a title.");
    if (!/^\d{4}-\d{2}-\d{2}$/.test(t.date || "")) fail("Pick a date for the task.");
    if (t.time ? isPastMoment(`${t.date}T${t.time}`) : isPastDay(t.date)) fail("A task cannot be scheduled in the past.");
    await api(`${ctx.side === "brand" ? ctx.org : ctx.creator}/calendar`, "POST", {
      title: t.title.trim(), starts_at: localStart(t.date, t.time), all_day: !t.time, ...(t.note?.trim() ? { description: t.note.trim() } : {}),
    });
    return { text: "Task scheduled on your calendar." };
  },
  TASK_DELETE: async (ctx, a) => { await api(`${ctx.side === "brand" ? ctx.org : ctx.creator}/calendar/${a.taskId}`, "DELETE"); return { text: "Task removed." }; },

  // ---------- network and chat ----------
  COLLAB_REQUEST: async (ctx, a) => {
    const text = a.text.trim();
    await api(`${ctx.creator}/collab-requests`, "POST", { to_creator_id: a.toId, title: text.length > 120 ? `${text.slice(0, 117)}...` : text, ...(text.length > 120 ? { message: text } : {}) });
    return { text: "Collaboration request sent." };
  },
  COLLAB_DECIDE: async (ctx, a) => {
    await api(`${ctx.creator}/collab-requests/${a.requestId}/decision`, "POST", { decision: a.accept ? "accepted" : "declined" });
    return a.accept ? { text: "Connected. Chat is open." } : { text: "Declined.", tone: "warn" };
  },
  MESSAGE: async (ctx, a) => {
    if (!a.text?.trim()) return { toast: false, reload: false };
    await api(`/conversations/${a.threadId}/messages`, "POST", { client_id: crypto.randomUUID(), body: a.text.trim() });
    return { toast: false };
  },

  // ---------- contracts ----------
  DEAL_CREATE: async (ctx, a) => {
    const thread = ctx.state.threads.find((t) => t.id === a.threadId && (!a.originId || t.source.originId === a.originId));
    const field = ORIGIN_FIELD[thread?.source.originType];
    if (!field) fail("Open the deal room from an accepted invite, application or walk-in spot.");
    const deal = await api(`${ctx.org}/deals`, "POST", { [field]: thread.source.originId, title: a.terms.title.trim().slice(0, 120) || undefined });
    if (!deal.current_version_id) await api(`/deals/${deal.id}/contracts`, "POST", termsBody("brand", a.terms));
    ctx.setExtra({ lastDealId: deal.id });
    return { text: "Deal room opened, prefilled from the brief and chat." };
  },
  CONTRACT_SEND: async (ctx, a) => {
    const v = await draftAndSend(a.dealId, "brand", a.terms);
    return v.status === "pending_internal_approval" ? { text: "Above your approval limit. Sent for internal approval first.", tone: "warn" } : { text: "Version sent to the creator." };
  },
  CONTRACT_COUNTER: async (ctx, a) => { await draftAndSend(a.dealId, "creator", a.terms); return { text: "Counter sent to the brand." }; },
  CONTRACT_ACCEPT: async (ctx, a) => {
    const v = currentVersion(findDeal(ctx, a.dealId));
    const proof = await stepUp("contract_acceptance", "contract_version", v.id);
    await api(`/deals/${a.dealId}/contracts/${v.id}/accept`, "POST", { step_up_event_id: proof, content_hash: v.contentHash, party: ctx.side });
    return { text: "Accepted. Now both sides sign." };
  },
  SIGN_CREATOR: async (ctx, a) => HANDLERS.SIGN(ctx, a, "creator"),
  SIGN_BRAND: async (ctx, a) => HANDLERS.SIGN(ctx, a, "brand"),
  SIGN: async (ctx, a, party) => {
    const v = currentVersion(findDeal(ctx, a.dealId));
    const proof = await stepUp("contract_signature", "contract_version", v.id);
    const signed = await api(`/deals/${a.dealId}/contracts/${v.id}/sign`, "POST", { step_up_event_id: proof, content_hash: v.contentHash, party });
    return signed.status === "signed" ? { text: "Signed by both sides. The deal is pending funding." } : { text: "Signature recorded." };
  },

  // ---------- execution and payments ----------
  FUND: async (ctx, a) => {
    const proof = await stepUp("fund_hold", "deal", a.dealId);
    const r = await api(`/deals/${a.dealId}/fund`, "POST", { mode: a.mode === "milestone" ? "milestone" : "full", step_up_event_id: proof });
    return { text: r.deal.status === "active" ? "Funded. The deal is Active." : "Held the next milestone." };
  },
  DELIVERABLE_START: async () => ({ text: "Submit a link when the work is ready. Status moves to in progress on submission.", reload: false }),
  SUBMIT_DELIVERABLE: async (ctx, a) => {
    if (!a.link?.trim()) fail("Add a file link.");
    await api(`/deals/${a.dealId}/deliverables/${a.deliverableId}/submissions`, "POST", { url: a.link.trim(), ...(a.note?.trim() ? { note: a.note.trim() } : {}) });
    return { text: "Submitted. The brand is notified." };
  },
  REVIEW_DELIVERABLE: async (ctx, a) => {
    if (a.decision === "open") return { toast: false, reload: false };
    const item = findDeal(ctx, a.dealId).deliverables.find((d) => d.id === a.deliverableId);
    if (!item?.latestSubmissionId) fail("Nothing to review.");
    const decision = a.decision === "approve" ? "approved" : "changes_requested";
    await api(`/deals/${a.dealId}/deliverables/${a.deliverableId}/submissions/${item.latestSubmissionId}/review`, "POST", { decision, ...(decision === "changes_requested" ? { comments: a.comment?.trim() || "Please revise." } : {}) });
    return decision === "approved" ? { text: "Approved. Release is a separate step in Payments." } : { text: "Changes requested. The creator is notified." };
  },
  RELEASE: async (ctx, a) => {
    const proof = await stepUp("release_funds", "deal", a.dealId);
    const r = await api(`/deals/${a.dealId}/milestones/${a.milestoneId}/release`, "POST", { step_up_event_id: proof });
    return r.status === "pending_second_approval" ? { text: "Needs a second approver (Finance or Brand Manager).", tone: "warn" } : { text: "Released to the creator's payout account." };
  },
  DEAL_COMPLETE: async (ctx, a) => { await api(`/deals/${a.dealId}/complete`, "POST", {}); return { text: "Deal complete." }; },

  // ---------- disputes and reviews ----------
  DISPUTE_RAISE: async (ctx, a) => {
    const statement = (a.reason || "").trim();
    if (!statement) fail("Describe the problem.");
    // Marketing only requests (no proof). The creator and anyone holding dispute.raise directly verify first.
    const verify = ctx.side === "creator" || !!ctx.session.workspace?.owner || can(ctx.session, "org.disputes.dispute.raise");
    const proof = verify ? await stepUp("dispute_action", "deal", a.dealId) : null;
    const d = await api(`/deals/${a.dealId}/disputes`, "POST", { statement, step_up_event_id: proof });
    return d.status === "pending_confirmation"
      ? { text: "Dispute requested. An Owner or Brand Manager confirms before funds freeze.", tone: "warn" }
      : { text: "Dispute raised. Funds are frozen.", tone: "warn" };
  },
  DISPUTE_EVIDENCE: async (ctx, a) => {
    const statement = (a.text || "").trim();
    if (!statement) fail("Write the statement first.");
    await api(`${disputePath(ctx, a.dealId)}/evidence`, "POST", { statement });
    return { text: "Evidence added." };
  },
  DISPUTE_AI: async (ctx, a) => {
    const d = await api(`${disputePath(ctx, a.dealId)}/close-evidence`, "POST", {});
    return d.status === "panel_review" ? { text: "Low confidence or high amount. Sent to the human review panel.", tone: "warn" } : { text: "The AI mediator scored both sides." };
  },
  DISPUTE_DECIDE: async (ctx, a) => {
    const { id } = disputeOf(ctx, a.dealId);
    const proof = await stepUp("dispute_action", "dispute", id);
    const d = await api(`/deals/${a.dealId}/disputes/${id}/responses`, "POST", { decision: a.accept ? "accept" : "reject", step_up_event_id: proof });
    if (d.status === "resolved") return { text: "Both accepted. Outcome applied." };
    if (d.status === "panel_review") return { text: "Rejected. A human review panel decides.", tone: "warn" };
    return { text: "Recorded. Waiting for the other side." };
  },
  DISPUTE_PANEL: async (ctx, a) => {
    if (!demoMode) fail("The review panel decides from the staff console.");
    await api(`/demo/disputes/${disputeOf(ctx, a.dealId).id}/panel-decision`, "POST", {});
    return { text: "Panel decision applied. It is final for both sides." };
  },
  REVIEW_SUBMIT: async (ctx, a) => {
    const body = (a.text || "").trim();
    const rating = Number(a.rating);
    if (!body) fail("Write a few words about working together.");
    if (!Number.isInteger(rating) || rating < 1 || rating > 5) fail("Pick a rating from 1 to 5.");
    const proof = ctx.side === "creator" ? await stepUp("review_submit", "deal", a.dealId) : null;
    const r = await api(`/deals/${a.dealId}/reviews`, "POST", { rating, body, step_up_event_id: proof });
    return r.revealed ? { text: "Both reviews are in. Revealed together." } : { text: "Review saved. It is revealed when the other side submits." };
  },

  // ---------- brand team ----------
  // Employees are added in the Team & Access wizard (POST /staff); there are no email invites.
  TEAM_SET_ROLE: async (ctx, a) => {
    const proof = await stepUp("role_change", "org_member", a.memberId);
    await api(`${ctx.org}/members/${a.memberId}/roles`, "PUT", { roles: a.roles || [], step_up_event_id: proof });
    return { text: "Roles updated. Logged and the Owner is alerted." };
  },
  TEAM_OFFBOARD: async (ctx, a) => {
    const proof = await stepUp("role_change", "org_member", a.memberId);
    const r = await api(`${ctx.org}/members/${a.memberId}/offboard`, "POST", { step_up_event_id: proof });
    const name = r.member?.name || ctx.state.members.find((m) => m.id === a.memberId)?.name || "The member";
    const n = Number(r.queued) || 0;
    return { text: `${name} offboarded. ${n} item${n === 1 ? "" : "s"} queued for reassignment.`, tone: "warn" };
  },
  CUSTOM_ROLE_SAVE: async (ctx, a) => {
    const name = (a.name || "").trim();
    const permissions = apiPermissions(a.perms);
    if (!name) fail("Name the role.");
    if (!permissions.length) fail("Choose at least one permission.");
    const proof = await stepUp("role_change", "organization", ORG.id);
    await api(`${ctx.org}/team/roles`, "POST", { name, permissions, step_up_event_id: proof });
    return { text: `Custom role "${name}" created.` };
  },

  // ---------- creator profile and team ----------
  PROFILE_SAVE: async (ctx, a) => {
    const p = ctx.state.creatorSettings.profile;
    await api(`${ctx.creator}/profile`, "PATCH", { ...(a.patch.bio?.trim() ? { bio: a.patch.bio.trim() } : { bio: null }), portfolio: portfolioItems(a.patch.portfolio, p.portfolioItems || []) });
    return { text: "Media Kit saved." };
  },
  RATES_SAVE: async (ctx, a) => {
    const source = ctx.state.creatorSettings.profile.rateSource || {};
    const rates = Object.entries(a.rates).map(([label, amount]) => {
      const r = source[label] || fail(`Unknown rate ${label}.`);
      return { platform: r.platform, deliverable_type: r.deliverable_type, amount: String(Number(amount) || 0), currency: r.currency, is_public: r.is_public };
    });
    const currency = ctx.state.creatorSettings.profile.floorCurrency || "INR";
    await api(`${ctx.creator}/rates`, "PATCH", { rates, floor: Number(a.floor) > 0 ? { amount: String(a.floor), currency } : null });
    return { text: "Rates saved." };
  },
  MANAGER_INVITE: async (ctx, a) => {
    const email = (a.email || "").trim();
    if (!EMAIL.test(email)) fail("Enter the manager's email.");
    if (!a.role_id) fail("Choose a manager role.");
    const ends = a.access_ends_on ? endOfDayIso(a.access_ends_on) || fail("Pick a valid access end date.") : null;
    await api(`${ctx.creator}/managers`, "POST", { email, role_id: a.role_id, ask_me_first: !!a.ask_me_first, ...(ends ? { access_ends_at: ends } : {}) });
    return { text: `Invite sent to ${email}. They accept it from their own account.` };
  },
  MANAGER_SETTINGS: async (ctx, a) => {
    const m = ctx.state.creatorSettings.managers.find((x) => x.key === a.key) || fail("Manager not found.");
    const t = a.toggles || {};
    const body = {};
    if (a.role_id) body.role_id = a.role_id;
    if ("access_ends_on" in a) body.access_ends_at = a.access_ends_on ? endOfDayIso(a.access_ends_on) || fail("Pick a valid access end date.") : null;
    if ("amounts" in t) body.sees_amounts = !!t.amounts;
    if ("earnings" in t) body.sees_earnings = !!t.earnings;
    if ("disputes" in t) body.sees_disputes = !!t.disputes;
    if ("askFirst" in t) body.ask_me_first = t.askFirst;
    if ("delegatedSigning" in t) { body.delegated_signing_enabled = t.delegatedSigning; if (t.delegatedSigning) body.delegated_signing_cap = String(m.toggles.signCap || 100000); }
    if ("signCap" in t) { if (!(Number(t.signCap) > 0)) fail("Set a signing cap above zero."); body.delegated_signing_cap = String(t.signCap); }
    await api(`${ctx.creator}/managers/${a.key}`, "PATCH", body);
    return { text: "Manager scope updated." };
  },
  MANAGER_REVOKE: async (ctx, a) => { await api(`${ctx.creator}/managers/${a.key}/revoke`, "POST", {}); return { text: "Manager revoked. Running deals continue with you.", tone: "warn" }; },
  ROUTING: async (ctx, a) => { await api(`${ctx.creator}/settings`, "PATCH", { routing_mode: a.value }); return { text: "Routing updated." }; },
  PAYOUT_CHANGE: async (ctx, a) => {
    const account = payoutInput(a.account) || fail("Enter the bank name and the last four digits, for example: HDFC Bank 4821");
    const proof = await stepUp("payout_change", "creator", ctx.session.creatorId);
    await api(`${ctx.creator}/payout-account`, "POST", { ...account, step_up_event_id: proof });
    return { text: "Payout account changed. A 48 hour cooling-off applies and an alert was sent.", tone: "warn" };
  },
  ACCESS_REQUEST: async (ctx, a) => {
    if (!a.permission_key) fail("Choose what you need access to.");
    await api(`${ctx.creator}/access-requests`, "POST", {
      permission_key: a.permission_key, ...(a.dealId ? { deal_id: a.dealId } : {}), ...(a.reason?.trim() ? { reason: a.reason.trim() } : {}),
    });
    return { text: `Asked ${ctx.state.managerContext?.actingAs || "the creator"} for access${a.label ? ` to ${a.label}` : ""}.` };
  },
  ACCESS_DECIDE: async (ctx, a) => {
    const approve = a.decision === "approved";
    const until = approve ? endOfDayIso(a.valid_until_on) || fail("Choose when this access ends.") : null;
    await api(`${ctx.creator}/access-requests/${a.requestId}/decision`, "POST", {
      decision: approve ? "approved" : "denied", ...(until ? { valid_until: until } : {}), ...(a.note?.trim() ? { note: a.note.trim() } : {}),
    });
    return approve ? { text: "Access granted until the end date. The manager is told." } : { text: "Request denied. The manager is told.", tone: "warn" };
  },
  MANAGER_ACTION_APPROVE: async (ctx, a) => {
    const r = await api(`${ctx.creator}/manager-actions/${a.actionId}/approve`, "POST", {});
    return r.status === "failed" ? { text: `Approved, but it could not be done: ${r.result?.detail || "the request failed"}`, tone: "bad" } : { text: "Approved. The action was carried out." };
  },
  MANAGER_ACTION_REJECT: async (ctx, a) => {
    await api(`${ctx.creator}/manager-actions/${a.actionId}/reject`, "POST", a.note?.trim() ? { note: a.note.trim() } : {});
    return { text: "Rejected. The manager is told.", tone: "warn" };
  },
  MANAGER_ACTION_CANCEL: async (ctx, a) => { await api(`${ctx.creator}/manager-actions/${a.actionId}/cancel`, "POST", {}); return { text: "Withdrawn." }; },

  // ---------- no server state ----------
  AUDIT_NOTE: async () => ({ toast: false, reload: false }),
  TOAST: async (ctx, a) => ({ text: a.text, tone: a.tone || "bad", reload: false }),
};

// Creator profile, rate suggestions, saved briefs, leaving events and connection drafts (features/creator-profile).
Object.assign(HANDLERS, creatorProfileHandlers(api, fail));

// Shown when a page offers an action that has no endpoint yet.
export const UNAVAILABLE = {
  NOTE: "Private notes", PIN_MESSAGE: "Pinning",
};
export const unavailableText = (type) => `${UNAVAILABLE[type] || "This action"} ${NOT_YET}.`;

// A queued Ask me first action is not an error: the toast says it went to the creator.
for (const [type, handler] of Object.entries(HANDLERS)) {
  HANDLERS[type] = async (...args) => {
    try { return await handler(...args); } catch (e) { if (e instanceof Queued) return { text: e.message, tone: "warn" }; throw e; }
  };
}
