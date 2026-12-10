// User types from the design doc (docs/source "real real flow", docs/design/sql/01, 02, 16).
// Dev-only: used by the "Test as..." buttons to sign in one fixed test account per type.
export const TEST_USER_GROUPS = [
  {
    label: "Brand (sponsor) team",
    users: [
      { key: "brand-owner", name: "Owner", hint: "signup_persona=brand, org role owner" },
      { key: "brand-manager", name: "Brand Manager", hint: "org role brand_manager" },
      { key: "branch-manager", name: "Branch Manager", hint: "org role branch_manager" },
      { key: "brand-finance", name: "Finance", hint: "org role finance" },
      { key: "brand-marketing", name: "Marketing Employee", hint: "org role marketing" },
      { key: "brand-viewer", name: "Viewer", hint: "org role viewer" },
    ],
  },
  {
    label: "Creator side",
    users: [
      { key: "creator", name: "Creator", hint: "signup_persona=creator" },
      { key: "manager-scheduler", name: "Manager: Scheduler", hint: "creator manager preset scheduler" },
      { key: "manager-negotiator", name: "Manager: Negotiator", hint: "creator manager preset negotiator" },
      { key: "manager-operator", name: "Manager: Operator", hint: "creator manager preset operator" },
    ],
  },
  {
    label: "CollaboNet staff",
    users: [
      { key: "staff-support", name: "Support", hint: "platform_staff support" },
      { key: "staff-panel", name: "Panel Reviewer", hint: "platform_staff panel_reviewer" },
      { key: "staff-admin", name: "Admin", hint: "platform_staff admin" },
    ],
  },
];

export const testEmail = (key) => `collabonet.test+${key}@example.com`;

export function testUserForEmail(email) {
  for (const g of TEST_USER_GROUPS) {
    const u = g.users.find((x) => testEmail(x.key) === email);
    if (u) return { ...u, group: g.label };
  }
  return null;
}
