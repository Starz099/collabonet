// Permission checks for the web app. The server's effective permissions are the only source:
// an unknown key, a missing grant, or a not-yet-loaded workspace denies by default.
// Menus and buttons use can()/canAny(); the API checks every action again.

const ORG = {
  dashboard: "org.dashboard.home.view",
  discover: "org.discover.search.run",
  mediakit: "org.discover.mediakit.view",
  rates: "org.discover.mediakit.view_rates",
  shortlists: "org.discover.shortlists.create",
  exportDiscover: "org.discover.list.export",
  outreachStatus: "org.outreach.status.view",
  claim: "org.outreach.claim.take",
  releaseClaim: "org.outreach.claim.release",
  invite: "org.outreach.invite.send",
  inviteWithdraw: "org.outreach.invite.withdraw",
  handoff: "org.outreach.handoff.request",
  reassign: "org.outreach.owner.reassign",
  briefs: "org.briefs.list.view",
  briefDraft: "org.briefs.draft.create",
  briefEdit: "org.briefs.draft.edit",
  briefPublish: "org.briefs.brief.publish",
  briefRequest: "org.briefs.brief.request_publish",
  briefClose: "org.briefs.brief.close",
  applicants: "org.briefs.applicants.view",
  accept: "org.briefs.applicants.accept",
  reject: "org.briefs.applicants.reject",
  events: "org.events.list.view",
  eventDraft: "org.events.draft.create",
  eventEdit: "org.events.draft.edit",
  eventPublish: "org.events.event.publish",
  eventCancel: "org.events.event.cancel",
  walkins: "org.events.walkins.decide",
  roster: "org.roster.list.view",
  inbox: "org.inbox.threads.view",
  read: "org.inbox.messages.read",
  sendText: "org.inbox.messages.send_text",
  sendLink: "org.inbox.messages.send_link",
  sendDocument: "org.inbox.messages.send_document",
  sendMedia: "org.inbox.messages.send_media",
  sendVoice: "org.inbox.messages.send_voice",
  pin: "org.inbox.messages.pin",
  notes: "org.inbox.notes.write",
  deals: "org.deals.list.view",
  dealCreate: "org.deals.deal.create",
  dealComplete: "org.deals.deal.complete",
  terms: "org.contracts.terms.view",
  contractDraft: "org.contracts.draft.create",
  contractSend: "org.contracts.version.send",
  contractAccept: "org.contracts.version.accept",
  sign: "org.contracts.signature.sign",
  deliverables: "org.deliverables.list.view",
  reviewDeliverable: "org.deliverables.review.approve",
  reviewChanges: "org.deliverables.review.request_changes",
  payments: "org.payments.status.view",
  paymentSummary: "org.payments.summary.view",
  amounts: "org.payments.amounts.view",
  fund: "org.payments.hold.place",
  release: "org.payments.release.execute",
  releaseSecond: "org.payments.release.second_approve",
  refund: "org.payments.refund.request",
  approvals: "org.approvals.queue.view",
  approveBrief: "org.approvals.brief_publish.decide",
  approveEvent: "org.approvals.event_publish.decide",
  approveContract: "org.approvals.contract_send.decide",
  approveRelease: "org.approvals.release.decide",
  disputeRaise: "org.disputes.dispute.raise",
  disputeRequest: "org.disputes.dispute.request",
  disputeDetails: "org.disputes.details.view",
  disputeEvidence: "org.disputes.evidence.upload",
  disputeDecide: "org.disputes.outcome.decide",
  reviewSubmit: "org.reviews.review.submit",
  calendar: "org.calendar.entries.view",
  calendarCreate: "org.calendar.entries.create",
  calendarEdit: "org.calendar.entries.edit",
  portfolio: "org.portfolio.draft.view",
  portfolioEdit: "org.portfolio.basics.edit",
  team: "org.team.members.view",
  staffCreate: "org.team.staff.create",
  assignRole: "org.team.members.assign_role",
  offboard: "org.team.members.offboard",
  roles: "org.team.roles.view",
  roleCreate: "org.team.roles.create",
  roleEdit: "org.team.roles.edit",
  roleArchive: "org.team.roles.archive",
  effective: "org.team.effective.view",
  authorityFlags: "org.team.authority.set_flags",
  authorityLimits: "org.team.authority.set_limits",
  branches: "org.branches.list.view",
  branchBudgets: "org.branches.budgets.set",
  audit: "org.audit.activity.view",
  auditMoney: "org.audit.money.view",
  auditExport: "org.audit.log.export",
  settings: "org.settings.general.view",
  settingsEdit: "org.settings.general.edit",
  talent: "org.talent.roster.view",
  opportunities: "org.opportunities.briefs.view",
  campaigns: "org.campaigns.list.view",
  agencies: "org.agencies.directory.view",
  agencyDecide: "org.agencies.requests.decide",
  brands: "org.brands.directory.view",
  pitches: "org.pitches.list.view",
};

const CREATOR = {
  dashboard: "creator.dashboard.home.view",
  briefs: "creator.findwork.briefs.view",
  apply: "creator.findwork.briefs.apply",
  saveBrief: "creator.findwork.briefs.save",
  discoverable: "creator.profile.discoverable.toggle",
  sideChannelRead: "creator.inbox.side_channel.read",
  sideChannelWrite: "creator.inbox.side_channel.write",
  withdrawApplication: "creator.findwork.applications.withdraw",
  events: "creator.findwork.events.view",
  joinEvent: "creator.findwork.events.join",
  leaveEvent: "creator.findwork.events.leave",
  invites: "creator.invites.list.view",
  inviteDetails: "creator.invites.details.view",
  inviteAccept: "creator.invites.invite.accept",
  inviteDecline: "creator.invites.invite.decline",
  applications: "creator.invites.applications.view",
  inbox: "creator.inbox.threads.view",
  read: "creator.inbox.messages.read",
  sendText: "creator.inbox.messages.send_text",
  sendLink: "creator.inbox.messages.send_link",
  sendDocument: "creator.inbox.messages.send_document",
  sendMedia: "creator.inbox.messages.send_media",
  sendVoice: "creator.inbox.messages.send_voice",
  pin: "creator.inbox.messages.pin",
  deleteOwn: "creator.inbox.messages.delete_own",
  search: "creator.inbox.search.use",
  terms: "creator.contracts.terms.view",
  amounts: "creator.contracts.amounts.view",
  counter: "creator.contracts.version.propose",
  acceptVersion: "creator.contracts.version.accept",
  sign: "creator.contracts.signature.sign_delegated",
  deliverables: "creator.deliverables.list.view",
  upload: "creator.deliverables.draft.upload",
  submit: "creator.deliverables.work.submit",
  resubmit: "creator.deliverables.work.resubmit",
  comments: "creator.deliverables.comments.reply",
  money: "creator.money.status.view",
  moneyAmounts: "creator.money.amounts.view",
  earnings: "creator.money.earnings.view",
  payout: "creator.money.payout.change",
  disputeRaise: "creator.disputes.dispute.raise",
  disputeDetails: "creator.disputes.details.view",
  disputeEvidence: "creator.disputes.evidence.prepare",
  disputeDecide: "creator.disputes.outcome.decide",
  reviewSubmit: "creator.reviews.review.submit",
  network: "creator.network.directory.view",
  connections: "creator.network.connections.view",
  collabDraft: "creator.network.requests.draft",
  collabSend: "creator.network.requests.send",
  collabDecide: "creator.network.requests.decide",
  calendar: "creator.calendar.entries.view",
  calendarCreate: "creator.calendar.entries.create",
  calendarEdit: "creator.calendar.entries.edit",
  profile: "creator.profile.mediakit.view",
  profileBio: "creator.profile.mediakit.edit_bio",
  profilePortfolio: "creator.profile.mediakit.edit_portfolio",
  profilePlatforms: "creator.profile.mediakit.edit_platforms",
  rates: "creator.profile.rates.edit",
  rateSuggest: "creator.profile.rates.suggest",
  rateFloor: "creator.profile.rate_floor.view",
  activity: "creator.activity.own.view",
  team: "creator.team.managers.manage",
  agencyRequests: "creator.agency.requests.decide",
};

const MATRIX = {
  manageTeam: [ORG.staffCreate, ORG.assignRole, ORG.offboard, ORG.roleCreate],
  setLimits: [ORG.authorityLimits, ORG.branchBudgets],
  editPortfolio: [ORG.portfolioEdit],
  discover: [ORG.discover, ORG.mediakit, ORG.outreachStatus],
  claimInvite: [ORG.claim, ORG.releaseClaim, ORG.invite, ORG.inviteWithdraw, ORG.handoff],
  draftBrief: [ORG.briefDraft, ORG.briefEdit, ORG.eventDraft, ORG.eventEdit],
  publishBrief: [ORG.briefPublish, ORG.briefClose, ORG.eventPublish, ORG.eventCancel],
  hostEvent: [ORG.eventPublish, ORG.eventCancel],
  handleApplications: [ORG.accept, ORG.reject, ORG.walkins],
  chat: [ORG.inbox, ORG.read, ORG.sendText, ORG.pin, ORG.notes],
  draftContract: [ORG.dealCreate, ORG.contractDraft, ORG.contractSend],
  signContract: [ORG.sign],
  fund: [ORG.fund],
  approveDeliverable: [ORG.reviewDeliverable, ORG.reviewChanges, ORG.dealComplete],
  release: [ORG.release, ORG.releaseSecond, ORG.approveRelease],
  raiseDispute: [ORG.disputeRaise, ORG.disputeRequest],
  resolveDispute: [ORG.disputeDecide],
  writeReview: [ORG.reviewSubmit],
  viewPayments: [ORG.payments, ORG.paymentSummary, ORG.amounts],
  exportData: [ORG.exportDiscover, ORG.auditExport],
  viewAudit: [ORG.audit, ORG.auditMoney],
};

const entries = (source) => {
  const effective = source?.effective || source?.workspace?.effective || source?.person?.effective || [];
  return Array.isArray(effective) ? effective : [];
};
export const grants = (source, key) => entries(source).filter((p) => p.key === key);
export const can = (source, key) => grants(source, key).length > 0;
export const canAny = (source, keys) => (keys || []).some((key) => can(source, key));
export const grant = (source, key) => grants(source, key)[0] || null;
export const brandCan = (person, action) => (canAny(person, MATRIX[action]) ? "y" : "n");
export const brandMay = (person, action) => canAny(person, MATRIX[action]);

// ---- navigation -----------------------------------------------------------
// Any of these opens the brand Agencies page; each tab inside checks its own key.
export const BRAND_AGENCY_KEYS = ["org.agencies.directory.view", "org.agencies.requests.decide", "org.agencies.pitches.view", "org.agencies.creators.view"];
export const BRAND_NAV = [
  { to: "/brand/dashboard", label: "Dashboard", icon: "LayoutDashboard", end: true, keys: [ORG.dashboard] },
  { to: "/brand/discover", label: "Discover Creators", icon: "Search", keys: [ORG.discover] },
  { to: "/brand/briefs", label: "Briefs", icon: "FileText", keys: [ORG.briefs] },
  { to: "/brand/events", label: "Events", icon: "Ticket", keys: [ORG.events] },
  { to: "/brand/roster", label: "Roster", icon: "Users", group: "Workspace", keys: [ORG.roster] },
  { to: "/brand/inbox", label: "Inbox", icon: "MessageSquare", group: "Workspace", badge: "inbox", keys: [ORG.inbox] },
  { to: "/brand/deals", label: "Deals", icon: "Handshake", group: "Workspace", keys: [ORG.deals] },
  { to: "/brand/calendar", label: "Calendar", icon: "Calendar", group: "Workspace", keys: [ORG.calendar] },
  { to: "/brand/portfolio", label: "Company Portfolio", icon: "Building2", group: "Company", keys: [ORG.portfolio, ORG.portfolioEdit] },
  { to: "/brand/approvals", label: "Approvals", icon: "ShieldCheck", group: "Company", keys: [ORG.approvals] },
  { to: "/brand/agencies", label: "Agencies", icon: "Briefcase", group: "Company", keys: BRAND_AGENCY_KEYS },
  { to: "/brand/team", label: "Team & Access", icon: "KeyRound", group: "Company", keys: [ORG.team, ORG.roles] },
  { to: "/brand/audit", label: "Audit log", icon: "ScrollText", group: "Company", keys: ["org.audit.own.view", "org.audit.activity.view", "org.audit.money.view", "org.audit.security.view"] },
  { to: "/brand/settings", label: "Settings", icon: "Settings", group: "Company", keys: ["org.settings.general.view"] },
];

export const CREATOR_NAV = [
  { to: "/creator/dashboard", label: "Dashboard", icon: "LayoutDashboard", end: true, keys: [CREATOR.dashboard] },
  { to: "/creator/find-work", label: "Find Work", icon: "Search", keys: [CREATOR.briefs] },
  { to: "/creator/invites", label: "Invites & Applications", icon: "Mail", keys: [CREATOR.invites] },
  { to: "/creator/network", label: "Network", icon: "Share2", keys: [CREATOR.network] },
  { to: "/creator/inbox", label: "Inbox", icon: "MessageSquare", group: "Workspace", badge: "inbox", keys: [CREATOR.inbox] },
  { to: "/creator/deals", label: "Deals", icon: "Handshake", group: "Workspace", keys: [CREATOR.terms, CREATOR.deliverables] },
  { to: "/creator/earnings", label: "Earnings", icon: "Wallet", group: "Workspace", keys: [CREATOR.earnings] },
  { to: "/creator/calendar", label: "Calendar", icon: "Calendar", group: "Workspace", keys: [CREATOR.calendar] },
  { to: "/creator/profile", label: "Profile", icon: "UserRound", group: "Account", keys: [CREATOR.profile] },
  { to: "/creator/team", label: "Team & Manager", icon: "KeyRound", group: "Account", keys: [CREATOR.team], ownerOnly: true },
  { to: "/creator/agency", label: "Agency", icon: "Building2", group: "Account", keys: [CREATOR.team], ownerOnly: true },
  { to: "/creator/activity", label: "Activity", icon: "Activity", group: "Account", keys: [CREATOR.activity] },
];

const BINDING = new Set(["respondInvite", "joinEvent", "apply", "counter", "sign", "submit"]);
const CAP_KEYS = {
  calendar: [CREATOR.calendar, CREATOR.calendarCreate, CREATOR.calendarEdit],
  invitesView: [CREATOR.invites, CREATOR.applications, CREATOR.events],
  briefs: [CREATOR.briefs], chat: [CREATOR.inbox, CREATOR.read, CREATOR.sendText],
  contract: [CREATOR.terms, CREATOR.amounts], apply: [CREATOR.apply, CREATOR.withdrawApplication],
  counter: [CREATOR.counter], respondInvite: [CREATOR.inviteAccept, CREATOR.inviteDecline],
  joinEvent: [CREATOR.joinEvent], submit: [CREATOR.upload, CREATOR.submit, CREATOR.resubmit],
  editKit: [CREATOR.profileBio, CREATOR.profilePortfolio, CREATOR.profilePlatforms],
  payStatus: [CREATOR.money], payAmounts: [CREATOR.moneyAmounts], earnings: [CREATOR.earnings],
  disputeDetails: [CREATOR.disputeDetails], sign: [CREATOR.sign], network: [CREATOR.network, CREATOR.collabDraft],
  collabSend: [CREATOR.collabSend, CREATOR.collabDecide], review: [CREATOR.reviewSubmit],
  dispute: [CREATOR.disputeRaise, CREATOR.disputeDecide], rates: [CREATOR.rates, CREATOR.rateFloor],
  team: [CREATOR.team], payout: [CREATOR.payout], identity: ["creator.security.identity.change"],
  security: ["creator.security.settings.change"],
};

export function managerEntry(state, session) {
  if (!session?.isManager) return null;
  return state.creatorSettings.managers.find((m) => m.key === session.key) || null;
}

// "y", "ask" (waits for the creator), or "n". Manager scope is the server's effective permissions,
// never a preset rank.
export function creatorCan(state, session, cap) {
  if (!session?.isManager) return canAny(session, CAP_KEYS[cap] || []) ? "y" : "n";
  const m = managerEntry(state, session);
  if (!m || m.status !== "active") return "n";
  if (!canAny(session, CAP_KEYS[cap] || [])) return "n";
  if (BINDING.has(cap) && m.toggles?.askFirst) return "ask";
  return "y";
}

export const AGENCY_NAV = [
  { to: "/agency/dashboard", label: "Dashboard", icon: "LayoutDashboard", end: true, keys: ["org.dashboard.home.view"] },
  { to: "/agency/find-creators", label: "Find Creators", icon: "Search", keys: ["org.talent.creators.search"] },
  { to: "/agency/talent", label: "Talent", icon: "Users", keys: ["org.talent.roster.view", "org.talent.requests.view"] },
  { to: "/agency/opportunities", label: "Opportunities", icon: "Briefcase", keys: ["org.opportunities.briefs.view"] },
  { to: "/agency/brands", label: "Brands", icon: "Handshake", group: "Workspace", keys: ["org.brands.directory.view"] },
  { to: "/agency/campaigns", label: "Pitches & Campaigns", icon: "Megaphone", group: "Workspace", keys: ["org.pitches.list.view", "org.campaigns.list.view"] },
  { to: "/agency/inbox", label: "Inbox", icon: "MessageSquare", group: "Workspace", badge: "inbox", keys: ["org.inbox.threads.view"] },
  { to: "/agency/team", label: "Team & Access", icon: "KeyRound", group: "Company", keys: ["org.team.members.view", "org.team.roles.view"] },
  { to: "/agency/branches", label: "Branches", icon: "GitBranch", group: "Company", keys: ["org.branches.list.view"] },
  { to: "/agency/portfolio", label: "Agency Portfolio", icon: "Building2", group: "Company", keys: ["org.portfolio.draft.view", "org.portfolio.basics.edit"] },
];

export function navFor(state, session) {
  if (!session) return [];
  if (session.persona === "agency") return AGENCY_NAV.filter((n) => canAny(session, n.keys)).map((n) => ({ ...n, state: "ok" }));
  if (session.persona === "brand") {
    return BRAND_NAV.filter((n) => canAny(session, n.keys)).map((n) => ({ ...n, state: "ok" }));
  }
  if (!session.isManager) return CREATOR_NAV.map((n) => ({ ...n, state: "ok" }));
  return CREATOR_NAV.filter((n) => !n.ownerOnly).map((n) => ({ ...n, state: canAny(session, n.keys) ? "ok" : "locked" }));
}

// Collapses a nav list into ordered sections. Items with no `group` form the
// leading unlabelled section, matching the sidebar reference.
export function groupNav(nav) {
  const out = [];
  for (const item of nav) {
    const name = item.group || "";
    const last = out[out.length - 1];
    if (last && last.name === name) last.items.push(item);
    else out.push({ name, items: [item] });
  }
  return out;
}

// ---- resource-aware checks -------------------------------------------------
const owns = (person, resource) => {
  if (!resource) return false;
  const owner = resource.ownerId || resource.contactId || resource.owner_member_id;
  return owner === person.id || (resource.participants || []).includes(person.id);
};
function scopeAllows(source, key, resource) {
  const list = grants(source, key);
  if (!list.length) return false;
  return list.some((g) => {
    if (g.scope === "organization") return true;
    if (g.scope === "branch") {
      if (resource?.branchId) return resource.branchId === g.branch_id;
      return !resource?.branch || resource.branch === source.person?.branch || resource.branch === source.branch;
    }
    if (g.scope === "own") return owns(source.person || source, resource);
    return false;
  });
}

export function canSeeDeal(session, deal) {
  if (session.persona === "creator") return deal.creatorId === session.creatorId;
  return scopeAllows(session, ORG.deals, deal);
}
export const canSeeTerms = (state, session) => can(session, CREATOR.terms) || can(session, ORG.terms);
export const canSeePayAmounts = (state, session) => can(session, CREATOR.moneyAmounts) || can(session, ORG.amounts);

const APPROVAL_KEYS = {
  publish: [ORG.approveBrief, ORG.approveEvent], contract: [ORG.approveContract],
  release: [ORG.approveRelease], handoff: [ORG.handoff], dispute: [ORG.disputeDecide],
};
export function canDecideApproval(state, session, ap) {
  if (typeof ap.canDecide === "boolean") return ap.canDecide;
  if (session.persona !== "brand" || ap.status !== "pending" || ap.requesterId === session.person.id) return false;
  return canAny(session, APPROVAL_KEYS[ap.type] || []);
}

const deny = (reason) => ({ ok: false, reason });
const allow = { ok: true };
const need = (session, keys, reason) => (canAny(session, keys) ? null : deny(reason));
const ACTION_KEYS = {
  CLAIM: [ORG.claim], CLAIM_MANY: [ORG.claim], SEND_INVITES: [ORG.invite], INVITE_WITHDRAW: [ORG.inviteWithdraw],
  RELEASE_CLAIM: [ORG.releaseClaim], FORCE_REASSIGN: [ORG.reassign], REQUEST_HANDOFF: [ORG.handoff],
  BRIEF_SAVE: [ORG.briefDraft, ORG.briefEdit], EVENT_SAVE: [ORG.eventDraft, ORG.eventEdit],
  BRIEF_PUBLISH: [ORG.briefPublish, ORG.briefRequest], EVENT_PUBLISH: [ORG.eventPublish, ORG.eventEdit],
  BRIEF_CLOSE: [ORG.briefClose], EVENT_CANCEL: [ORG.eventCancel],
  APPLICATION_DECIDE: [ORG.accept, ORG.reject], EVENT_DECIDE: [ORG.walkins],
  MESSAGE: [ORG.sendText], PIN_MESSAGE: [ORG.pin], NOTE: [ORG.notes],
  DEAL_CREATE: [ORG.dealCreate], CONTRACT_SEND: [ORG.contractSend], CONTRACT_ACCEPT: [ORG.contractAccept],
  SIGN_BRAND: [ORG.sign], FUND: [ORG.fund], REVIEW_DELIVERABLE: [ORG.reviewDeliverable, ORG.reviewChanges],
  RELEASE: [ORG.release, ORG.releaseSecond], DISPUTE_RAISE: [ORG.disputeRaise, ORG.disputeRequest],
  DISPUTE_EVIDENCE: [ORG.disputeEvidence], DISPUTE_DECIDE: [ORG.disputeDecide],
  DISPUTE_AI: [ORG.disputeDetails], DISPUTE_PANEL: [ORG.disputeDetails],
  DEAL_COMPLETE: [ORG.dealComplete], REVIEW_SUBMIT: [ORG.reviewSubmit],
  TEAM_SET_ROLE: [ORG.assignRole], TEAM_OFFBOARD: [ORG.offboard],
  CUSTOM_ROLE_SAVE: [ORG.roleCreate], APPROVAL_DECIDE: [ORG.approvals],
  TASK_ADD: [ORG.calendarCreate], TASK_DELETE: [ORG.calendarEdit],
  AUDIT_NOTE: [], ACCESS_REQUEST: [],
};

const CREATOR_ACTIONS = {
  INVITE_RESPOND: [CREATOR.inviteAccept, CREATOR.inviteDecline], EVENT_JOIN: [CREATOR.joinEvent],
  EVENT_LEAVE: [CREATOR.leaveEvent], APPLY: [CREATOR.apply], APPLICATION_WITHDRAW: [CREATOR.withdrawApplication],
  MESSAGE: [CREATOR.sendText], NOTE: [CREATOR.sendText], PIN_MESSAGE: [CREATOR.pin],
  CONTRACT_COUNTER: [CREATOR.counter], CONTRACT_ACCEPT: [CREATOR.acceptVersion], SIGN_CREATOR: [CREATOR.sign],
  SUBMIT_DELIVERABLE: [CREATOR.submit, CREATOR.resubmit], DELIVERABLE_START: [CREATOR.upload],
  PROFILE_SAVE: [CREATOR.profileBio, CREATOR.profilePortfolio, CREATOR.profilePlatforms],
  PROFILE_BIO_SAVE: [CREATOR.profileBio], PROFILE_PORTFOLIO_SAVE: [CREATOR.profilePortfolio],
  PLATFORMS_SAVE: [CREATOR.profilePlatforms], MEDIA_SET: [CREATOR.profileBio], MEDIA_CLEAR: [CREATOR.profileBio],
  DISCOVERABLE_SET: [CREATOR.discoverable],
  RATE_SUGGEST: [CREATOR.rateSuggest], RATE_SUGGESTION_WITHDRAW: [CREATOR.rateSuggest], RATE_SUGGESTION_DECIDE: [CREATOR.rates],
  FINDWORK_BRIEF_SAVE: [CREATOR.saveBrief],
  COLLAB_DRAFT_SAVE: [CREATOR.collabDraft], COLLAB_DRAFT_DISCARD: [CREATOR.collabDraft], COLLAB_DRAFT_SEND: [CREATOR.collabSend],
  RATES_SAVE: [CREATOR.rates], DISPUTE_RAISE: [CREATOR.disputeRaise], DISPUTE_DECIDE: [CREATOR.disputeDecide],
  DISPUTE_EVIDENCE: [CREATOR.disputeEvidence], REVIEW_SUBMIT: [CREATOR.reviewSubmit],
  COLLAB_REQUEST: [CREATOR.collabSend], COLLAB_DECIDE: [CREATOR.collabDecide],
  MANAGER_INVITE: [CREATOR.team], MANAGER_REVOKE: [CREATOR.team], MANAGER_SETTINGS: [CREATOR.team],
  ROUTING: [CREATOR.team], PAYOUT_CHANGE: [CREATOR.payout],
  TASK_ADD: [CREATOR.calendarCreate], TASK_DELETE: [CREATOR.calendarEdit],
  ACCESS_REQUEST: [], AUDIT_NOTE: [], MANAGER_ACTION_CANCEL: [],
  ACCESS_DECIDE: [CREATOR.team], MANAGER_ACTION_APPROVE: [CREATOR.team], MANAGER_ACTION_REJECT: [CREATOR.team],
};

// Returns { ok }, { ok, queue } for creator Ask-me-first, or { ok:false, reason }.
export function authorize(state, session, a) {
  if (!session) return deny("Sign in to continue.");
  if (session.persona === "creator") {
    const keys = CREATOR_ACTIONS[a.type];
    if (keys === undefined) return deny("This action is not available.");
    if (!keys.length) return allow;
    if (!canAny(session, keys)) return deny("Your manager scope does not include this.");
    const cap = a.type === "INVITE_RESPOND" ? "respondInvite" : a.type === "APPLY" ? "apply"
      : a.type === "CONTRACT_COUNTER" ? "counter" : a.type === "SIGN_CREATOR" || a.type === "CONTRACT_ACCEPT" ? "sign"
      : a.type === "SUBMIT_DELIVERABLE" ? "submit" : null;
    if (cap === "sign" && creatorCan(state, session, cap) === "ask") return deny("With Ask me first on, only the creator can sign or accept.");
    if (cap && creatorCan(state, session, cap) === "ask") return { ok: true, queue: true };
    return allow;
  }
  const keys = ACTION_KEYS[a.type];
  if (keys === undefined) return deny("This action is not available.");
  if (!keys.length) return allow;
  if (a.type === "APPROVAL_DECIDE") {
    const ap = state.approvals.find((x) => x.id === a.approvalId);
    return ap && canDecideApproval(state, session, ap) ? allow : deny("This request is not yours to decide, or is above your limit.");
  }
  const missing = need(session, keys, "Your role does not include this action.");
  if (missing) return missing;
  if (a.type === "FORCE_REASSIGN") return can(session, ORG.reassign) ? allow : deny("Only someone with reassignment permission can do this.");
  // Resource scope is also enforced by the server; this keeps the button honest.
  const deal = a.dealId ? state.deals.find((d) => d.id === a.dealId) : null;
  const thread = a.threadId ? state.threads.find((t) => t.id === a.threadId) : null;
  const resource = deal || thread;
  if (resource) {
    const key = keys[0];
    if (!scopeAllows(session, key, resource)) return deny("This belongs to another branch or owner.");
  }
  return allow;
}

export { ORG, CREATOR };