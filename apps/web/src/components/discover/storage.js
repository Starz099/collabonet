import { useEffect, useState } from "react";

// Saved searches, lists and history are per person and kept in this browser for the demo.
export function useLocal(key, initial) {
  const [v, setV] = useState(() => {
    try { const r = localStorage.getItem(key); return r ? JSON.parse(r) : initial; } catch { return initial; }
  });
  useEffect(() => { try { localStorage.setItem(key, JSON.stringify(v)); } catch { /* ignore */ } }, [key, v]);
  return [v, setV];
}

// Private is the owner only. Branch is the owner's branch (org roles see every branch). Organization is everyone with access.
export const canSeeShared = (item, person) =>
  item.ownerId === person.id || item.visibility === "Organization" || (item.visibility === "Branch" && (person.scope === "org" || item.branch === person.branch));

export const uid = (p) => `${p}-${Math.random().toString(36).slice(2, 8)}`;
