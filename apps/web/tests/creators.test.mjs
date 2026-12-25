import test from "node:test";
import assert from "node:assert/strict";
import { routeDecision } from "../src/features/account/access.js";
import { discoveryPath, eligibleWorkspaces, httpLink } from "../src/features/creators/workspaces.js";

const workspace = (id, side, role_key, ...permissions) => ({
  id, side, role_key, permissions: permissions.map(permission_key => ({ permission_key })),
  effective: permissions.map(key => ({ key })),
});

test("signed-in discovery and profiles require their assigned live permission", () => {
  const account = {
    sides: ["brand", "creator"],
    workspaces: [
      workspace("brand", "brand", "viewer", "org.discover.search.run"),
      workspace("profile", "creator", "operator", "creator.profile.mediakit.view"),
    ],
  };
  assert.equal(routeDecision(account, "brand", "discover"), "allowed");
  assert.equal(routeDecision(account, "creator", "profile"), "allowed");
  assert.equal(routeDecision(account, "brand", "team"), "denied");
  assert.equal(routeDecision({ sides: ["brand"], workspaces: [] }, "brand", "discover"), "denied");
  assert.equal(routeDecision({ sides: ["creator"], workspaces: [] }, "creator", "profile"), "denied");
});

test("workspace choices require a matching grant and prefer the profile owner for duplicate IDs", () => {
  const manager = workspace("same", "creator", "operator", "creator.profile.mediakit.edit_bio");
  const owner = workspace("same", "creator", "creator", "creator.profile.mediakit.edit_bio");
  const scheduler = workspace("another", "creator", "scheduler", "creator.calendar.entries.view");
  const brand = workspace("brand", "brand", "marketing", "org.discover.search.run");
  const account = { workspaces: [manager, scheduler, brand, owner] };
  assert.deepEqual(eligibleWorkspaces(account, "creator", "creator.profile.mediakit.edit_bio"), [owner]);
  assert.deepEqual(eligibleWorkspaces(account, "brand", "org.discover.search.run"), [brand]);
  assert.deepEqual(eligibleWorkspaces(null, "creator", "creator.mediakit.edit"), []);
});

test("discovery sends only recognized nonempty filters and encodes user input", () => {
  assert.equal(discoveryPath("brand", { q: "  Food & lifestyle ", genre: "", city: "New Delhi",
    platform: "instagram", min_followers: "100", bypass: "true" }, 30),
  "/organizations/brand/creators?offset=30&q=Food+%26+lifestyle&city=New+Delhi&platform=instagram&min_followers=100");
  assert.equal(discoveryPath("a/b", {}, 0), "/organizations/a%2Fb/creators?offset=0");
});

test("portfolio links require an absolute HTTP or HTTPS URL", () => {
  assert.equal(httpLink("https://example.test/project"), "https://example.test/project");
  for (const link of [null, "/project", "javascript:alert(1)", "data:text/html,hello", "file:///private.txt"]) {
    assert.equal(httpLink(link), null);
  }
});
