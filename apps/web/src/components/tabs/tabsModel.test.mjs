// node --test apps/web/src/components/tabs/tabsModel.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { saveActive, closeTab, addTab, applyReport, MAX_TABS } from "./tabsModel.js";

const HOME = { path: "/brand/dashboard", title: "Dashboard", icon: "LayoutDashboard" };
const homeTab = () => ({ id: "t1", treeKey: "k1", path: HOME.path, title: HOME.title, icon: HOME.icon, closable: false });

// The scenario from the brief: open a module, work inside it, press +.
test("+ moves the live tree to the new tab and sends the source tab home", () => {
  // One tab, navigated into a module and deep into a record.
  const working = [{ ...homeTab(), path: "/brand/briefs/123", title: "Briefs", icon: "FileText", canBack: true }];

  const r = saveActive(working, "t1", HOME, "t2", "k2");

  assert.equal(r.saved, true);
  assert.equal(r.tabs.length, 2);

  const [source, carried] = r.tabs;

  // The saved tab holds the work, and critically keeps the original treeKey so
  // React moves the mounted tree instead of rebuilding it.
  assert.equal(carried.id, "t2");
  assert.equal(carried.treeKey, "k1", "saved tab must inherit the live tree");
  assert.equal(carried.path, "/brand/briefs/123");
  assert.equal(carried.title, "Briefs");
  assert.equal(carried.closable, true);

  // The source tab is the dashboard again, on a fresh tree.
  assert.equal(source.id, "t1");
  assert.equal(source.treeKey, "k2", "source tab must remount");
  assert.equal(source.path, HOME.path);
  assert.equal(source.title, "Dashboard");
  assert.equal(source.closable, false, "first tab stays pinned");
  assert.equal(source.canBack, false, "fresh tree has no history");

  // Focus follows the work.
  assert.equal(r.activeId, "t2");

  // And the saved tab sits immediately after the dashboard, as described.
  assert.deepEqual(r.tabs.map((t) => t.id), ["t1", "t2"]);
});

test("+ does nothing when the tab is already at home", () => {
  const r = saveActive([homeTab()], "t1", HOME, "t2", "k2");
  assert.equal(r.saved, false);
  assert.equal(r.reason, "already at home");
  assert.equal(r.tabs.length, 1);
});

test("+ refuses past the tab limit", () => {
  const full = Array.from({ length: MAX_TABS }, (_, i) => ({
    id: `t${i}`, treeKey: `k${i}`, path: `/brand/briefs/${i}`, title: "Briefs", closable: i !== 0,
  }));
  const r = saveActive(full, "t3", HOME, "new", "newk");
  assert.equal(r.saved, false);
  assert.equal(r.reason, "tab limit reached");
});

test("switching away and back keeps the saved tab's tree key", () => {
  // Pressing + then returning to the dashboard must not disturb the saved tab.
  const { tabs } = saveActive(
    [{ ...homeTab(), path: "/brand/briefs/123", title: "Briefs" }], "t1", HOME, "t2", "k2",
  );
  const saved = tabs.find((t) => t.id === "t2");
  // Reporting the dashboard tab's own route must leave the other tab alone.
  const after = applyReport(tabs, "t1", "/brand/dashboard", false, () => ({ title: "Dashboard", icon: "LayoutDashboard" }));
  const stillSaved = after.find((t) => t.id === "t2");
  assert.equal(stillSaved.treeKey, saved.treeKey);
  assert.equal(stillSaved.path, "/brand/briefs/123");
  assert.equal(stillSaved.title, "Briefs");
});

test("closing focuses the tab to the left and never closes the pinned tab", () => {
  const tabs = [
    { id: "t1", treeKey: "k1", path: HOME.path, closable: false },
    { id: "t2", treeKey: "k2", path: "/brand/briefs/1", closable: true },
    { id: "t3", treeKey: "k3", path: "/brand/events/9", closable: true },
  ];
  const r = closeTab(tabs, "t3", "t3");
  assert.deepEqual(r.tabs.map((t) => t.id), ["t1", "t2"]);
  assert.equal(r.activeId, "t2");
  assert.deepEqual(r.closed, { path: "/brand/events/9", title: undefined, icon: undefined });

  const pinned = closeTab(tabs, "t1", "t1");
  assert.equal(pinned.tabs.length, 3, "pinned tab survives");
  assert.equal(pinned.closed, null);
});

test("closing a background tab leaves focus where it is", () => {
  const tabs = [
    { id: "t1", treeKey: "k1", path: HOME.path, closable: false },
    { id: "t2", treeKey: "k2", path: "/brand/briefs/1", closable: true },
  ];
  const r = closeTab(tabs, "t2", "t1");
  assert.equal(r.activeId, "t1");
});

test("a page-set title survives route reports, a derived one does not", () => {
  const resolve = () => ({ title: "Briefs", icon: "FileText" });
  const pinned = applyReport(
    [{ id: "t1", treeKey: "k1", path: "/brand/briefs/1", title: "Delhi Street Food", pinnedTitle: true }],
    "t1", "/brand/briefs/2", false, resolve,
  );
  assert.equal(pinned[0].title, "Delhi Street Food");

  const derived = applyReport(
    [{ id: "t1", treeKey: "k1", path: "/brand/briefs/1", title: "Briefs" }],
    "t1", "/brand/events/2", false, () => ({ title: "Events", icon: "Ticket" }),
  );
  assert.equal(derived[0].title, "Events");
});

test("addTab appends and focuses, and stops at the limit", () => {
  const r = addTab([homeTab()], { path: "/brand/roster", title: "Roster" }, "t2", "k2");
  assert.equal(r.added, true);
  assert.equal(r.activeId, "t2");
  assert.equal(r.tabs[1].closable, true);

  const full = Array.from({ length: MAX_TABS }, (_, i) => ({ id: `t${i}`, treeKey: `k${i}`, path: "/x" }));
  assert.equal(addTab(full, { path: "/y" }, "n", "nk").added, false);
});
