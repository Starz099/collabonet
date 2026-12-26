import { useCallback, useEffect, useState } from "react";
import { api, token } from "../messaging/api.js";
import { stepUp } from "../account/step-up.js";
import { queuedMessage } from "../creator-team/model.js";

const base = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
const post = (path, body = {}) => api(path, "POST", body);

export const roomApi = {
  config: () => api("/deal-room/config"),
  capabilities: (id) => api(`/deals/${id}/room/capabilities`),
  deal: (id) => api(`/deals/${id}`),
  people: (id) => api(`/deals/${id}/people`),
  activity: (id) => api(`/deals/${id}/activity`),
  changeOwners: (id, body) => api(`/deals/${id}/owners`, "PUT", body),
  addParticipant: (id, body) => post(`/deals/${id}/participants`, body),
  removeParticipant: (id, pid) => api(`/deals/${id}/participants/${pid}`, "DELETE"),
  cancel: async (id, reason) => post(`/deals/${id}/cancel`, { reason, step_up_event_id: await stepUp("security_change", "deal", id) }),
  contracts: (id) => api(`/deals/${id}/contracts`),
  contract: (id, vid) => api(`/deals/${id}/contracts/${vid}`),
  resolveChange: (id, vid, rid, later) => post(`/deals/${id}/contracts/${vid}/change-requests/${rid}/resolve`, { resolved_in_version_id: later }),
  deliverables: (id) => api(`/deals/${id}/deliverables`),
  files: (id, did) => api(`/deals/${id}/deliverables/${did}/files`),
  fileUrl: (id, did, fid) => api(`/deals/${id}/deliverables/${did}/files/${fid}/download`),
  startUpload: (id, did, file, note) => post(`/deals/${id}/deliverables/${did}/uploads`, { filename: file.name, mime_type: file.type, size_bytes: file.size, note: note || null }),
  completeUpload: (id, did, fid) => post(`/deals/${id}/deliverables/${did}/uploads/${fid}/complete`),
  discardUpload: (id, did, fid) => api(`/deals/${id}/deliverables/${did}/uploads/${fid}`, "DELETE"),
  submit: (id, did, body) => post(`/deals/${id}/deliverables/${did}/submissions`, body),
  extensions: (id, did) => api(`/deals/${id}/deliverables/${did}/extensions`),
  requestExtension: (id, did, body) => post(`/deals/${id}/deliverables/${did}/extensions`, body),
  decideExtension: (id, did, rid, body) => post(`/deals/${id}/deliverables/${did}/extensions/${rid}/decision`, body),
  withdrawExtension: (id, did, rid) => post(`/deals/${id}/deliverables/${did}/extensions/${rid}/withdraw`),
  reject: async (id, did, reason) => post(`/deals/${id}/deliverables/${did}/reject`, { reason, step_up_event_id: await stepUp("deliverable_reject", "deal", id) }),
  workspace: (id) => api(`/deals/${id}/workspace`),
  ledger: (id) => api(`/deals/${id}/payments/ledger`),
  refunds: (id) => api(`/deals/${id}/payments/refunds`),
  requestRefund: (id, body) => post(`/deals/${id}/payments/refunds`, body),
  decideRefund: async (id, rid, decision, note) => post(`/deals/${id}/payments/refunds/${rid}/decision`, {
    decision, note: note || null, ...(decision === "approved" ? { step_up_event_id: await stepUp("refund_approve", "deal", id) } : {}),
  }),
  secondApproval: async (id, relId, decision) => post(`/deals/${id}/payments/releases/${relId}/second-approval`, {
    decision, ...(decision === "approved" ? { step_up_event_id: await stepUp("release_funds", "deal", id) } : {}),
  }),
  invoices: (id) => api(`/deals/${id}/payments/invoices`),
  creatorContext: (id) => api(`/deals/${id}/room/creator-context`),
  requestChanges: (id, vid, body) => post(`/deals/${id}/contracts/${vid}/request-changes`, body),
  acceptVersion: async (id, v) => post(`/deals/${id}/contracts/${v.id}/accept`, {
    party: "creator", content_hash: v.content_hash, step_up_event_id: await stepUp("contract_acceptance", "contract_version", v.id) }),
  signVersion: async (id, v) => post(`/deals/${id}/contracts/${v.id}/sign`, {
    party: "creator", content_hash: v.content_hash, step_up_event_id: await stepUp("contract_signature", "contract_version", v.id) }),
  earnings: (creatorId, query = "") => api(`/creators/${creatorId}/earnings${query}`),
  creatorInvoices: (creatorId, query = "") => api(`/creators/${creatorId}/invoices${query}`),
};

// Fetch a protected file (PDF) with the caller's credentials and hand it to the browser as a download.
export async function downloadPdf(path, filename) {
  const res = await fetch(`${base}/api/v1${path}`, { headers: { Authorization: `Bearer ${await token()}` }, cache: "no-store" });
  if (!res.ok) throw new Error(((await res.json().catch(() => ({}))).detail) || `Download failed (${res.status})`);
  const url = URL.createObjectURL(await res.blob());
  const link = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

// Upload a file straight to storage with the short-lived URL from the API, then confirm it.
export async function uploadDraft(dealId, deliverableId, file, note) {
  const start = await roomApi.startUpload(dealId, deliverableId, file, note);
  const put = await fetch(start.url, { method: "PUT", headers: { "Content-Type": start.content_type }, body: file });
  if (!put.ok) throw new Error("The upload to storage failed");
  return roomApi.completeUpload(dealId, deliverableId, start.id);
}

export function useLoad(fn, deps = []) {
  const [state, setState] = useState({ loading: true, data: null, error: null });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true }));
    fn().then((data) => live && setState({ loading: false, data, error: null }))
      .catch((e) => live && setState({ loading: false, data: null, error: e.message || "Could not load" }));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { ...state, reload: useCallback(() => setTick((n) => n + 1), []) };
}

// Run a write, keep its error for display, and reload what changed.
export function useAction(after) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const run = useCallback(async (fn) => {
    setBusy(true); setError(null); setNotice(null);
    // A manager with Ask me first on gets 202 {queued, message}: show who approves it instead of a result.
    try { const out = await fn(); setNotice(queuedMessage(out)); await after?.(out); return out; } catch (e) { setError(e.message || "That did not work"); return null; } finally { setBusy(false); }
  }, [after]);
  return { run, busy, error, notice, clear: () => setError(null) };
}

let configPromise;
export const loadConfig = () => (configPromise ||= roomApi.config().catch((e) => { configPromise = null; throw e; }));
export function useConfig() {
  const [config, setConfig] = useState(null);
  useEffect(() => { loadConfig().then(setConfig).catch(() => {}); }, []);
  return config;
}
