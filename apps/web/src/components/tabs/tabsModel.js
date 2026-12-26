// Pure tab-list transformations, kept out of the provider so they can be tested
// directly. Ids and tree keys are passed in rather than generated here.
//
// `treeKey` decides which React subtree a tab renders. Preserving a tab's work
// is therefore a matter of which tab holds which key, and nothing else.

export const MAX_TABS = 8;

/**
 * The + control. Lifts the active tab's current view into a new tab beside it
 * and returns the source tab to `home`.
 *
 * The new tab inherits the source tab's treeKey, so the mounted tree - router
 * history, scroll, form state and all - moves across untouched. The source tab
 * takes a fresh treeKey, which remounts it at home.
 */
export function saveActive(tabs, activeId, home, newId, freshKey) {
  const i = tabs.findIndex((t) => t.id === activeId);
  if (i < 0) return { tabs, activeId, saved: false, reason: "no active tab" };
  if (tabs.length >= MAX_TABS) return { tabs, activeId, saved: false, reason: "tab limit reached" };
  const src = tabs[i];
  if (src.path === home.path) return { tabs, activeId, saved: false, reason: "already at home" };

  const carried = { ...src, id: newId, closable: true };
  const reset = {
    ...src, treeKey: freshKey, path: home.path, title: home.title, icon: home.icon,
    pinnedTitle: false, canBack: false,
  };
  const next = [...tabs];
  next[i] = reset;
  next.splice(i + 1, 0, carried);
  return { tabs: next, activeId: newId, saved: true };
}

/** Removes a tab. The first tab is pinned and never closes. */
export function closeTab(tabs, id, activeId) {
  const i = tabs.findIndex((t) => t.id === id);
  if (i < 0 || tabs[i].closable === false) return { tabs, activeId, closed: null };
  const next = tabs.filter((t) => t.id !== id);
  const nextActive = id === activeId ? next[Math.max(0, i - 1)]?.id ?? null : activeId;
  return { tabs: next, activeId: nextActive, closed: { path: tabs[i].path, title: tabs[i].title, icon: tabs[i].icon } };
}

/** Appends a tab for `path` and focuses it. */
export function addTab(tabs, entry, newId, freshKey) {
  if (tabs.length >= MAX_TABS) return { tabs, activeId: null, added: false };
  const next = [...tabs, { ...entry, id: newId, treeKey: freshKey, closable: true }];
  return { tabs: next, activeId: newId, added: true };
}

/** Records a tab's current route and back-availability. */
export function applyReport(tabs, id, path, canBack, resolve) {
  return tabs.map((t) => {
    if (t.id !== id) return t;
    if (t.path === path && t.canBack === canBack) return t;
    const named = t.pinnedTitle ? {} : resolve(path);
    return { ...t, path, canBack, ...named };
  });
}
