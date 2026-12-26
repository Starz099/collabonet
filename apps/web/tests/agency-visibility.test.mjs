import test from "node:test";
import assert from "node:assert/strict";
import { routeDecision } from "../src/features/account/access.js";
import { hiddenReason, isSwitchDisabled, disabledHint, applyToggle, fmtDay, fmtAmount, humanize, errorKind } from "../src/features/agency/model.js";

const sw = () => [
  { key: "opp", label: "Invites", requires_key: null, enabled: true },
  { key: "status", label: "Deal status", requires_key: null, enabled: true },
  { key: "terms", label: "Terms", requires_key: "status", enabled: true },
  { key: "amounts", label: "Amounts", requires_key: "terms", enabled: true },
];
const on = (list) => Object.fromEntries(list.map((s) => [s.key, s.enabled]));

test("hidden reasons map to plain sentences", () => {
  assert.equal(hiddenReason("not_shared"), "The creator has not shared this.");
  assert.equal(hiddenReason("no_access"), "Your role cannot see this.");
  assert.equal(hiddenReason("confidential"), "The brand marked this contract confidential.");
  assert.equal(hiddenReason("other"), "This is not available to you.");
});

test("a switch is disabled while its parent is off, with a hint from the API label", () => {
  const list = applyToggle(sw(), "status", false);
  assert.equal(isSwitchDisabled(list, list[2]), true);
  assert.equal(disabledHint(list, list[2]), 'Turn on "Deal status" first.');
  assert.equal(isSwitchDisabled(list, list[0]), false);
  assert.equal(disabledHint(list, list[0]), "");
  assert.equal(isSwitchDisabled(sw(), sw()[2]), false);
});

test("turning a parent off cascades to all descendants, without mutating", () => {
  const input = sw();
  const out = applyToggle(input, "status", false);
  assert.deepEqual(on(out), { opp: true, status: false, terms: false, amounts: false });
  assert.deepEqual(on(input), { opp: true, status: true, terms: true, amounts: true });
  assert.deepEqual(on(applyToggle(input, "terms", false)), { opp: true, status: true, terms: false, amounts: false });
});

test("turning a switch on leaves children as they were", () => {
  const off = applyToggle(sw(), "status", false);
  assert.deepEqual(on(applyToggle(off, "status", true)), { opp: true, status: true, terms: false, amounts: false });
});

test("date and amount formatting", () => {
  assert.equal(fmtDay("2026-03-03T10:00:00Z"), "3 Mar 2026");
  assert.equal(fmtDay("2026-03-03"), "3 Mar 2026");
  assert.equal(fmtDay(null), "-");
  assert.equal(fmtDay("nope"), "-");
  assert.equal(fmtAmount("1500.50", "INR"), "INR 1,500.5");
  assert.equal(fmtAmount(null, "INR"), "-");
  assert.equal(humanize("partially_funded"), "Partially funded");
  assert.equal(errorKind({ status: 404 }), "locked");
});

test("talent deal pages use the talent route key, deny by default", () => {
  const account = (...keys) => ({ sides: ["brand"], workspaces: [{ side: "brand", kind: "agency", effective: keys.map((key) => ({ key })) }] });
  assert.equal(routeDecision(account("org.talent.roster.view"), "agency", "talent"), "allowed");
  assert.equal(routeDecision(account("org.dashboard.home.view"), "agency", "talent"), "denied");
  assert.equal(routeDecision(account("org.talent.roster.view"), "agency", "talent/abc"), "denied");
});
