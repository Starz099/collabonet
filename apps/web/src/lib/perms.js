// Permission rules from the design doc, sections 3, 4, 6 and 7.
// The matrix below is a straight copy of section 4. `authorize` plays the part of the server check:
// the store runs it before every action, and the UI only reflects the same answers.
import { ROLE_LABEL } from "./data.js";

// y = allowed, c = allowed with a condition, v = view only, n = not allowed
const COLS = ["owner", "brand_manager", "branch_manager", "marketing", "finance", "viewer"];
const row = (s) => Object.fromEntries(COLS.map((c, i) => [c, s[i]]));
export const BRAND_MATRIX = {
  manageTeam: row("yccnnn"),
  setLimits: row("yycnnn"),
  editPortfolio: row("yycnnn"),
  discover: row("yyyynv"),
  claimInvite: row("ccccnn"),
  draftBrief: row("yyyynn"),
  publishBrief: row("yyycnn"),
  hostEvent: row("yyycnn"),
  handleApplications: row("yyycnn"),
  chat: row("yyycnv"),
  draftContract: row("yyycnn"),
  signContract: row("yccnnn"),
  fund: row("ycnnyn"),
  approveDeliverable: row("yyycnn"),
  release: row("yyccyn"),
  raiseDispute: row("yyccnn"),
  resolveDispute: row("yycnnn"),
  writeReview: row("yyycnn"),
  viewPayments: row("yyccyv"),
  exportData: row("ycnnnn"),
  viewAudit: row("yycncv"),
};

export const brandCan = (person, action) => BRAND_MATRIX[action]?.[person.role] ?? "n";
export const brandMay = (person, action) => ["y", "c"].includes(brandCan(person, action));

// ---- navigation (section 7) ----
export const BRAND_NAV = [
  { to: "/brand/dashboard", label: "Dashboard", icon: "LayoutDashboard", end: true },
  { to: "/brand/discover", label: "Discover Creators", icon: "Search", roles: ["owner", "brand_manager", "branch_manager", "marketing", "viewer"] },
  { to: "/brand/briefs", label: "Briefs", icon: "FileText", roles: ["owner", "brand_manager", "branch_manager", "marketing", "viewer"] },
  { to: "/brand/events", label: "Events", icon: "Ticket", roles: ["owner", "brand_manager", "branch_manager", "marketing", "viewer"] },
  { to: "/brand/roster", label: "Roster", icon: "Users", roles: ["owner", "brand_manager", "branch_manager", "marketing", "viewer"] },
  { to: "/brand/inbox", label: "Inbox", icon: "MessageSquare", roles: ["owner", "brand_manager", "branch_manager", "marketing", "viewer"] },
  { to: "/brand/deals", label: "Deals", icon: "Handshake" },
  { to: "/brand/calendar", label: "Calendar", icon: "Calendar" },
  { to: "/brand/portfolio", label: "Company Portfolio", icon: "Building2" },
  { to: "/brand/approvals", label: "Approvals", icon: "ShieldCheck", roles: ["owner", "brand_manager", "branch_manager", "finance"] },
  { to: "/brand/team", label: "Team & Access", icon: "KeyRound", roles: ["owner", "brand_manager", "branch_manager"] },
];

export const CREATOR_NAV = [
  { to: "/creator/dashboard", label: "Dashboard", icon: "LayoutDashboard", end: true, min: 1 },
  { to: "/creator/find-work", label: "Find Work", icon: "Search", min: 2 },
  { to: "/creator/invites", label: "Invites & Applications", icon: "Mail", min: 1 },
  { to: "/creator/network", label: "Network", icon: "Share2", min: 3 },
  { to: "/creator/inbox", label: "Inbox", icon: "MessageSquare", min: 2 },
  { to: "/creator/deals", label: "Deals", icon: "Handshake", min: 1 },
  { to: "/creator/calendar", label: "Calendar", icon: "Calendar", min: 1 },
  { to: "/creator/profile", label: "Profile", icon: "UserRound", min: 3 },
  { to: "/creator/team", label: "Team & Manager", icon: "KeyRound", creatorOnly: true },
  { to: "/creator/activity", label: "Activity", icon: "Activity", min: 1 },
];

export const PRESET_RANK = { scheduler: 1, negotiator: 2, operator: 3 };
export const PRESET_INFO = {
  scheduler: { label: "Scheduler", sees: "Calendar, invites and applications (titles, dates), deliverable due dates", does: "Nothing binding. Suggests replies and adds calendar events." },
  negotiator: { label: "Negotiator", sees: "Scheduler, plus briefs, chat, contract terms and amounts", does: "Chats, applies to briefs, proposes and counters contract versions. Cannot accept, sign or submit." },
  operator: { label: "Operator", sees: "Negotiator, plus deliverables and payment status", does: "Responds to invites, joins events, submits deliverables, edits Media Kit content, prepares dispute evidence." },
};

// capability -> minimum preset rank. Creator-only capabilities are never granted to a manager.
const CAP_MIN = { calendar: 1, invitesView: 1, briefs: 2, chat: 2, contract: 2, apply: 2, counter: 2, respondInvite: 3, joinEvent: 3, submit: 3, editKit: 3, payStatus: 3, network: 3 };
const BINDING = new Set(["respondInvite", "joinEvent", "apply", "counter", "sign", "submit"]);
const NEVER = new Set(["dispute", "review", "payout", "identity", "security", "team", "rates", "floor", "collabSend"]);

export function managerEntry(state, session) {
  if (!session.isManager) return null;
  return state.creatorSettings.managers.find((m) => m.key === session.key) || null;
}

// Returns "y", "ask" (waits for the creator), or "n".
export function creatorCan(state, session, cap) {
  if (!session.isManager) return "y";
  const m = managerEntry(state, session);
  if (!m || m.status !== "active") return "n";
  if (NEVER.has(cap)) return "n";
  const rank = PRESET_RANK[m.preset];
  if (cap === "payAmounts") return m.toggles.amounts ? "y" : "n";
  if (cap === "earnings") return m.toggles.earnings ? "y" : "n";
  if (cap === "disputeDetails") return m.toggles.disputes ? "y" : "n";
  if (cap === "sign") return m.toggles.delegatedSigning ? (m.toggles.askFirst ? "ask" : "y") : "n";
  if ((CAP_MIN[cap] || 99) > rank) return "n";
  if (BINDING.has(cap) && m.toggles.askFirst) return "ask";
  return "y";
}

export function navFor(state, session) {
  if (session.persona === "brand") {
    const role = session.person.role;
    return BRAND_NAV.filter((n) => !n.roles || n.roles.includes(role)).map((n) => ({ ...n, state: "ok" }));
  }
  if (!session.isManager) return CREATOR_NAV.map((n) => ({ ...n, state: "ok" }));
  const m = managerEntry(state, session);
  const rank = m && m.status === "active" ? PRESET_RANK[m.preset] : 0;
  return CREATOR_NAV.filter((n) => !n.creatorOnly).map((n) => ({ ...n, state: rank >= n.min ? "ok" : "locked" }));
}

// ---- who can see which deal (B2: cross-branch leakage) ----
export function canSeeDeal(session, deal) {
  if (session.persona === "creator") return deal.creatorId === session.creatorId;
  const p = session.person;
  if (["owner", "brand_manager", "finance", "viewer"].includes(p.role)) return true;
  if (p.role === "branch_manager") return deal.branch === p.branch;
  return deal.ownerId === p.id || deal.participants.includes(p.id);
}
// Contract terms and amounts: Negotiator and above see them (section 3). Payment amounts need the toggle.
export const canSeeTerms = (state, session) => creatorCan(state, session, "contract") === "y";
export const canSeePayAmounts = (state, session) => creatorCan(state, session, "payAmounts") === "y";

const ownsEngagement = (p, thread) => thread && (thread.contactId === p.id || thread.participants.some((x) => x.name === p.name));
const inBranch = (p, branch) => p.scope !== "branch" || p.branch === branch;
const ownDeal = (p, deal) => deal && (["owner", "brand_manager", "finance"].includes(p.role) || (p.role === "branch_manager" ? deal.branch === p.branch : deal.ownerId === p.id || deal.participants.includes(p.id)));

export function canDecideApproval(state, session, ap) {
  if (session.persona !== "brand") return false;
  // The API computes this per request from the caller's grants, branch and role.
  if (typeof ap.canDecide === "boolean") return ap.canDecide;
  const p = session.person;
  if (ap.status !== "pending" || ap.requesterId === p.id) return false;
  if (ap.type === "handoff") {
    if (p.id === ap.ownerId) return true;
    return ["owner", "brand_manager"].includes(p.role) || (p.role === "branch_manager" && p.branch === ap.branch);
  }
  if (ap.type === "release") return ["owner", "brand_manager", "finance"].includes(p.role) && (p.limits.release >= ap.amount);
  if (ap.type === "dispute") return ["owner", "brand_manager"].includes(p.role) || (p.role === "branch_manager" && p.branch === ap.branch);
  // contract, publish
  if (p.role === "owner" || p.role === "brand_manager") return ap.amount <= p.limits.approval;
  if (p.role === "branch_manager") return p.branch === ap.branch && ap.amount <= p.limits.approval;
  return false;
}

// Returns { ok: true }, { ok: true, queue: true } (creator "ask me first"), or { ok: false, reason }.
export function authorize(state, session, a) {
  const deny = (reason) => ({ ok: false, reason });
  if (session.persona === "creator") return authorizeCreator(state, session, a, deny);
  const p = session.person;
  if (p.role === "viewer" && a.type !== "AUDIT_NOTE") return deny("Viewers have read-only access.");
  const need = (action, msg) => (brandMay(p, action) ? null : deny(msg || `Your role (${ROLE_LABEL[p.role]}) cannot do this.`));
  const deal = a.dealId ? state.deals.find((d) => d.id === a.dealId) : null;
  const thread = a.threadId ? state.threads.find((t) => t.id === a.threadId) : null;
  const dealGate = () => (deal && !ownDeal(p, deal) ? deny("This deal belongs to another branch or owner.") : null);
  switch (a.type) {
    case "CLAIM":
    case "SEND_INVITES":
    case "INVITE_WITHDRAW":
    case "FORCE_REASSIGN":
      if (a.type === "FORCE_REASSIGN") return ["owner", "brand_manager"].includes(p.role) ? { ok: true } : deny("Only a Brand Manager or Owner reassigns a creator.");
      return need("claimInvite", "Finance cannot contact creators.") || { ok: true };
    case "BRIEF_SAVE":
    case "EVENT_SAVE":
      return need("draftBrief") || { ok: true };
    case "BRIEF_PUBLISH":
      return need("publishBrief") || { ok: true };
    case "EVENT_PUBLISH":
      return need("hostEvent") || { ok: true };
    case "BRIEF_CLOSE":
    case "EVENT_CANCEL":
      return p.role === "marketing" ? deny("Branch Manager or above closes briefs and cancels events.") : need("publishBrief") || { ok: true };
    case "APPLICATION_DECIDE":
    case "EVENT_DECIDE": {
      const r = need("handleApplications");
      if (r) return r;
      const src = a.type === "EVENT_DECIDE" ? state.events.find((e) => e.id === a.eventId) : state.briefs.find((b) => b.id === state.applications.find((x) => x.id === a.applicationId)?.briefId);
      if (p.role === "marketing" && src && src.ownerId !== p.id && !(state.claims[a.creatorId]?.delegations || []).some((d) => d.personId === p.id && d.briefId === src.id)) return deny("Marketing handles applications on their own briefs only.");
      if (p.role === "branch_manager" && src && src.branch !== p.branch) return deny("This belongs to another branch.");
      return { ok: true };
    }
    case "MESSAGE":
    case "PIN_MESSAGE":
    case "NOTE": {
      const r = need("chat");
      if (r) return r;
      if (thread && p.role === "marketing" && !ownsEngagement(p, thread)) return deny("You can chat only in engagements you own or were added to.");
      if (thread && p.role === "branch_manager" && thread.branch !== p.branch) return deny("This thread belongs to another branch.");
      return { ok: true };
    }
    case "DEAL_CREATE":
    case "CONTRACT_SEND":
    case "CONTRACT_ACCEPT": {
      const r = need("draftContract");
      if (r) return r;
      if (a.type === "DEAL_CREATE" && thread) {
        if (p.role === "marketing") {
          // Watchers can read and chat but only the owner of the brief or event drafts its contract.
          const src = thread.source.kind === "event" ? state.events.find((e) => e.id === thread.source.refId) : state.briefs.find((b) => b.id === thread.source.refId);
          const owns = src ? src.ownerId === p.id : thread.contactId === p.id;
          if (!owns) return deny("Only the owner of this " + thread.source.kind + " drafts its contract. Watchers can read and chat.");
        }
        if (p.role === "branch_manager" && thread.branch !== p.branch) return deny("This thread belongs to another branch.");
        return { ok: true };
      }
      return dealGate() || { ok: true };
    }
    case "SIGN_BRAND":
      return need("signContract", "Only an authorized signatory can sign for the brand.") || (p.flags.signatory ? dealGate() || { ok: true } : deny("You need the Authorized Signatory flag to sign."));
    case "FUND":
      return need("fund", "Only Finance or an authorized funder places a protected hold.") || (p.flags.funder ? { ok: true } : deny("You need the Funder flag."));
    case "REVIEW_DELIVERABLE":
      return need("approveDeliverable") || dealGate() || { ok: true };
    case "RELEASE":
      return need("release") || dealGate() || { ok: true };
    case "DISPUTE_RAISE":
      return need("raiseDispute") || dealGate() || { ok: true };
    case "DISPUTE_EVIDENCE":
      return dealGate() || { ok: true };
    case "DISPUTE_DECIDE":
      return need("resolveDispute", "Only a Brand Manager or Owner (Branch Manager within the branch limit) answers the AI outcome.") || dealGate() || { ok: true };
    case "DISPUTE_AI":
    case "DISPUTE_PANEL":
      return dealGate() || { ok: true };
    case "DEAL_COMPLETE":
      return need("approveDeliverable") || dealGate() || { ok: true };
    case "REVIEW_SUBMIT": {
      const r = need("writeReview");
      if (r) return r;
      if (p.role === "marketing" && deal && deal.ownerId !== p.id) return deny("Only the deal owner writes the review.");
      return dealGate() || { ok: true };
    }
    case "TEAM_ADD_MEMBER":
    case "TEAM_SET_ROLE":
    case "TEAM_OFFBOARD":
      return need("manageTeam") || { ok: true };
    case "CUSTOM_ROLE_SAVE":
      return need("manageTeam") || (p.role === "branch_manager" ? deny("Only an Owner or Brand Manager creates custom roles.") : { ok: true });
    case "APPROVAL_DECIDE": {
      const ap = state.approvals.find((x) => x.id === a.approvalId);
      return ap && canDecideApproval(state, session, ap) ? { ok: true } : deny("This request is not yours to decide, or is above your limit.");
    }
    case "REQUEST_HANDOFF":
      return { ok: true };
    default:
      return { ok: true };
  }
}

function authorizeCreator(state, session, a, deny) {
  const cap = (c, msg) => {
    const r = creatorCan(state, session, c);
    if (r === "n") return deny(msg || "Your manager scope does not include this.");
    return r === "ask" ? { ok: true, queue: true } : { ok: true };
  };
  switch (a.type) {
    case "INVITE_RESPOND": return state.invites.find((i) => i.id === a.inviteId)?.kind === "event" ? cap("joinEvent") : cap("respondInvite");
    case "EVENT_JOIN": return cap("joinEvent");
    case "APPLY":
    case "APPLICATION_WITHDRAW": return cap("apply");
    case "MESSAGE": return cap("chat");
    case "NOTE": return cap("chat");
    case "PIN_MESSAGE": return cap("chat");
    case "CONTRACT_COUNTER": return cap("counter");
    case "CONTRACT_ACCEPT": return cap("sign", "Accepting a version is for the creator, or a manager with delegated signing.");
    case "SIGN_CREATOR": return cap("sign", "Signing is off for managers. The creator signs, or turns on delegated signing.");
    case "SUBMIT_DELIVERABLE": return cap("submit");
    case "PROFILE_SAVE": return cap("editKit");
    case "RATES_SAVE": return cap("rates", "Rates and the private floor are creator-only. A manager can suggest.");
    case "DISPUTE_RAISE": return cap("dispute", "Only the creator raises a dispute. A manager can prepare evidence.");
    case "DISPUTE_DECIDE": return cap("dispute", "Only the creator accepts or rejects the AI outcome.");
    case "DISPUTE_EVIDENCE": return cap("submit");
    case "REVIEW_SUBMIT": return cap("review", "Only the creator submits the review.");
    case "COLLAB_REQUEST": case "COLLAB_DECIDE": return cap("collabSend", "Only the creator sends or answers collaboration requests. A manager can draft.");
    case "MANAGER_INVITE": case "MANAGER_REVOKE": case "MANAGER_SETTINGS": case "ROUTING": case "PAYOUT_CHANGE": return cap("team", "Only the creator does this.");
    default: return { ok: true };
  }
}
