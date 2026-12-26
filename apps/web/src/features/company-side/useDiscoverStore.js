import { useCallback, useEffect, useMemo, useState } from "react";
import { api, downloadCsv, orgPath, stepUp } from "./api.js";
import { fromFilterObject } from "../../lib/discover.js";

// Shortlists, saved searches, match alerts and export for Discover. All of it lives in the database, so it
// follows the person to another browser. Limits and the visibility choices come from /discover/config.
const LABEL = { private: "Private", branch: "Branch", organization: "Organization" };
const CODE = Object.fromEntries(Object.entries(LABEL).map(([code, label]) => [label, code]));

const adaptList = (row) => ({
  id: row.id, name: row.name, visibility: LABEL[row.visibility] || row.visibility, ownerId: row.owner_member_id,
  ownerName: row.owner_name, ids: row.creator_ids,
});
// A saved search keeps the filter object the page sends (lib/discover.js filterObject). The server runs the same object
// for the page and for new-match alerts, so opening it here only turns it back into chips.
const adaptSearch = (row) => {
  const page = fromFilterObject(row.filters);
  return {
    id: row.id, name: row.name, visibility: LABEL[row.visibility] || row.visibility, ownerId: row.owner_member_id,
    ownerName: row.owner_name, ...page, campaignKey: row.ui_state?.campaignKey || "", alerts: row.alerts_enabled,
    server: row.filters,
  };
};

export default function useDiscoverStore(orgId) {
  const base = orgPath(orgId);
  const [state, setState] = useState({ config: null, lists: [], searches: [], alerts: [], loaded: false, error: null });
  const reload = useCallback(async () => {
    try {
      const config = await api(`${base}/discover/config`);
      const [lists, searches, alerts] = await Promise.all([
        api(`${base}/shortlists`), api(`${base}/saved-searches`),
        config.can.alerts ? api(`${base}/saved-searches/alerts`) : { alerts: [] },
      ]);
      setState({ config, lists: lists.shortlists.map(adaptList), searches: searches.saved_searches.map(adaptSearch),
        alerts: alerts.alerts, loaded: true, error: null });
    } catch (error) {
      setState((s) => ({ ...s, loaded: true, error }));
    }
  }, [base]);
  useEffect(() => { reload(); }, [reload]);

  // Each change goes to the server first; the page re-reads the result.
  const run = useCallback(async (request) => { const out = await request(); await reload(); return out; }, [reload]);
  const limits = state.config?.limits || {};
  const visibilities = useMemo(() => (state.config?.visibilities || []).map((v) => LABEL[v.code] || v.label), [state.config]);

  return {
    ...state, limits, visibilities, can: state.config?.can || {}, exportQuota: state.config?.export,
    reload,
    createList: (name, ids) => run(() => api(`${base}/shortlists`, "POST", { name, creator_ids: ids })),
    addToList: (id, ids) => run(() => api(`${base}/shortlists/${id}/items`, "POST", { creator_ids: ids })),
    removeFromList: (id, creatorId) => run(() => api(`${base}/shortlists/${id}/items/${creatorId}`, "DELETE")),
    deleteList: (id) => run(() => api(`${base}/shortlists/${id}`, "DELETE")),
    setListVisibility: (id, label) => run(() => api(`${base}/shortlists/${id}`, "PATCH", { visibility: CODE[label] || label })),
    exportList: (list) => run(async () => {
      const proof = await stepUp("export_data", "creator_list", list.id);
      const out = await api(`${base}/shortlists/${list.id}/export`, "POST", { step_up_event_id: proof });
      downloadCsv(out.name, out.columns, out.rows);
      return out;
    }),
    saveSearch: (name, label, filters, campaignKey) => run(() => api(`${base}/saved-searches`, "POST", {
      name, visibility: CODE[label] || label, filters, ui_state: { campaignKey },
    })),
    renameSearch: (id, name) => run(() => api(`${base}/saved-searches/${id}`, "PATCH", { name })),
    duplicateSearch: (id) => run(() => api(`${base}/saved-searches/${id}/duplicate`, "POST")),
    deleteSearch: (id) => run(() => api(`${base}/saved-searches/${id}`, "DELETE")),
    setAlerts: (id, enabled) => run(() => api(`${base}/saved-searches/${id}/alerts`, "PUT", { enabled })),
    markSeen: (id) => run(() => api(`${base}/saved-searches/${id}/alerts/seen`, "POST")),
    // Opening a media kit is logged by the server when the kit is read.
    logKitOpen: (creatorId) => api(`${base}/creators/${creatorId}`).catch(() => null),
    compare: (ids) => api(`${base}/discover/compare`, "POST", { creator_ids: ids }),
  };
}
