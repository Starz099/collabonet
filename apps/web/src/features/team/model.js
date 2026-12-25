// Pure helpers for Team & Access (flow v3, sections 7, 14.5 and 21). Every value comes from the API;
// nothing here lists roles, branches or people.

export const USERNAME = /^[a-z0-9._-]{3,40}$/;
export const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const LIMIT_FIELDS = ["approval_limit", "signing_limit", "release_limit", "spend_limit"];
export const FLAG_FIELDS = ["is_authorized_signatory", "is_funder"];

// One row of GET /team or a staff payload (POST /staff, GET /staff/{id}).
export function staffRow(row) {
  const roles = row.roles?.length
    ? row.roles.map((r) => ({ id: r.role_id, name: r.role, branchId: r.branch_id || null, branch: r.branch || null, validUntil: r.valid_until || null }))
    : (row.custom_roles || []).map((r) => ({ id: r.id, name: r.name, branchId: null, branch: null, validUntil: null }));
  return {
    id: row.member_id, name: row.name || row.username || "", username: row.username || null, email: row.email || null,
    contactEmail: row.contact_email || null, accountKind: row.account_kind || null, isStaff: row.account_kind === "company_staff",
    jobTitle: row.job_title || "", status: row.status || "active", isOwner: !!row.is_owner,
    homeBranchId: row.home_branch_id || null, homeBranch: row.home_branch || null,
    branchId: row.branch_id || null, branch: row.branch || null,
    authority: row.authority || null, roles,
  };
}

export function filterMembers(rows, { branchId = "", query = "", status = "" } = {}) {
  const q = query.trim().toLowerCase();
  return rows.filter((m) => {
    if (branchId && m.homeBranchId !== branchId && m.branchId !== branchId && !m.roles.some((r) => r.branchId === branchId)) return false;
    if (status && m.status !== status) return false;
    if (!q) return true;
    return [m.name, m.username, m.email, m.contactEmail, m.jobTitle, ...m.roles.map((r) => r.name)]
      .some((v) => v && v.toLowerCase().includes(q));
  });
}

export const statusTone = (status) => ({ active: "ok", suspended: "warn", removed: "muted" }[status] || "info");
export const statusLabel = (status) => ({ active: "Active", suspended: "Suspended", removed: "Offboarded" }[status] || status);

// Money: null is unlimited (the API's convention).
export function money(value, currency = "") {
  if (value == null || value === "") return "No limit";
  const n = Number(value);
  if (!Number.isFinite(n)) return String(value);
  return `${currency ? currency + " " : ""}${n.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}

// "" means unlimited (null); anything else must be a non-negative number with two decimals at most.
export function parseLimit(text) {
  const s = String(text ?? "").trim().replace(/,/g, "");
  if (!s) return { ok: true, value: null };
  if (!/^\d+(\.\d{1,2})?$/.test(s)) return { ok: false, error: "Use a number with up to two decimals, or leave it empty for no limit." };
  return { ok: true, value: s };
}

// Draft for the Authority modal from the API authority object.
export function authorityDraft(authority) {
  const a = authority || {};
  const draft = {};
  for (const f of FLAG_FIELDS) draft[f] = !!a[f];
  for (const f of LIMIT_FIELDS) draft[f] = a[f] == null ? "" : String(Number(a[f]));
  return draft;
}

// Body for PUT /members/{id}/authority: only the fields that changed and that the caller may set.
export function authorityChanges(authority, draft, { flags = true, limits = true } = {}) {
  const before = authorityDraft(authority);
  const body = {};
  const errors = [];
  if (flags) for (const f of FLAG_FIELDS) if (!!draft[f] !== before[f]) body[f] = !!draft[f];
  if (limits) for (const f of LIMIT_FIELDS) {
    const parsed = parseLimit(draft[f]);
    if (!parsed.ok) { errors.push(`${f}: ${parsed.error}`); continue; }
    const was = before[f] === "" ? null : Number(before[f]);
    const now = parsed.value == null ? null : Number(parsed.value);
    if (was !== now) body[f] = parsed.value;
  }
  return { body, errors };
}

// Offboarding result steps (POST /members/{id}/offboard) as readable lines, in the API's order.
const STEP_TEXT = {
  sessions_revoked: "Sessions ended", sign_in_blocked: "Sign-in blocked", roles_revoked: "Roles removed",
  overrides_revoked: "Personal access rules removed", claims_released: "Creator claims released",
  claims_queued: "Creator relationships queued for a new owner", claims_reassigned: "Creator relationships moved to the backup", deals_reassigned: "Deals moved to the backup",
  deals_queued: "Deals queued for a new owner", approvals_cancelled: "Pending requests cancelled",
  invites_revoked: "Invites revoked", creator_access_revoked: "Creator manager access ended", creators_notified: "Creators notified",
};
export function offboardSteps(steps) {
  return Object.entries(steps || {}).map(([key, value]) => ({
    key, label: STEP_TEXT[key] || key.replace(/_/g, " "),
    value: typeof value === "boolean" ? (value ? "Yes" : "No") : Number(value) || 0,
  }));
}

// Budgets grouped for the editor: company-wide first, then each branch by name.
export function budgetGroups(budgets) {
  const groups = new Map();
  for (const b of budgets || []) {
    const key = b.branch_id || "";
    if (!groups.has(key)) groups.set(key, { branchId: b.branch_id || null, branch: b.branch_id ? b.branch || "Branch" : "Company-wide", budgets: [] });
    groups.get(key).budgets.push(b);
  }
  return [...groups.values()].sort((a, b) => (a.branchId === null ? -1 : b.branchId === null ? 1 : a.branch.localeCompare(b.branch)));
}

// Union of the chosen roles' permissions, for POST /roles/preview. The widest scope wins.
const WIDTH = { own: 0, branch: 1, organization: 2 };
export function rolePermissions(roles, chosenIds) {
  const out = new Map();
  for (const role of roles || []) {
    if (!chosenIds.includes(role.id)) continue;
    for (const p of role.permissions || []) {
      const key = typeof p === "string" ? p : p.key;
      const scope = typeof p === "string" ? "organization" : p.scope || "organization";
      const had = out.get(key);
      if (!had || WIDTH[scope] > WIDTH[had]) out.set(key, scope);
    }
  }
  return [...out.entries()].map(([key, scope]) => ({ key, scope }));
}

// A date input value (YYYY-MM-DD) as the end of that day in UTC; "" stays null.
export const endOfDay = (date) => (date ? new Date(date + "T23:59:59Z").toISOString() : null);

// Flat list of org permission actions from GET /permissions, for the Access picker.
export function permissionActions(modules) {
  const out = [];
  for (const m of modules || []) for (const f of m.features || []) for (const a of f.actions || []) {
    if (a.owner_only) continue;
    out.push({ key: a.key, description: a.description, scopes: a.scopes || ["organization"], module: m.key, risk: a.risk });
  }
  return out;
}

// Validation for each step of the Add employee wizard. Returns the first problem, or "".
export function staffStepError(draft, step) {
  if (step >= 1) {
    if (!draft.full_name.trim()) return "Enter the person's full name.";
    if (!EMAIL.test(draft.contact_email.trim())) return "Enter a contact email the person reads, for example their Gmail.";
  }
  if (step >= 2 && !USERNAME.test(draft.username.trim().toLowerCase())) return "Usernames are 3 to 40 lowercase letters, digits, dots, dashes or underscores.";
  if (step >= 3) {
    if (!draft.branch_id) return "Choose a home branch.";
    const today = new Date().toISOString().slice(0, 10);
    if (draft.roles.some((r) => r.valid_until && r.valid_until <= today)) return "End dates must be in the future.";
  }
  return "";
}

export function staffBody(draft, stepUpId) {
  return {
    full_name: draft.full_name.trim(), username: draft.username.trim().toLowerCase(), contact_email: draft.contact_email.trim(),
    job_title: draft.job_title.trim() || null, branch_id: draft.branch_id,
    roles: draft.roles.map((r) => ({ role_id: r.role_id, branch_id: r.branch_id || null, valid_until: endOfDay(r.valid_until) })),
    step_up_event_id: stepUpId,
  };
}
