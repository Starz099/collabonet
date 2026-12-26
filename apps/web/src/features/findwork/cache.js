// A small in-memory cache keyed by the API query string: stale-while-revalidate with a freshness window.
// Returning to a tab or pressing Back shows the cached page at once (with its scroll position); a stale entry is shown
// and refetched in the background. Entries live for the page session only.

export function createCache({ ttl = 60000, max = 40, now = () => Date.now() } = {}) {
  const map = new Map();
  return {
    get(key) {
      const e = map.get(key);
      if (!e) return null;
      map.delete(key); // keep the most recently used last
      map.set(key, e);
      return { ...e, fresh: now() - e.at < ttl };
    },
    set(key, data, extra = {}) {
      const prev = map.get(key);
      map.delete(key);
      map.set(key, { data, at: now(), scrollY: prev?.scrollY ?? 0, ...extra });
      while (map.size > max) map.delete(map.keys().next().value);
    },
    // Keep the data, replace it with fn(data). Used by optimistic updates (save, withdraw) across every cached page.
    update(fn) {
      for (const [key, e] of map) map.set(key, { ...e, data: fn(e.data, key) });
    },
    scroll(key, y) { const e = map.get(key); if (e) e.scrollY = y; },
    invalidate(test = () => true) { for (const key of [...map.keys()]) if (test(key)) map.delete(key); },
    get size() { return map.size; },
  };
}

// Replace one item (by id) in a page result without touching the others, so memoised cards keep their props.
export function patchItems(data, id, patch) {
  if (!data?.items?.some((i) => i.id === id)) return data;
  return { ...data, items: data.items.map((i) => (i.id === id ? { ...i, ...(typeof patch === "function" ? patch(i) : patch) } : i)) };
}

export function removeItems(data, test) {
  if (!data?.items) return data;
  const items = data.items.filter((i) => !test(i));
  return items.length === data.items.length ? data : { ...data, items, total: Math.max(0, (data.total || 0) - (data.items.length - items.length)) };
}
