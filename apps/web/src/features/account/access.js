// Allow only internal destinations; never forward arbitrary OAuth return URLs.
export function safeReturn(value){
  if(typeof value!=="string" || !/^\/(?:messages|brand|creator)(?:\/[^?#\\]*)?$/.test(value) || value.includes("//") || value.split("/").some(p=>p==="."||p==="..") || /%|\s/.test(value))return "/workspace";
  return value;
}
export const inboxSides=account=>account?.inbox_sides||[];
export function routeDecision(account, side, path){
  if(!account?.sides?.includes(side))return "denied";
  if(path==="inbox")return inboxSides(account).includes(side)?"allowed":"denied";
  if(path==="")return "workspace";
  const policies={
    brand:{discover:["brand.creators.discover"],briefs:["brand.briefs.draft","brand.creators.discover"],events:["brand.events.draft","brand.creators.discover"],roster:["brand.creators.discover"],deals:["brand.deals.view"],calendar:["brand.deals.view"],portfolio:["brand.portfolio.edit","brand.deals.view"],approvals:["brand.approvals.view_queue"],team:["brand.team.view"]},
    creator:{"find-work":["creator.briefs.apply"],invites:["creator.invites.view"],network:["creator.collab.draft"],deals:["creator.calendar.view"],calendar:["creator.calendar.view"],profile:["creator.mediakit.edit"],team:["creator.managers.manage"],activity:["creator.activity.view_own"]},
  };
  const needed=policies[side]?.[path];
  if(!needed||!account.workspaces?.some(w=>w.side===side&&w.permissions.some(g=>needed.includes(g.permission_key))))return "denied";
  if ((side==="brand" && path==="discover") || (side==="creator" && path==="profile")) return "allowed";
  // Other business screens currently operate on demo data. Never present
  // those client-side reducers as authenticated, server-enforced functionality.
  return "unavailable";
}
