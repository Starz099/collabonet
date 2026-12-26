// Recently opened pages, per workspace, for the sidebar's RECENT section.
//
// Entries are written by whoever knows the human title of a view: module pages
// push themselves on navigation, and the tab engine re-pushes with a resolved
// entity title once it has one. Storage is localStorage so the list survives a
// reload; it holds routes only, never record data.
import { useCallback, useEffect, useState } from "react";

const KEY = "collabonet-recents";
const LIMIT = 6;
const EVENT = "collabonet-recents-change";

const read = () => {
  try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { return {}; }
};
const write = (all) => {
  try { localStorage.setItem(KEY, JSON.stringify(all)); } catch { /* quota or private mode */ }
  window.dispatchEvent(new Event(EVENT));
};

export function recentsFor(scope) {
  if (!scope) return [];
  return read()[scope] || [];
}

// `scope` keys the list to one workspace so personas never see each other's trail.
export function pushRecent(scope, entry) {
  if (!scope || !entry?.path || !entry?.title) return;
  const all = read();
  const list = (all[scope] || []).filter((x) => x.path !== entry.path);
  list.unshift({ path: entry.path, title: entry.title, icon: entry.icon || "File", at: Date.now() });
  all[scope] = list.slice(0, LIMIT);
  write(all);
}

export function clearRecents(scope) {
  const all = read();
  delete all[scope];
  write(all);
}

export function useRecents(scope) {
  const [items, setItems] = useState(() => recentsFor(scope));
  const sync = useCallback(() => setItems(recentsFor(scope)), [scope]);
  useEffect(() => {
    sync();
    window.addEventListener(EVENT, sync);
    window.addEventListener("storage", sync);
    return () => { window.removeEventListener(EVENT, sync); window.removeEventListener("storage", sync); };
  }, [sync]);
  return items;
}

// "2m", "12h", "2d" - the compact form the sidebar reference uses.
export function shortAgo(ts) {
  const s = Math.max(0, (Date.now() - ts) / 1000);
  if (s < 60) return "now";
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  if (s < 86400) return `${Math.floor(s / 3600)}h`;
  return `${Math.floor(s / 86400)}d`;
}
