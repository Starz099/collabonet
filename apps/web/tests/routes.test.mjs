import test from "node:test";
import assert from "node:assert/strict";
import { routeDecision } from "../src/features/account/access.js";

const account = (side, ...keys) => ({ sides: [side], workspaces: [{ side, effective: keys.map((key) => ({ key })) }] });

test("every creator page in the navigation has an access rule", () => {
  const creator = account("creator", "creator.money.earnings.view");
  assert.equal(routeDecision(creator, "creator", "earnings"), "allowed");
  assert.equal(routeDecision(account("creator", "creator.invites.list.view"), "creator", "earnings"), "denied");
});

test("the roster needs the roster permission, not only the outreach status", () => {
  assert.equal(routeDecision(account("brand", "org.outreach.status.view"), "brand", "roster"), "denied");
  assert.equal(routeDecision(account("brand", "org.roster.list.view"), "brand", "roster"), "allowed");
});
