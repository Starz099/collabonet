// Discover-style creator directory search used by creator Network and agency Find Creators.
// Option lists, filters, sort and match details come from the API; the page only keeps what it shows.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../messaging/api.js";
import { toQuery } from "../../lib/discover.js";

const EMPTY = { options: {}, sorts: [], limits: {}, currency: "INR", presets: [], filters: [], can: { advanced: false, rates: false } };

export function useCreatorOptions(url, enabled = true) {
  const [catalog, setCatalog] = useState({ ...EMPTY, ready: false });
  useEffect(() => {
    if (!enabled || !url) return undefined;
    let live = true;
    api(url).then((body) => live && setCatalog({ ...EMPTY, ...body, ready: true }))
      .catch((error) => live && setCatalog({ ...EMPTY, ready: true, error }));
    return () => { live = false; };
  }, [url, enabled]);
  return catalog;
}

// One page of the same result shape as Discover (creators, total, next_offset, options, blocker, no_data, match).
export function useCreatorResults(url, { object, sort, enabled = true, limit = 24 }) {
  const query = toQuery(object, { sort, limit }).toString();
  const [state, setState] = useState({ items: [], total: 0, next: null, options: {}, noData: { count: 0, filters: [] }, blocker: null, loading: true, error: null });
  const [again, setAgain] = useState(0);
  const seq = useRef(0);

  useEffect(() => {
    if (!enabled || !url) return undefined;
    const mine = ++seq.current;
    const ctrl = new AbortController();
    setState((s) => ({ ...s, loading: true, error: null }));
    const timer = setTimeout(() => {
      api(`${url}?${query}`, "GET", undefined, ctrl.signal).then((body) => {
        if (mine !== seq.current) return;
        setState({ items: body.creators || [], total: body.total || 0, next: body.next_offset, options: body.options || {},
          noData: body.no_data || { count: 0, filters: [] }, blocker: body.blocker, sort: body.sort,
          loading: false, error: null });
      }).catch((error) => {
        if (mine === seq.current && error.name !== "AbortError") setState((s) => ({ ...s, loading: false, error }));
      });
    }, 250);
    return () => { clearTimeout(timer); ctrl.abort(); };
  }, [url, query, again, enabled]);

  const more = useCallback(async () => {
    if (state.next == null) return;
    const body = await api(`${url}?${query}&offset=${state.next}`);
    setState((s) => ({ ...s, items: [...s.items, ...(body.creators || [])], next: body.next_offset, total: body.total }));
  }, [url, query, state.next]);

  return { ...state, query, more, retry: () => setAgain((n) => n + 1) };
}
