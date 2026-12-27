import { useCallback, useEffect, useState } from "react";
import { canAny } from "../../lib/perms.js";
import { useNavigate } from "react-router-dom";
import { Eye, Star } from "lucide-react";
import { Button, Modal, Select, Textarea } from "../../components/ui.jsx";
import { useAuth } from "../account/AuthContext.jsx";
import { api, downloadFile, orgPath, stepUp } from "../company-side/api.js";

const when = (iso) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

// What this person may do in a thread, from the same check the send endpoint uses. The composer disables
// each send button from `caps.actions`; the menu shows tools from `caps.can`.
export function useThreadCaps(threadId, revision) {
  const [caps, setCaps] = useState(null);
  const load = useCallback(() => api(`/conversations/${threadId}/capabilities`).then(setCaps).catch(() => setCaps(null)), [threadId]);
  useEffect(() => { load(); }, [load, revision]);
  return { caps, reload: load };
}

// Shown to everyone in the thread when someone outside it opened the conversation.
export function ThreadBanner({ caps }) {
  const log = caps?.privileged_access || [];
  if (!log.length) return null;
  return (
    <div role="status" className="type-body-sm flex shrink-0 items-start gap-2 rounded-lg border border-card-border bg-surface-container-lowest px-gutter-lg py-2 text-warn">
      <Eye size={14} className="mt-0.5 shrink-0" />
      <p>{log[0].member_name} opened this conversation on {when(log[0].accessed_at)} without being in it. Reason: {log[0].reason}{log.length > 1 ? ` (and ${log.length - 1} earlier ${log.length === 2 ? "opening" : "openings"})` : ""}.</p>
    </div>
  );
}

// Menu entries for the thread's company-side tools. `Item` is the menu's own button component. Dialogs are
// rendered by ThreadDialogs, outside the menu, so closing the menu does not close them.
export function ThreadMenu({ t, caps, Item, close, setTool }) {
  const nav = useNavigate();
  if (!caps || caps.side !== "brand") return null;
  const { can } = caps;
  const path = `/conversations/${t.id}`;
  const failed = (e) => setTool({ kind: "message", text: e.message });
  const exportPdf = async () => {
    close();
    try {
      const proof = await stepUp("export_data", "chat_thread", t.id);
      await downloadFile(`${path}/export`, { step_up_event_id: proof }, "conversation.pdf");
    } catch (e) { failed(e); }
  };
  const propose = async () => {
    close();
    try {
      const target = await api(`${path}/contract-target`);
      let dealId = target.deal?.id;
      if (!dealId && target.origin) dealId = (await api(`${orgPath(target.org_id)}/deals`, "POST", { [target.origin.field]: target.origin.id })).id;
      if (!dealId) throw new Error("Open the deal room from an accepted invite, application or walk-in spot.");
      nav(`/brand/deals/${dealId}`);
    } catch (e) { failed(e); }
  };
  return (
    <>
      <Item onClick={() => { close(); setTool({ kind: "people" }); }}>People in this chat</Item>
      <Item disabled={!can.summarize} onClick={() => { close(); setTool({ kind: "summary" }); }}>AI summary</Item>
      <Item disabled={!can.export} onClick={exportPdf}>Export chat as PDF</Item>
      <Item disabled={!can.propose_contract} onClick={propose}>Propose contract</Item>
    </>
  );
}

export function ThreadDialogs({ t, caps, reload, tool, onClose }) {
  if (!tool || !caps) return null;
  if (tool.kind === "people") return <PeopleModal t={t} caps={caps} reload={reload} onClose={onClose} />;
  if (tool.kind === "summary") return <SummaryModal path={`/conversations/${t.id}`} onClose={onClose} />;
  return <Modal open onClose={onClose} title="Could not finish"><p role="alert" className="text-sm">{tool.text}</p></Modal>;
}

function PeopleModal({ t, caps, reload, onClose }) {
  const path = `/conversations/${t.id}`;
  const [candidates, setCandidates] = useState([]);
  const [pick, setPick] = useState("");
  const [error, setError] = useState("");
  useEffect(() => { if (caps.can.add_participant) api(`${path}/participant-candidates`).then((d) => setCandidates(d.candidates)).catch(() => setCandidates([])); }, [path, caps.participants.length, caps.can.add_participant]);
  const run = async (job) => { setError(""); try { await job(); await reload(); } catch (e) { setError(e.message); } };
  return (
    <Modal open onClose={onClose} title="People from your company">
      <ul className="divide-y divide-card-border text-sm">
        {caps.participants.map((p) => (
          <li key={p.user_id} className="flex items-center gap-2 py-2">
            <Star size={13} className={p.is_primary_contact ? "fill-primary text-primary" : "text-faint"} aria-label={p.is_primary_contact ? "Primary contact" : undefined} />
            <span className="flex-1">{p.full_name}<span className="ml-2 text-xs text-faint">{p.role_label || p.label}</span></span>
            {caps.can.set_primary && !p.is_primary_contact && <Button size="sm" variant="ghost" onClick={() => run(() => api(`${path}/participants/${p.user_id}/primary`, "POST"))}>Make primary</Button>}
            {caps.can.remove_participant && !p.is_primary_contact && caps.participants.length > 1 && <Button size="sm" variant="ghost" onClick={() => run(() => api(`${path}/participants/${p.user_id}`, "DELETE"))}>Remove</Button>}
          </li>))}
      </ul>
      {caps.can.add_participant && (
        <div className="mt-4 flex gap-2">
          <Select className="flex-1" value={pick} onChange={(e) => setPick(e.target.value)} aria-label="Colleague to add"><option value="">Add a colleague</option>{candidates.map((c) => <option key={c.member_id} value={c.member_id}>{c.full_name}</option>)}</Select>
          <Button disabled={!pick} onClick={() => run(async () => { await api(`${path}/participants`, "POST", { member_id: pick }); setPick(""); })}>Add</Button>
        </div>)}
      <p className="mt-3 text-[11px] text-faint">The primary contact is the name the creator sees. A colleague needs inbox access to be added.</p>
      {error && <p role="alert" className="mt-2 text-sm text-bad">{error}</p>}
    </Modal>
  );
}

function SummaryModal({ path, onClose }) {
  const [summary, setSummary] = useState(null);
  const [status, setStatus] = useState({ configured: true, enabled: true });
  const [state, setState] = useState({ busy: false, error: "" });
  useEffect(() => { api(`${path}/summary`).then((d) => { setSummary(d.summary); setStatus({ configured: d.configured, enabled: d.enabled }); }).catch((e) => setState({ busy: false, error: e.message })); }, [path]);
  const make = async () => { setState({ busy: true, error: "" }); try { setSummary(await api(`${path}/summary`, "POST")); setState({ busy: false, error: "" }); } catch (e) { setState({ busy: false, error: e.message }); } };
  return (
    <Modal open onClose={onClose} title="AI summary" footer={<><Button variant="secondary" onClick={onClose}>Close</Button><Button disabled={state.busy || !status.configured || !status.enabled} onClick={make}>{summary ? "Refresh summary" : "Summarize"}</Button></>}>
      {!status.enabled && <p className="mb-2 text-sm text-muted">AI summaries are turned off for your company. A company admin can switch them on in Settings.</p>}
      {status.enabled && !status.configured && <p className="mb-2 text-sm text-muted">AI summaries are not configured on this server yet, so none can be made.</p>}
      {summary ? <><p className="whitespace-pre-wrap text-sm">{summary.summary}</p><p className="mt-2 text-[11px] text-faint">Written by {summary.model || "an AI model"} {when(summary.created_at)}. AI summaries can be wrong: check the messages.</p></> : <p className="text-sm text-muted">No summary yet.</p>}
      {state.error && <p role="alert" className="mt-2 text-sm text-bad">{state.error}</p>}
    </Modal>
  );
}

// "Open a conversation you are not in": needs the privileged permission and a written reason, and is logged.
export function PrivilegedOpen() {
  const { account } = useAuth();
  const orgs = (account?.workspaces || []).filter((w) => w.side === "brand" && canAny(w, ["org.inbox.threads.view"]));
  const [open, setOpen] = useState(false);
  const [orgId, setOrgId] = useState(orgs[0]?.id || "");
  const [list, setList] = useState(null);
  const [view, setView] = useState(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    if (!open || !orgId) return;
    setList(null);
    api(`${orgPath(orgId)}/threads`).then(setList).catch((e) => setList({ error: e.message, threads: [] }));
  }, [open, orgId]);
  if (!orgs.length) return null;
  const openThread = async (thread) => {
    setError("");
    try {
      const proof = await stepUp("security_change", "chat_thread", thread.id);
      setView({ thread, ...(await api(`${orgPath(orgId)}/threads/${thread.id}/open-privileged`, "POST", { reason, step_up_event_id: proof })) }); setReason("");
    }
    catch (e) { setError(e.message); }
  };
  const targets = (list?.threads || []).filter((x) => x.can_open_privileged);
  return (
    <>
      <button onClick={() => setOpen(true)} className="type-label-sm rounded-full border border-card-border bg-surface-container-lowest px-2.5 py-1 hover:bg-surface-container-low" title="Read a company conversation you are not part of. Logged.">Review a thread</button>
      {open && (
        <Modal open wide onClose={() => { setOpen(false); setView(null); setError(""); }} title={view ? `Reading ${view.thread.creator_name}` : "Open a conversation you are not in"}>
          {view ? (
            <div>
              <p className="mb-3 rounded-lg bg-unread-container px-3 py-2 text-xs text-warn">{view.banner} Valid until {when(view.valid_until)}. Read only.</p>
              <ul className="max-h-96 space-y-2 overflow-y-auto text-sm">{view.messages.map((m) => <li key={m.id} className="rounded-lg bg-surface-container-low px-3 py-1.5"><p className="text-[11px] text-faint">{m.sender_label} · {when(m.created_at)}</p><p className="whitespace-pre-wrap">{m.body || (m.attachments.length ? m.attachments.map((a) => a.name).join(", ") : "")}</p></li>)}</ul>
            </div>
          ) : (
            <div className="space-y-3 text-sm">
              {orgs.length > 1 && <Select value={orgId} onChange={(e) => setOrgId(e.target.value)} aria-label="Company">{orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</Select>}
              {!list ? <p className="text-muted">Loading</p> : list.error ? <p role="alert" className="text-bad">{list.error}</p> : targets.length === 0 ? <p className="text-muted">There is no conversation you may open this way.</p> : (
                <>
                  <p className="text-xs text-muted">Your name and reason are logged and shown to the people in the conversation. Give at least {list.reason_min_chars} characters. Access lasts {list.window_minutes} minutes.</p>
                  <Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why do you need to read this conversation?" aria-label="Reason" />
                  <ul className="divide-y divide-card-border">{targets.map((x) => <li key={x.id} className="flex items-center gap-3 py-2"><span className="flex-1">{x.creator_name}<span className="ml-2 text-xs text-faint">{x.colleagues.join(", ")}</span></span><Button size="sm" disabled={reason.trim().length < list.reason_min_chars} onClick={() => openThread(x)}>Open</Button></li>)}</ul>
                </>)}
              {error && <p role="alert" className="text-bad">{error}</p>}
            </div>)}
        </Modal>)}
    </>
  );
}
