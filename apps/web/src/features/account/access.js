import { canAny } from "../../lib/perms.js";

// Allow only internal destinations; never forward arbitrary OAuth return URLs.
export function safeReturn(value){
  if(typeof value!=="string" || !/^\/(?:messages|brand|creator)(?:\/[^?#\\]*)?$/.test(value) || value.includes("//") || value.split("/").some(p=>p==="."||p==="..") || /%|\s/.test(value))return "/workspace";
  return value;
}
export const inboxSides=account=>account?.inbox_sides||[];

const ROUTES = {
  brand: {
    discover: ["org.discover.search.run"],
    briefs: ["org.briefs.list.view"],
    events: ["org.events.list.view"],
    roster: ["org.roster.list.view", "org.outreach.status.view"],
    deals: ["org.deals.list.view"],
    calendar: ["org.calendar.entries.view"],
    portfolio: ["org.portfolio.draft.view", "org.portfolio.basics.edit"],
    approvals: ["org.approvals.queue.view"],
    team: ["org.team.members.view", "org.team.roles.view"],
  },
  creator: {
    "find-work": ["creator.findwork.briefs.view"],
    invites: ["creator.invites.list.view"],
    network: ["creator.network.directory.view"],
    deals: ["creator.deals.list.view"],
    calendar: ["creator.calendar.entries.view"],
    profile: ["creator.profile.mediakit.view"],
    team: ["creator.team.managers.manage"],
    activity: ["creator.activity.own.view"],
  },
};

// Deny by default. Only the server's effective permissions for this workspace count.
export function routeDecision(account, side, path){
  if(!account?.sides?.includes(side)) return "denied";
  if(path==="inbox") return inboxSides(account).includes(side) ? "allowed" : "denied";
  if(path==="") return "allowed";
  const needed = ROUTES[side]?.[path];
  if(!needed) return "denied";
  return account.workspaces?.some(w=>w.side===side && canAny(w, needed)) ? "allowed" : "denied";
}