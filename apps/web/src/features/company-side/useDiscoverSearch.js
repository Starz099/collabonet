import { useCallback, useEffect, useRef, useState } from "react";
import { api, orgPath } from "./api.js";
import { CREATORS } from "../../lib/data.js";
import { FILTER_BY_ID, PROFILES, toQuery } from "../../lib/discover.js";
import { creator, discoveryProfile } from "../workspace/adapters.js";

// Discover search on the server. Option lists, sort options, presets and limits come from
// GET /organizations/{org}/discover/filters; results, totals, tab counts and the "why nothing matched" hint
// come from GET /organizations/{org}/creators. The page keeps only what it shows.
export const PAGE = 12;
const NONE = { options: {}, sorts: [], presets: [], limits: {}, currency: "", can: { advanced: false, rates: false }, filters: [] };
const label = (id) => FILTER_BY_ID[id]?.label || id;

// Creators from the API join the registries the cards and the Media Kit read.
function register(rows) {
  return rows.map((row) => {
    const c = creator(row);
    const at = CREATORS.findIndex((x) => x.id === c.id);
    if (at >= 0) CREATORS[at] = { ...CREATORS[at], ...c }; else CREATORS.push(c);
    PROFILES[c.id] = discoveryProfile(row);
    const m = row.match || {};
    return { c, status: m.status || "match", met: m.met || 0, total: m.total || 0, missing: (m.missing || []).map(label), noData: (m.no_data || []).map(label) };
  });
}

// The filter catalogue: options, sorts, presets, limits and what this person may use.
export function useDiscoverOptions(orgId) {
  const base = orgPath(orgId);
  const [catalogue, setCatalogue] = useState({ ...NONE, ready: false });
  useEffect(() => {
    let live = true;
    api(`${base}/discover/filters`).then((body) => live && setCatalogue({ ...NONE, ...body, ready: true }))
      .catch((error) => live && setCatalogue({ ...NONE, ready: true, error }));
    return () => { live = false; };
  }, [base]);
  return catalogue;
}

// One page of results for a filter object (lib/discover.js filterObject), plus "show more".
export function useDiscoverResults(orgId, { object, tab, sort, enabled = true }) {
  const base = orgPath(orgId);
  const [state, setState] = useState({ items: [], total: 0, next: null, tabs: {}, groups: { available: 0, busy: 0, other: 0, unverified: 0 }, noData: { count: 0, filters: [] }, blocker: null, max: 0, loading: true, error: null });
  const [again, setAgain] = useState(0);
  const seq = useRef(0);
  const query = toQuery(object, { tab, sort, limit: PAGE }).toString();

  useEffect(() => {
    if (!enabled) return undefined;
    const mine = ++seq.current;
    setState((s) => ({ ...s, loading: true, error: null }));
    const timer = setTimeout(() => {
      api(`${base}/creators?${query}`).then((body) => {
        if (mine !== seq.current) return;
        setState({ items: register(body.creators), total: body.total, next: body.next_offset, tabs: body.tabs, groups: body.groups, noData: body.no_data, blocker: body.blocker, max: body.max_results, loading: false, error: null });
      }).catch((error) => mine === seq.current && setState((s) => ({ ...s, items: [], total: 0, loading: false, error })));
    }, 250);
    return () => clearTimeout(timer);
  }, [base, query, again, enabled]);

  const more = useCallback(async () => {
    if (state.next == null) return;
    const body = await api(`${base}/creators?${query}&offset=${state.next}`);
    setState((s) => ({ ...s, items: [...s.items, ...register(body.creators)], next: body.next_offset }));
  }, [base, query, state.next]);

  return { ...state, query, more, retry: () => setAgain((n) => n + 1) };
}
