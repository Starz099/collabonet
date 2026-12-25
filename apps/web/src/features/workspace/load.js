// Load one workspace (a brand organization or a creator) from the API and build the page state.
import { api } from "../messaging/api.js";
import * as A from "./adapters.js";

// 403/404 mean "your role cannot see this": the section is empty, not an error.
async function optional(path, fallback) {
  try { return await api(path); } catch (e) { if (e.status === 403 || e.status === 404) return fallback; throw e; }
}

async function dealRooms(deals) {
  const rooms = await Promise.all(deals.map((d) => optional(`/deals/${d.id}/workspace`, null)));
  const messages = await Promise.all(rooms.map((r) => (r?.thread_id ? optional(`/conversations/${r.thread_id}/messages?limit=50`, { messages: [] }) : { messages: [] })));
  return rooms.map((room, i) => (room ? { room, messages: messages[i].messages } : null)).filter(Boolean);
}

const asMessage = (m) => ({ id: m.id, from: m.kind === "system" ? "system" : m.mine ? "me" : "other", by: m.sender_name || "CollaboNet", label: m.sender_label, text: m.body || "", t: m.created_at });

function threadsFrom(sources, deals) {
  const out = [];
  const seen = new Set();
  for (const s of sources) {
    if (!s.threadId) continue;
    const key = `${s.threadId}:${s.originId}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ id: s.threadId, creatorId: s.creatorId, branch: s.branch, contactId: s.contactId, source: { kind: s.kind, refId: s.refId, title: s.title, originType: s.originType, originId: s.originId }, participants: [], messages: [], notesBrand: [], notesCreator: [] });
  }
  for (const { deal, messages } of deals) {
    const existing = out.filter((t) => t.id === deal.threadId);
    if (existing.length) existing.forEach((t) => (t.messages = messages));
    else if (deal.threadId) out.push({ id: deal.threadId, creatorId: deal.creatorId, branch: deal.branch, contactId: deal.ownerId, source: deal.source, participants: [], messages, notesBrand: [], notesCreator: [] });
  }
  return out;
}

const empty = () => ({
  briefs: [], events: [], invites: [], applications: [], claims: {}, threads: [], deals: [], approvals: [], customRoles: [], members: [],
  audit: [], tasks: [], collab: { requests: [], connections: [], collabs: [] }, confirmations: [], accessRequests: [], lastCheck: null,
  creatorSettings: { routing: "either", payout: { account: "", cooldownUntil: null }, managers: [], profile: { bio: "", floor: 0, rates: {}, portfolio: [] } },
});

export async function loadBrand(orgId) {
  const org = `/organizations/${orgId}`;
  const [me, profile, briefs, events, apps, invites, rel, deals, approvals, team, discovered, calendar, audit] = await Promise.all([
    api(org + "/membership"), optional(org, null),
    optional(org + "/briefs", { briefs: [] }), optional(org + "/events", { events: [] }),
    optional(org + "/applications", { applications: [] }), optional(org + "/invitations?limit=100", { invitations: [] }),
    optional(org + "/relationships", null), optional(org + "/deals?limit=100", { deals: [] }),
    optional(org + "/approvals", { approvals: [] }), optional(org + "/team", null),
    optional(org + "/creators?limit=100", { creators: [] }), optional(org + "/calendar", { entries: [] }),
    optional(org + "/audit", { entries: [] }),
  ]);
  const rooms = await dealRooms(deals.deals);
  const state = empty();
  state.briefs = briefs.briefs.map(A.brief);
  state.events = events.events.map(A.event);
  const branchOf = (ref) => state.briefs.find((b) => b.id === ref)?.branch || state.events.find((e) => e.id === ref)?.branch || "";
  state.invites = invites.invitations.map((i) => A.invite(i, branchOf));
  state.applications = apps.applications.map(A.application);
  state.deals = rooms.map(({ room }) => A.deal(room));
  state.approvals = approvals.approvals.map(A.approval);
  state.audit = audit.entries.map(A.auditEntry);
  // Custom roles come with the team view only.
  state.customRoles = (team?.custom_roles || []).map(A.customRole);

  // People: everyone in the directory, with authority where the caller may see it (Team & Access).
  const authority = Object.fromEntries((team?.members || []).map((m) => [m.member_id, m.authority]));
  authority[me.member_id] = { is_authorized_signatory: me.flags.signatory, is_funder: me.flags.funder, approval_limit: me.limits.approval, signing_limit: me.limits.signing, release_limit: me.limits.release };
  const people = me.directory.map((row) => A.person(row, authority[row.member_id]));
  const self = A.person(me, authority[me.member_id]);
  if (!people.some((p) => p.id === self.id)) people.push(self);
  state.members = (team?.members || me.directory).map(A.member);
  state.tasks = calendar.entries.map((t) => A.task(t, "brand", me.member_id));

  // Creators: discovery results plus anyone the workspace already works with.
  const creators = discovered.creators.map((c) => A.creator(c));
  const known = new Set(creators.map((c) => c.id));
  const addStub = (id, name) => { if (id && !known.has(id)) { known.add(id); creators.push(A.creator({ id, display_name: name })); } };
  rooms.forEach(({ room }) => addStub(room.creator_id, room.creator_name));
  state.applications.forEach((a) => addStub(a.creatorId, a.creatorName));
  events.events.forEach((e) => (e.registrations || []).forEach((r) => addStub(r.creator_id, r.creator_name)));
  invites.invitations.forEach((i) => addStub(i.creator_id, "Creator"));
  state.claims = A.claims(rel, creators.map((c) => c.id));
  const profiles = Object.fromEntries(discovered.creators.map((c) => [c.id, A.discoveryProfile(c)]));

  const threadSources = [
    ...state.invites.filter((i) => i.status === "accepted").map((i) => ({ threadId: i.threadId, creatorId: i.creatorId, branch: i.branch, contactId: state.claims[i.creatorId]?.ownerId, kind: i.kind, refId: i.refId, title: i.title, originType: "invitation", originId: i.id })),
    ...state.applications.filter((a) => a.status === "accepted").map((a) => {
      const b = state.briefs.find((x) => x.id === a.briefId);
      return { threadId: a.threadId, creatorId: a.creatorId, branch: b?.branch, contactId: b?.ownerId, kind: "brief", refId: a.briefId, title: a.briefTitle, originType: "application", originId: a.id };
    }),
    ...events.events.flatMap((e) => (e.registrations || []).filter((r) => r.status === "confirmed" && r.thread_id).map((r) => ({ threadId: r.thread_id, creatorId: r.creator_id, branch: e.branch, contactId: e.owner_member_id, kind: "event", refId: e.id, title: e.title, originType: "event_registration", originId: r.id }))),
  ];
  state.threads = threadsFrom(threadSources, rooms.map(({ room, messages }, i) => ({ deal: state.deals[i], messages: messages.map(asMessage) })));

  const branches = me.organization.branches;
  return {
    state, profiles,
    registries: {
      org: { id: orgId, name: me.organization.name, currency: me.organization.base_currency, verification: me.organization.verification_status,
        description: profile?.description || "", tagline: profile?.tagline || "", industry: profile?.industry || "", website: profile?.website_url || "",
        branchCities: Object.fromEntries(branches.map((b) => [b.name, b.city])),
        branches: branches.map((b) => b.name), branchIds: Object.fromEntries(branches.map((b) => [b.name, b.id])),
        claimMinutes: me.organization.claim_lock_minutes || 30, cooldownDays: me.organization.decline_cooldown_days ?? 30 },
      people, creators,
    },
    self,
  };
}

export async function loadCreator(creatorId, workspace) {
  const base = `/creators/${creatorId}`;
  const isManager = !!workspace?.manager_id;
  const [team, profile, invites, apps, regs, opportunities, deals, network, activity, calendar, access, queue, context] = await Promise.all([
    // A manager's role may leave out "Names and labels of other managers" (creator.team.list.view): then
    // /team answers 404 and the manager's own entry is rebuilt from /manager-context below.
    isManager ? optional(base + "/team", null) : api(base + "/team"),
    optional(base + "/profile", null), optional(base + "/invitations?limit=100", { invitations: [] }),
    optional(base + "/applications", { applications: [] }), optional(base + "/registrations", { registrations: [] }),
    optional(base + "/opportunities", { briefs: [], events: [] }), optional(base + "/deals?limit=100", { deals: [] }),
    optional(base + "/network", null), optional(base + "/activity", { entries: [] }), optional(base + "/calendar", { entries: [] }),
    // Access requests are listed on the creator-only Team page, so a manager does not load them.
    isManager ? { requests: [] } : optional(base + "/access-requests", { requests: [] }),
    // Ask me first: the creator sees every queued action, a manager only their own.
    optional(base + "/manager-actions", { actions: [] }),
    optional(base + "/manager-context", null),
  ]);
  const rooms = await dealRooms(deals.deals);
  const state = empty();
  state.briefs = opportunities.briefs.map(A.brief);
  const me = creatorId;
  // Walk-in events from Find Work, plus events the creator registered for.
  state.events = opportunities.events.map((e) => {
    const ev = A.event(e);
    if (e.my_registration) ev.attendees = [{ creatorId: me, registrationId: e.my_registration.id, status: { pending_approval: "pending", confirmed: "confirmed", attended: "confirmed", rejected: "rejected", cancelled: "cancelled" }[e.my_registration.status] || e.my_registration.status, via: "walkin" }];
    return ev;
  });
  for (const r of regs.registrations) {
    if (state.events.some((e) => e.id === r.event_id)) continue;
    state.events.push({ id: r.event_id, title: r.event_title, orgName: r.organization_name, mode: r.via === "walk_in" ? "walkin" : "invite", status: "published", date: A.dateOf(r.starts_at), venue: "", capacity: 0, confirmedCount: 0, approval: false, paid: false, description: "", branch: "", attendees: [{ creatorId: me, registrationId: r.id, status: r.status === "pending_approval" ? "pending" : r.status, via: r.via === "walk_in" ? "walkin" : "invite" }] });
  }
  state.invites = invites.invitations.map((i) => A.invite(i));
  state.applications = apps.applications.map(A.application);
  state.deals = rooms.map(({ room }) => A.deal(room));
  state.audit = activity.entries.map(A.auditEntry);
  state.tasks = calendar.entries.map((t) => A.task(t, "creator", me));
  state.collab = A.collab(network, me);
  state.accessRequests = (access.requests || []).map(A.accessRequest);
  state.confirmations = (queue.actions || []).map(A.managerAction);
  state.managerContext = A.managerContext(context);

  const managers = (team?.managers || []).map(A.manager);
  const ownContext = state.managerContext;
  if (isManager && ownContext && !managers.some((m) => m.key === ownContext.managerId)) managers.push(A.managerFromContext(ownContext));
  state.creatorSettings = {
    routing: team?.routing_mode || "either",
    payout: A.payout(team?.payout),
    managers,
    profile: { bio: "", floor: 0, rates: {}, portfolio: [], portfolioItems: [], rateSource: {} },
  };
  let meCreator = A.creator({ id: me, display_name: workspace?.name || "Creator" });
  if (profile) {
    const r = A.rates(profile.rates);
    meCreator = A.creator(profile, { rates: r.rates, floor: profile.floor ? Number(profile.floor.amount) : 0 });
    state.creatorSettings.profile = {
      bio: profile.bio || "", floor: profile.floor ? Number(profile.floor.amount) : 0, floorCurrency: profile.floor?.currency || "INR",
      rates: r.rates, rateSource: r.source,
      portfolio: profile.portfolio.map((p) => (p.external_url ? `${p.title} | ${p.external_url}` : p.title)), portfolioItems: profile.portfolio,
    };
  }
  const creators = [meCreator, ...(network?.directory || []).map((c) => A.creator(c))];
  const known = new Set(creators.map((c) => c.id));
  for (const c of network?.connections || []) if (!known.has(c.id)) { known.add(c.id); creators.push(A.creator(c)); }

  state.threads = threadsFrom([
    ...state.invites.filter((i) => i.status === "accepted").map((i) => ({ threadId: i.threadId, creatorId: me, kind: i.kind, refId: i.refId, title: i.title, originType: "invitation", originId: i.id })),
    ...state.applications.filter((a) => a.status === "accepted").map((a) => ({ threadId: a.threadId, creatorId: me, kind: "brief", refId: a.briefId, title: a.briefTitle, originType: "application", originId: a.id })),
  ], rooms.map(({ messages }, i) => ({ deal: state.deals[i], messages: messages.map(asMessage) })));

  // The brand on the other side of the deals, for labels such as "Lumen Beverages, Mumbai".
  const orgName = state.deals[0]?.orgName || state.invites[0]?.orgName || state.applications[0]?.orgName || "";
  const people = managers.map((m) => ({ ...m }));
  return { state, profiles: {}, registries: { org: { name: orgName }, people: [], managers: people, creators, creatorMe: me }, self: null, managers };
}
