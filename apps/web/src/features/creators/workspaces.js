export const platforms = ["instagram", "youtube", "tiktok", "x", "linkedin", "facebook",
  "twitch", "snapchat", "pinterest", "podcast", "blog", "other"];

export function eligibleWorkspaces(account, side, permission) {
  const unique = new Map();
  for (const workspace of account?.workspaces ?? []) {
    const allowed = workspace.effective?.some(grant => grant.key === permission)
      || workspace.permissions?.some(grant => grant.permission_key === permission);
    if (workspace.side !== side || !allowed) continue;
    if (!unique.has(workspace.id) || workspace.role_key === "creator") unique.set(workspace.id, workspace);
  }
  return [...unique.values()];
}

export function discoveryPath(orgId, filters, offset) {
  const query = new URLSearchParams({ offset: String(offset) });
  for (const key of ["q", "city", "genre", "platform", "min_followers"]) {
    const value = filters[key]?.trim();
    if (value) query.set(key, value);
  }
  return `/organizations/${encodeURIComponent(orgId)}/creators?${query}`;
}

export function httpLink(value) {
  try {
    const url = new URL(value);
    if (url.protocol === "http:" || url.protocol === "https:") return url.href;
  } catch {
    return null;
  }
  return null;
}
