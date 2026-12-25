import test from "node:test";
import assert from "node:assert/strict";
import * as M from "../src/features/creator-team/model.js";
import * as A from "../src/features/workspace/adapters.js";

// Shaped like GET /creators/{id}/roles/catalog.
const catalog = {
  modules: [
    { key: "findwork", permissions: [
      { key: "creator.findwork.briefs.view", label: "Open briefs", risk: 0, binding: false, requires_step_up: false, requires: [] },
      { key: "creator.findwork.briefs.apply", label: "Apply with pitch and quote", risk: 2, binding: true, requires_step_up: false, requires: ["creator.findwork.briefs.view"] },
    ] },
    { key: "inbox", permissions: [
      { key: "creator.inbox.threads.view", label: "See threads", risk: 0, binding: false, requires_step_up: false, requires: [] },
      { key: "creator.inbox.messages.read", label: "Read", risk: 0, binding: false, requires_step_up: false, requires: ["creator.inbox.threads.view"] },
      { key: "creator.inbox.messages.send_text", label: "Send text, labeled Manager", risk: 2, binding: false, requires_step_up: false, requires: ["creator.inbox.messages.read"] },
    ] },
    { key: "contracts", permissions: [
      { key: "creator.contracts.signature.sign_delegated", label: "Sign within cap", risk: 3, binding: true, requires_step_up: true, requires: [] },
    ] },
  ],
  templates: [{ key: "inbox_assistant", name: "Inbox Assistant", kind: "creator", description: "Read chat, send text", permissions: [{ key: "creator.inbox.messages.send_text" }] }],
};
const index = M.catalogIndex(catalog);

test("the catalog index carries the module, label and dependencies of every key", () => {
  assert.equal(index["creator.inbox.messages.read"].module, "inbox");
  assert.equal(index["creator.findwork.briefs.apply"].label, "Apply with pitch and quote");
  assert.deepEqual(index["creator.inbox.threads.view"].requires, []);
});

test("choosing a permission adds what it needs; removing one removes what needs it", () => {
  assert.deepEqual(M.withRequires(["creator.inbox.messages.send_text"], index).sort(),
    ["creator.inbox.messages.read", "creator.inbox.messages.send_text", "creator.inbox.threads.view"]);
  assert.deepEqual(M.withRequires(["creator.unknown.key"], index), []);
  const all = M.withRequires(["creator.inbox.messages.send_text", "creator.findwork.briefs.apply"], index);
  assert.deepEqual(M.withoutDependents(all, "creator.inbox.threads.view", index).sort(), ["creator.findwork.briefs.apply", "creator.findwork.briefs.view"]);
  assert.deepEqual(M.neededBy(all, index)["creator.inbox.messages.read"], ["Send text, labeled Manager"]);
});

test("templates start from their keys plus dependencies", () => {
  assert.deepEqual(M.templateKeys(catalog.templates[0], index).sort(),
    ["creator.inbox.messages.read", "creator.inbox.messages.send_text", "creator.inbox.threads.view"]);
});

test("search matches plain words across label, key and module", () => {
  const hits = M.filterCatalog(catalog.modules, "send text");
  assert.equal(hits.length, 1);
  assert.deepEqual(hits[0].permissions.map((p) => p.key), ["creator.inbox.messages.send_text"]);
  assert.equal(M.filterCatalog(catalog.modules, "").length, 3);
  assert.equal(M.filterCatalog(catalog.modules, "nothing like this").length, 0);
});

test("a role reads as sentences with binding and step-up items called out", () => {
  const s = M.roleSummary(["creator.findwork.briefs.view", "creator.findwork.briefs.apply", "creator.contracts.signature.sign_delegated"], index);
  assert.deepEqual(s.lines, ["Findwork: Open briefs, Apply with pitch and quote.", "Contracts: Sign within cap."]);
  assert.deepEqual(s.binding, ["Apply with pitch and quote", "Sign within cap"]);
  assert.deepEqual(s.stepUp, ["Sign within cap"]);
  assert.equal(M.moduleLabel("side_channel"), "Side channel");
});

test("dates: an end date is the end of that local day; empty stays empty", () => {
  const iso = M.endOfDayIso("2027-01-15");
  const d = new Date(iso);
  assert.equal(d.getFullYear(), 2027); assert.equal(d.getMonth(), 0); assert.equal(d.getDate(), 15); assert.equal(d.getHours(), 23);
  assert.equal(M.dateInput(iso), "2027-01-15");
  assert.equal(M.endOfDayIso(""), null);
  assert.equal(M.endOfDayIso("15/01/2027"), null);
  assert.equal(M.dateInput(null), "");
  assert.equal(M.daysFromNow(2, new Date("2027-01-01T12:00:00")), "2027-01-03");
});

test("a 202 Ask me first answer is recognised; a normal result is not", () => {
  assert.equal(M.queuedMessage({ queued: true, action_id: "a1", message: "Sent to Farhan Ali for approval. It happens once they approve it." }), "Sent to Farhan Ali for approval. It happens once they approve it.");
  assert.equal(M.queuedMessage({ queued: true }, "Farhan"), "Sent to Farhan for approval.");
  assert.equal(M.queuedMessage({ id: "app1", status: "applied" }), null);
  assert.equal(M.queuedMessage(undefined), null);
});

test("locked items group by module and a page guard finds its locked key", () => {
  const locked = [{ key: "creator.profile.mediakit.view", label: "Editor", module: "profile", requested: false }, { key: "creator.calendar.entries.view", label: "Calendar", module: "calendar", requested: true }];
  assert.deepEqual(M.groupLocked(locked).map((g) => [g.label, g.items.length]), [["Profile", 1], ["Calendar", 1]]);
  assert.equal(M.lockedFor(locked, ["creator.network.directory.view", "creator.calendar.entries.view"]).label, "Calendar");
  assert.equal(M.lockedFor(locked, ["creator.network.directory.view"]), null);
});

test("an answered Ask me first action explains its outcome", () => {
  assert.equal(M.actionOutcome({ status: "failed", result: { detail: "This brief is closed" } }), "Could not be done: This brief is closed");
  assert.equal(M.actionOutcome({ status: "approved" }), "Approved and done.");
  assert.equal(M.actionOutcome({ status: "rejected", decision_note: "Not this one" }), "Rejected: Not this one");
});

test("adapters: manager rows carry the role and access dates, never a preset", () => {
  const m = A.manager({ id: "m1", name: "Esha", invited_email: "esha@creators.example", status: "active", role_id: "r1", role: "Deal Desk", ask_me_first: true, access_ends_at: "2027-02-01T18:29:59Z", invite_expires_at: null, sees_amounts: true });
  assert.equal(m.role, "Deal Desk"); assert.equal(m.roleId, "r1"); assert.equal(m.accessEndsAt, "2027-02-01T18:29:59Z");
  assert.equal(m.toggles.askFirst, true); assert.equal(m.toggles.amounts, true);
  assert.equal("preset" in m, false);
});

test("adapters: queued actions and the manager context", () => {
  const a = A.managerAction({ id: "q1", manager_id: "m1", manager_name: "Nisha Kapoor", permission_key: "creator.findwork.briefs.apply", label: "Apply with pitch and quote", summary: "Nisha Kapoor wants to: Apply with pitch and quote", status: "pending", created_at: "2027-01-01T10:00:00Z", expires_at: "2027-01-08T10:00:00Z" });
  assert.equal(a.by, "Nisha Kapoor"); assert.equal(a.label, "Nisha Kapoor wants to: Apply with pitch and quote"); assert.equal(a.permissionLabel, "Apply with pitch and quote");
  const c = A.managerContext({ creator_id: "c1", acting_as: "Farhan Ali", owner: false, pending_actions: 2, manager_id: "m1", role: { id: "r1", name: "Deal Desk" }, ask_me_first: true, access_ends_at: null, allowed: ["creator.findwork.briefs.view"], deal_allowed: [{ key: "creator.deliverables.list.view", deal_id: "d1" }], locked: [] });
  assert.equal(c.actingAs, "Farhan Ali"); assert.equal(c.pending, 2); assert.equal(c.role.name, "Deal Desk"); assert.equal(c.askMeFirst, true);
  assert.equal(A.managerContext(null), null);
  const e = A.auditEntry({ id: 9, occurred_at: "2027-01-01T10:00:00Z", action: "manager_action.queued", actor_capacity: "manager_on_behalf", by_manager: true, manager_id: "m1", label: "Nisha Kapoor, on behalf of Farhan Ali", metadata: {} });
  assert.equal(e.label, "Nisha Kapoor, on behalf of Farhan Ali"); assert.equal(e.managerId, "m1"); assert.equal(e.text, "Sent an action for the creator's approval");
});
