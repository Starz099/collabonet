// Tab engine state.
//
// The important idea is `treeKey`. Each tab's page tree is rendered in a list
// keyed by its treeKey, so React reconciles by that key rather than by array
// position. "Save this view" therefore does not rebuild anything: it hands the
// *existing* treeKey to a brand-new tab (the live tree, its router history and
// all its component state move across intact) and gives the source tab a fresh
// treeKey, which remounts it at its home route.
//
// A tab's `path` is tracked for persistence and for the address bar only.
// MemoryRouter reads initialEntries once at mount, so updating `path` never
// disturbs a mounted tab.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { MAX_TABS, saveActive, closeTab, addTab, applyReport } from "./tabsModel.js";

const Ctx = createContext(null);
export const useTabs = () => useContext(Ctx);

export { MAX_TABS };
const STORE_KEY = "collabonet-tabs";

let seq = 0;
const uid = (p) => `${p}${++seq}-${Math.random().toString(36).slice(2, 7)}`;

const readStore = () => {
  try { return JSON.parse(localStorage.getItem(STORE_KEY) || "{}"); } catch { return {}; }
};

export function TabsProvider({ scope, home, resolve, initialPath, children }) {
  // `home` is { path, title, icon } for this persona. `resolve` turns a path
  // into { title, icon } using the nav table.
  const [tabs, setTabs] = useState(() => {
    const saved = readStore()[scope];
    if (saved?.tabs?.length) {
      // Routes are restored; live component state is not - it cannot survive a reload.
      return saved.tabs.map((t, i) => ({ ...t, treeKey: uid("k"), closable: i !== 0 }));
    }
    // A deep link opens in the first tab rather than being dropped for home.
    const entry = initialPath && initialPath.startsWith(`/${home.path.split("/")[1]}/`) ? initialPath : home.path;
    const named = entry === home.path ? { title: home.title, icon: home.icon } : resolve(entry);
    return [{ id: uid("t"), treeKey: uid("k"), path: entry, ...named, closable: false }];
  });
  const [activeId, setActiveId] = useState(() => {
    const saved = readStore()[scope];
    return saved?.activeId && saved.tabs?.some((t) => t.id === saved.activeId) ? saved.activeId : null;
  });
  const closed = useRef([]);
  const controls = useRef(new Map()); // tab id -> { navigate, canBack, back }

  const active = useMemo(() => tabs.find((t) => t.id === activeId) || tabs[0], [tabs, activeId]);
  const activeKey = active?.id;

  useEffect(() => { if (!tabs.some((t) => t.id === activeId)) setActiveId(tabs[0]?.id ?? null); }, [tabs, activeId]);

  // Persist routes per workspace so a reload reopens the same set of tabs.
  useEffect(() => {
    if (!scope) return;
    const all = readStore();
    all[scope] = { tabs: tabs.map(({ id, path, title, icon }) => ({ id, path, title, icon })), activeId: activeKey };
    try { localStorage.setItem(STORE_KEY, JSON.stringify(all)); } catch { /* ignore */ }
  }, [scope, tabs, activeKey]);

  const registerControls = useCallback((id, api) => {
    if (api) controls.current.set(id, api);
    else controls.current.delete(id);
  }, []);

  const reportPath = useCallback((id, path, canBack) => {
    setTabs((prev) => applyReport(prev, id, path, canBack, resolve));
  }, [resolve]);

  const setTitle = useCallback((id, title, icon) => {
    setTabs((prev) => prev.map((t) => (t.id === id ? { ...t, title: title || t.title, icon: icon || t.icon, pinnedTitle: !!title } : t)));
  }, []);

  const select = useCallback((id) => setActiveId(id), []);

  const close = useCallback((id) => {
    setTabs((prev) => {
      const r = closeTab(prev, id, activeKey);
      if (r.closed) closed.current.push(r.closed);
      if (r.activeId !== activeKey) setActiveId(r.activeId);
      return r.tabs;
    });
  }, [activeKey]);

  // The + control: lift the active tab's current view into its own tab and
  // leave the source tab back at home.
  const saveActiveAsTab = useCallback(() => {
    const newId = uid("t");
    setTabs((prev) => {
      const r = saveActive(prev, activeKey, home, newId, uid("k"));
      if (r.saved) setActiveId(r.activeId);
      return r.tabs;
    });
  }, [activeKey, home]);

  const reopen = useCallback(() => {
    const last = closed.current.pop();
    if (!last) return;
    const id = uid("t");
    setTabs((prev) => {
      const r = addTab(prev, last, id, uid("k"));
      if (r.added) setActiveId(id);
      return r.tabs;
    });
  }, []);

  // Open a path in a new tab without disturbing the current one.
  const openInNewTab = useCallback((path) => {
    const id = uid("t");
    setTabs((prev) => {
      const r = addTab(prev, { path, ...resolve(path) }, id, uid("k"));
      if (r.added) setActiveId(id);
      return r.tabs;
    });
  }, [resolve]);

  const navigateActive = useCallback((path) => controls.current.get(activeKey)?.navigate?.(path), [activeKey]);
  const backActive = useCallback(() => controls.current.get(activeKey)?.back?.(), [activeKey]);

  const value = useMemo(() => ({
    tabs, active, activeId: activeKey, select, close, reopen, saveActiveAsTab, openInNewTab,
    setTitle, reportPath, registerControls, navigateActive, backActive,
    canAdd: !!active && active.path !== home.path && tabs.length < MAX_TABS,
    canBack: !!active?.canBack,
    home,
  }), [tabs, active, activeKey, select, close, reopen, saveActiveAsTab, openInNewTab, setTitle, reportPath, registerControls, navigateActive, backActive, home]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

// Per-tab identity for pages that want to name their own tab.
export const TabIdCtx = createContext(null);
export function useTabTitle(title, icon) {
  const id = useContext(TabIdCtx);
  const tabs = useTabs();
  const set = tabs?.setTitle;
  useEffect(() => {
    if (!id || !set || !title) return;
    set(id, title, icon);
  }, [id, set, title, icon]);
}
