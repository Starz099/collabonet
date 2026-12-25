import test from "node:test";
import assert from "node:assert/strict";
import * as T from "../src/features/team/model.js";

const teamRow = {
  member_id: "m1", name: "Kiran Rao", email: null, username: "kiran.lumen", account_kind: "company_staff", job_title: "Executive",
  status: "active", role: "Viewer", branch_id: "b2", branch: "Delhi", home_branch_id: "b1", home_branch: "Mumbai", is_owner: false,
  authority: { is_authorized_signatory: false, is_funder: true, approval_limit: "5000.00", signing_limit: null, release_limit: null, spend_limit: "100.50" },
  custom_roles: [{ id: "r1", name: "Viewer" }],
};

test("staffRow maps a /team row and a staff payload", () => {
  const m = T.staffRow(teamRow);
  assert.equal(m.id, "m1");
  assert.equal(m.username, "kiran.lumen");
  assert.equal(m.isStaff, true);
  assert.equal(m.homeBranchId, "b1");
  assert.deepEqual(m.roles, [{ id: "r1", name: "Viewer", branchId: null, branch: null, validUntil: null }]);
  const staff = T.staffRow({ ...teamRow, contact_email: "k@gmail.com", roles: [{ role_id: "r1", role: "Viewer", branch_id: "b2", branch: "Delhi", valid_until: null }] });
  assert.equal(staff.contactEmail, "k@gmail.com");
  assert.deepEqual(staff.roles[0], { id: "r1", name: "Viewer", branchId: "b2", branch: "Delhi", validUntil: null });
  assert.equal(T.staffRow({ member_id: "m2", username: "x.y" }).name, "x.y");
});

test("filterMembers matches branch (home or role) and search text", () => {
  const rows = [T.staffRow(teamRow), T.staffRow({ member_id: "m2", name: "Olivia", home_branch_id: "b3", status: "suspended", custom_roles: [] })];
  assert.deepEqual(T.filterMembers(rows, { branchId: "b1" }).map((m) => m.id), ["m1"]);
  assert.deepEqual(T.filterMembers(rows, { branchId: "b3" }).map((m) => m.id), ["m2"]);
  assert.deepEqual(T.filterMembers(rows, { query: "KIRAN.l" }).map((m) => m.id), ["m1"]);
  assert.deepEqual(T.filterMembers(rows, { query: "viewer" }).map((m) => m.id), ["m1"]);
  assert.deepEqual(T.filterMembers(rows, { status: "suspended" }).map((m) => m.id), ["m2"]);
});

test("authority changes send only changed fields; empty limit is unlimited", () => {
  const draft = T.authorityDraft(teamRow.authority);
  assert.equal(draft.approval_limit, "5000");
  assert.equal(draft.signing_limit, "");
  assert.deepEqual(T.authorityChanges(teamRow.authority, draft).body, {});
  const next = { ...draft, is_funder: false, approval_limit: "", signing_limit: "1,200.5" };
  assert.deepEqual(T.authorityChanges(teamRow.authority, next).body, { is_funder: false, approval_limit: null, signing_limit: "1200.5" });
  assert.deepEqual(T.authorityChanges(teamRow.authority, next, { flags: false }).body, { approval_limit: null, signing_limit: "1200.5" });
  assert.equal(T.authorityChanges(teamRow.authority, { ...draft, spend_limit: "-3" }).errors.length, 1);
  assert.equal(T.money(null), "No limit");
  assert.equal(T.money("1500.00", "INR"), "INR 1,500");
});

test("offboard steps, budget groups and role permission union", () => {
  const steps = T.offboardSteps({ sessions_revoked: 2, sign_in_blocked: true, deals_queued: 0 });
  assert.deepEqual(steps.map((s) => s.value), [2, "Yes", 0]);
  assert.equal(steps[0].label, "Sessions ended");
  const groups = T.budgetGroups([
    { id: "g1", branch_id: "b2", branch: "Delhi" }, { id: "g2", branch_id: null }, { id: "g3", branch_id: "b1", branch: "Bengaluru" }, { id: "g4", branch_id: "b2", branch: "Delhi" },
  ]);
  assert.deepEqual(groups.map((g) => [g.branch, g.budgets.length]), [["Company-wide", 1], ["Bengaluru", 1], ["Delhi", 2]]);
  const roles = [
    { id: "r1", permissions: [{ key: "a", scope: "own" }, { key: "b", scope: "branch" }] },
    { id: "r2", permissions: [{ key: "a", scope: "organization" }] },
    { id: "r3", permissions: [{ key: "c", scope: "own" }] },
  ];
  assert.deepEqual(T.rolePermissions(roles, ["r1", "r2"]), [{ key: "a", scope: "organization" }, { key: "b", scope: "branch" }]);
});

test("add employee steps validate in order and build the POST /staff body", () => {
  const draft = { full_name: " Kiran Rao ", job_title: "", contact_email: "kiran@gmail.com", username: "Kiran.Lumen", branch_id: "", roles: [] };
  assert.equal(T.staffStepError({ ...draft, full_name: " " }, 1), "Enter the person's full name.");
  assert.match(T.staffStepError({ ...draft, contact_email: "nope" }, 1), /contact email/);
  assert.equal(T.staffStepError(draft, 2), "");
  assert.match(T.staffStepError({ ...draft, username: "a b" }, 2), /Usernames/);
  assert.equal(T.staffStepError(draft, 3), "Choose a home branch.");
  assert.match(T.staffStepError({ ...draft, branch_id: "b1", roles: [{ role_id: "r1", valid_until: "2000-01-01" }] }, 3), /future/);
  const body = T.staffBody({ ...draft, branch_id: "b1", roles: [{ role_id: "r1", branch_id: "", valid_until: "2999-01-31" }] }, "s1");
  assert.deepEqual(body, {
    full_name: "Kiran Rao", username: "kiran.lumen", contact_email: "kiran@gmail.com", job_title: null, branch_id: "b1",
    roles: [{ role_id: "r1", branch_id: null, valid_until: "2999-01-31T23:59:59.000Z" }], step_up_event_id: "s1",
  });
});

test("permission picker skips owner-only actions", () => {
  const modules = [{ key: "team", features: [{ key: "staff", actions: [{ key: "k1", description: "One", scopes: ["own"] }, { key: "k2", owner_only: true }] }] }];
  assert.deepEqual(T.permissionActions(modules).map((a) => a.key), ["k1"]);
});
