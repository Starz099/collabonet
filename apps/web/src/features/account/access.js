import { BRAND_AGENCY_KEYS, canAny } from "../../lib/perms.js";

// Allow only internal destinations; never forward arbitrary OAuth return URLs.
export function safeReturn(value){
  if(typeof value!=="string" || !/^\/(?:messages|brand|creator|agency)(?:\/[^?#\\]*)?$/.test(value) || value.includes("//") || value.split("/").some(p=>p==="."||p==="..") || /%|\s/.test(value))return "/workspace";
  return value;
}
export const inboxSides=account=>account?.inbox_sides||[];

// An agency is a brand-side organization of kind "agency" with its own persona and shell.
export const personaOf=w=>w?.side==="brand"&&w.kind==="agency"?"agency":w?.side;
export const personasOf=account=>account?.workspaces?.length?[...new Set(account.workspaces.map(personaOf))]:(account?.sides||[]);

const ROUTES = {
  brand: {
    discover: ["org.discover.search.run"],
    briefs: ["org.briefs.list.view"],
    events: ["org.events.list.view"],
    roster: ["org.roster.list.view"],
    deals: ["org.deals.list.view"],
    calendar: ["org.calendar.entries.view"],
    portfolio: ["org.portfolio.draft.view", "org.portfolio.basics.edit"],
    approvals: ["org.approvals.queue.view"],
    agencies: BRAND_AGENCY_KEYS,
    audit: ["org.audit.own.view", "org.audit.activity.view", "org.audit.money.view", "org.audit.security.view"],
    settings: ["org.settings.general.view"],
    team: ["org.team.members.view", "org.team.roles.view"],
  },
  agency: {
    dashboard: ["org.dashboard.home.view"],
    "find-creators": ["org.talent.creators.search"],
    talent: ["org.talent.roster.view", "org.talent.requests.view"],
    team: ["org.team.members.view", "org.team.roles.view"],
    branches: ["org.branches.list.view"],
    opportunities: ["org.opportunities.briefs.view"],
    brands: ["org.brands.directory.view"],
    campaigns: ["org.pitches.list.view", "org.campaigns.list.view"],
    portfolio: ["org.portfolio.draft.view", "org.portfolio.basics.edit"],
  },
  creator: {
    "find-work": ["creator.findwork.briefs.view"],
    invites: ["creator.invites.list.view"],
    network: ["creator.network.directory.view"],
    deals: ["creator.deals.list.view"],
    calendar: ["creator.calendar.entries.view"],
    profile: ["creator.profile.mediakit.view"],
    team: ["creator.team.managers.manage"],
    agency: ["creator.agency.requests.decide"],
    activity: ["creator.activity.own.view"],
    earnings: ["creator.money.earnings.view"],
  },
};

// Agency inbox: the account has inbox access on the workspace's side and the workspace holds org.inbox.threads.view.
export const agencyInboxWorkspaces=account=>(account?.workspaces||[]).filter(w=>personaOf(w)==="agency"&&inboxSides(account).includes(w.side)&&canAny(w,["org.inbox.threads.view"]));
export const agencyInboxAllowed=(account,workspaceId)=>agencyInboxWorkspaces(account).some(w=>!workspaceId||w.id===workspaceId);
// Which threads an inbox lists. Agency threads belong to the active agency workspace only; brand and creator inboxes never show them.
export const threadsFor=(conversations,side,workspaceId)=>(conversations||[]).filter(t=>side==="agency"?t.side==="agency"&&t.thread_type==="brand_agency"&&t.workspace_id===workspaceId:t.side===side&&t.thread_type!=="brand_agency");

// Deny by default. Only the server's effective permissions for this workspace count.
export function routeDecision(account, side, path){
  if(!personasOf(account).includes(side)) return "denied";
  if(path==="inbox") return side==="agency" ? (agencyInboxWorkspaces(account).length?"allowed":"denied") : inboxSides(account).includes(side) ? "allowed" : "denied";
  if(path==="") return "allowed";
  const needed = ROUTES[side]?.[path];
  if(!needed) return "denied";
  return account.workspaces?.some(w=>personaOf(w)===side && canAny(w, needed)) ? "allowed" : "denied";
}