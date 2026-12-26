import test from "node:test";
import assert from "node:assert/strict";
import { routeDecision } from "../src/features/account/access.js";
import { navFor } from "../src/lib/perms.js";
import {
  AGENCY_TABS, AUDIENCES, allowedTabs, audienceBody, audienceHelp, audienceLabel, conflictInfo, feeLines, feeOf, isAudience, parseTab,
} from "../src/features/brand-agencies/model.js";

const account = (...keys) => ({ sides: ["brand"], workspaces: [{ side: "brand", kind: "brand", effective: keys.map((key) => ({ key })) }] });

test("fee lines cover every payer, for the brand and the creator the same way", () => {
  assert.deepEqual(feeLines({ payer: "none" }), ["No agency fee."]);
  assert.deepEqual(feeLines({ payer: "brand", brand_terms: "10% of the contract" }), ["The brand pays the agency: 10% of the contract", "The creator pays the agency nothing."]);
  assert.deepEqual(feeLines({ payer: "creator", creator_percent: "12.00", creator_amount: "1200.00" }, "INR"), ["The brand pays the agency nothing.", "The creator pays the agency 12% (INR 1,200)"]);
  assert.equal(feeLines({ payer: "both", brand_terms: "flat fee", creator_percent: 5 }).length, 2);
  assert.deepEqual(feeLines(null), []);
  assert.deepEqual(feeLines({}), []);
});

test("feeOf reads a fee object or the flat pitch fields", () => {
  assert.equal(feeOf({ fee: { payer: "none" } }).payer, "none");
  assert.deepEqual(feeOf({ fee_payer: "brand", brand_fee_terms: "x", creator_fee_percent: null }), { payer: "brand", creator_percent: null, brand_terms: "x", creator_amount: null });
});

test("audience options are the three API values with one-line help", () => {
  assert.deepEqual(AUDIENCES.map((a) => a.value), ["open", "invited_only", "creators_only"]);
  assert.equal(audienceLabel("open"), "Everyone");
  assert.equal(audienceLabel("invited_only"), "Invited only");
  assert.equal(audienceLabel("creators_only"), "Creators only");
  assert.match(audienceHelp("creators_only"), /Agencies never see it/);
  assert.equal(audienceLabel(undefined), "Everyone");
  assert.ok(AUDIENCES.every((a) => a.help.split("\n").length === 1));
});

test("audience validation accepts only the three values", () => {
  assert.equal(isAudience("open"), true);
  assert.equal(isAudience("public"), false);
  assert.deepEqual(audienceBody("invited_only"), { audience: "invited_only" });
  assert.throws(() => audienceBody("everyone"), /Choose who can see/);
});

test("a held approval names the colleague and branch from the API sentence", () => {
  const sentence = "Riya in Mumbai is already talking to this creator. Ask for a handoff or a delegation before approving.";
  assert.deepEqual(conflictInfo(sentence), { person: "Riya", branch: "Mumbai", message: sentence });
  assert.equal(conflictInfo("Riya is already talking to this creator. Ask.").branch, null);
  const other = "Brief filled";
  assert.deepEqual(conflictInfo(other), { person: null, branch: null, message: "Brief filled" });
  assert.equal(conflictInfo(undefined).message, "");
});

test("tab parsing falls back to the first allowed tab", () => {
  assert.equal(parseTab("?tab=pitches"), "pitches");
  assert.equal(parseTab("tab=campaigns"), "campaigns");
  assert.equal(parseTab("?tab=nope"), "directory");
  assert.equal(parseTab(""), "directory");
  assert.equal(parseTab("?tab=pitches", ["requests", "campaigns"]), "requests");
  assert.equal(parseTab("?tab=pitches", []), null);
  assert.deepEqual(AGENCY_TABS.map((t) => t.key), ["directory", "requests", "pitches", "proposals", "campaigns"]);
});

test("tabs follow the held permissions", () => {
  const can = (held) => (key) => held.includes(key);
  assert.deepEqual(allowedTabs(can(["org.agencies.pitches.view"])).map((t) => t.key), ["pitches", "campaigns"]);
  assert.deepEqual(allowedTabs(can([])), []);
});

test("/brand/agencies is denied by default and allowed with any agencies key", () => {
  assert.equal(routeDecision(account(), "brand", "agencies"), "denied");
  assert.equal(routeDecision(account("org.briefs.list.view"), "brand", "agencies"), "denied");
  for (const key of ["org.agencies.directory.view", "org.agencies.requests.decide", "org.agencies.pitches.view", "org.agencies.creators.view"]) {
    assert.equal(routeDecision(account(key), "brand", "agencies"), "allowed", key);
  }
  assert.equal(routeDecision({ sides: ["creator"], workspaces: [{ side: "creator", effective: [{ key: "org.agencies.directory.view" }] }] }, "creator", "agencies"), "denied");
});

test("the Agencies nav entry needs an agencies permission", () => {
  const session = (...keys) => ({ persona: "brand", effective: keys.map((key) => ({ key })) });
  assert.ok(navFor({}, session("org.agencies.directory.view")).some((n) => n.to === "/brand/agencies"));
  assert.ok(!navFor({}, session("org.briefs.list.view")).some((n) => n.to === "/brand/agencies"));
});
