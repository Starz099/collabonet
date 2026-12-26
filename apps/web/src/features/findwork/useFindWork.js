// The Find Work data hook. Reads the API shape directly (GET /creators/{id}/opportunities with parameters), not the
// workspace store. One in-memory cache keyed by the query string (60 s fresh, stale-while-revalidate), AbortController
// for the request a newer query replaces, pages appended by offset, and optimistic patches shared by every cached page.
import { startTransition, useCallback, useEffect, useRef, useState } from "react";
import { findWorkApi } from "./api.js";
import { createCache, patchItems, removeItems } from "./cache.js";

export const feedCache = createCache({ ttl: 60000, max: 40 });
export const detailCache = createCache({ ttl: 60000, max: 60 });
const listCache = createCache({ ttl: 60000, max: 10 });

const isAbort = (e) => e?.name === "AbortError";

// One feed page: `query` is the API query string without the offset (it is also the cache key).
export function useFeed(creatorId, query, { enabled = true, scroller } = {}) {
  const [state, setState] = useState(() => {
    const hit = enabled ? feedCache.get(query) : null;
    return { data: hit?.data || null, status: hit ? "ready" : "loading", pending: false, more: false, error: "" };
  });
  const key = useRef(query);
  const more = useRef(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    if (!enabled || !creatorId) return undefined;
    const el = scroller?.current;
    const prev = key.current;
    key.current = query;
    if (prev !== query && el) feedCache.scroll(prev, el.scrollTop);
    const hit = feedCache.get(query);
    if (hit) {
      setState((s) => ({ ...s, data: hit.data, status: "ready", pending: false, error: "" }));
      if (el && prev !== query) requestAnimationFrame(() => { el.scrollTop = hit.scrollY || 0; });
      if (hit.fresh) return undefined;
    } else {
      // Keep the current cards on screen, dimmed, while the new query loads. Never a blank page.
      setState((s) => ({ ...s, pending: !!s.data, status: s.data ? "ready" : "loading", error: "" }));
    }
    more.current?.abort();
    const ctrl = new AbortController();
    const loaded = hit?.data?.items?.length || 0;
    const q = loaded > 12 ? query.replace(/(^|&)limit=\d+/, `$1limit=${Math.min(50, loaded)}`) : query;
    findWorkApi.page(creatorId, q, ctrl.signal).then((data) => {
      feedCache.set(query, data);
      startTransition(() => setState({ data, status: "ready", pending: false, more: false, error: "" }));
    }).catch((e) => {
      if (isAbort(e)) return;
      setState((s) => ({ ...s, pending: false, status: s.data ? "ready" : "error", error: e.message || "The feed could not load" }));
    });
    return () => ctrl.abort();
  }, [creatorId, query, enabled, scroller, nonce]);

  useEffect(() => () => { if (scroller?.current) feedCache.scroll(key.current, scroller.current.scrollTop); }, [scroller]);

  const loadMore = useCallback(() => {
    setState((s) => {
      if (!s.data || s.data.next_offset == null || s.more || s.pending) return s;
      const ctrl = new AbortController();
      more.current = ctrl;
      const at = s.data.next_offset;
      findWorkApi.page(creatorId, `${query}&offset=${at}`, ctrl.signal).then((page) => {
        setState((cur) => {
          if (key.current !== query || !cur.data) return cur;
          const seen = new Set(cur.data.items.map((i) => i.id));
          const data = { ...cur.data, items: [...cur.data.items, ...page.items.filter((i) => !seen.has(i.id))], next_offset: page.next_offset, total: page.total };
          feedCache.set(query, data);
          return { ...cur, data, more: false };
        });
      }).catch((e) => { if (!isAbort(e)) setState((cur) => ({ ...cur, more: false, error: e.message })); });
      return { ...s, more: true };
    });
  }, [creatorId, query]);

  const retry = useCallback(() => { feedCache.invalidate((k) => k === query); setNonce((n) => n + 1); }, [query]);

  // Optimistic: change one card now, here and in every cached page. Roll back by patching the old values.
  const patch = useCallback((id, p) => { patchEverywhere(id, p); setState((s) => ({ ...s, data: patchItems(s.data, id, p) })); }, []);
  const remove = useCallback((test) => { removeEverywhere(test); setState((s) => ({ ...s, data: removeItems(s.data, test) })); }, []);
  const restore = useCallback((data) => { feedCache.set(query, data); setState((s) => ({ ...s, data })); }, [query]);

  return { ...state, loadMore, retry, patch, remove, restore };
}

// Saved and My applications tabs: their own endpoints, same cache rules.
export function useList(creatorId, kind, enabled) {
  const cacheKey = `${creatorId}:${kind}`;
  const [state, setState] = useState(() => ({ data: listCache.get(cacheKey)?.data || null, error: "" }));
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    if (!enabled || !creatorId) return undefined;
    const hit = listCache.get(cacheKey);
    if (hit) setState({ data: hit.data, error: "" });
    if (hit?.fresh) return undefined;
    const ctrl = new AbortController();
    (kind === "saved" ? findWorkApi.saved(creatorId, ctrl.signal) : findWorkApi.applications(creatorId, ctrl.signal))
      .then((data) => { listCache.set(cacheKey, data); setState({ data, error: "" }); })
      .catch((e) => { if (!isAbort(e)) setState((s) => ({ ...s, error: e.message })); });
    return () => ctrl.abort();
  }, [creatorId, kind, enabled, cacheKey, nonce]);
  const reload = useCallback(() => { listCache.invalidate((k) => k === cacheKey); setNonce((n) => n + 1); }, [cacheKey]);
  const patch = useCallback((fn) => setState((s) => { const data = fn(s.data); listCache.set(cacheKey, data); return { ...s, data }; }), [cacheKey]);
  return { ...state, reload, patch };
}

// Optimistic updates: patch the item everywhere it is cached (every feed page and the open detail) at once.
export function patchEverywhere(id, patch) {
  feedCache.update((data) => patchItems(data, id, patch));
  detailCache.update((data) => (data?.id === id ? { ...data, ...(typeof patch === "function" ? patch(data) : patch) } : data));
}
export function removeEverywhere(test) { feedCache.update((data) => removeItems(data, test)); }
export function invalidateAll() { feedCache.invalidate(); detailCache.invalidate(); listCache.invalidate(); }

// Detail data, prefetched on hover or when a card scrolls into view (the first 3 only).
let viewPrefetches = 0;
export function prefetchDetail(creatorId, item, { fromView = false } = {}) {
  const key = `${item.type}:${item.id}`;
  if (detailCache.get(key)?.fresh) return;
  if (fromView) { if (viewPrefetches >= 3) return; viewPrefetches += 1; }
  detailCache.set(key, null, { loading: true });
  (item.type === "event" ? findWorkApi.event(creatorId, item.id) : findWorkApi.brief(creatorId, item.id))
    .then((d) => detailCache.set(key, d)).catch(() => detailCache.invalidate((k) => k === key));
}

export function useDetail(creatorId, type, id) {
  const key = `${type}:${id}`;
  const [state, setState] = useState(() => ({ data: detailCache.get(key)?.data || null, error: "" }));
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    if (!id) return undefined;
    const hit = detailCache.get(key);
    if (hit?.data) setState({ data: hit.data, error: "" });
    else setState({ data: null, error: "" });
    if (hit?.data && hit.fresh) return undefined;
    const ctrl = new AbortController();
    (type === "event" ? findWorkApi.event(creatorId, id, ctrl.signal) : findWorkApi.brief(creatorId, id, ctrl.signal))
      .then((d) => { detailCache.set(key, d); setState({ data: d, error: "" }); })
      .catch((e) => { if (!isAbort(e)) setState((s) => ({ ...s, error: e.message || "This could not load" })); });
    return () => ctrl.abort();
  }, [creatorId, type, id, key, nonce]);
  const reload = useCallback(() => { detailCache.invalidate((k) => k === key); setNonce((n) => n + 1); }, [key]);
  const patch = useCallback((p) => setState((s) => ({ ...s, data: s.data && { ...s.data, ...p } })), []);
  return { ...state, reload, patch };
}

// Signed file links (brand logos, brief covers) are short-lived, so they are fetched when the image is near the
// viewport and kept for 45 s.
const fileCache = createCache({ ttl: 45000, max: 200 });
const inflight = new Map();
export function fileUrl(creatorId, fileId) {
  const hit = fileCache.get(fileId);
  if (hit?.fresh) return Promise.resolve(hit.data);
  if (!inflight.has(fileId)) {
    inflight.set(fileId, findWorkApi.file(creatorId, fileId).then((r) => { fileCache.set(fileId, r.url); return r.url; })
      .finally(() => inflight.delete(fileId)));
  }
  return inflight.get(fileId);
}
