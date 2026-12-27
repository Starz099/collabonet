import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Copy, Paperclip, Pencil, Star, Trash2, X } from "lucide-react";
import { useApp } from "../../store.jsx";
import { Button, Confirm, Field, Input, Modal, Select, Textarea } from "../../components/ui.jsx";
import { api, orgPath } from "../company-side/api.js";
import { useResource } from "../team/common.jsx";
import { isPastDay, today } from "../../lib/dates.js";
import { BriefExtraFields, DeliverableFormats, briefExtrasBody, briefExtrasOf, useBriefOptions } from "./FindWorkFields.jsx";

const day = (iso) => (iso ? new Date(new Date(iso) - new Date(iso).getTimezoneOffset() * 60000).toISOString().slice(0, 10) : "");
const kb = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

// Edit, duplicate and delete a draft. Each button shows only when the member holds that sub-permission.
export function BriefToolbar({ brief }) {
  const { session, reload } = useApp();
  const nav = useNavigate();
  const base = orgPath(session.orgId);
  const detail = useResource(() => api(`${base}/briefs/${brief.id}`), [brief.id, brief.status]);
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [error, setError] = useState("");
  const can = detail.data?.can || {};
  const draft = brief.status === "draft";
  if (!detail.data || !draft && !can.duplicate) return null;
  const attempt = async (job) => { setError(""); try { await job(); } catch (e) { setError(e.message); } };
  return (
    <>
      {draft && can.edit && <Button variant="secondary" onClick={() => setEditing(true)}><Pencil size={14} />Edit draft</Button>}
      {can.duplicate && <Button variant="secondary" onClick={() => attempt(async () => { const copy = await api(`${base}/briefs/${brief.id}/duplicate`, "POST"); await reload(); nav(`/brand/briefs/${copy.id}`); })}><Copy size={14} />Duplicate</Button>}
      {draft && can.delete && <Button variant="danger" onClick={() => setConfirm(true)}><Trash2 size={14} />Delete draft</Button>}
      {error && <span role="alert" className="text-xs text-bad">{error}</span>}
      {editing && <DraftEditor detail={detail.data} base={base} onClose={() => setEditing(false)} onSaved={async () => { setEditing(false); detail.retry(); await reload(); }} />}
      <Confirm open={confirm} onClose={() => setConfirm(false)} danger title="Delete this draft?" text="The draft and its files are removed. Published briefs cannot be deleted." cta="Delete draft"
        onConfirm={() => attempt(async () => { await api(`${base}/briefs/${brief.id}`, "DELETE"); setConfirm(false); await reload(); nav("/brand/briefs"); })} />
    </>
  );
}

function DraftEditor({ detail, base, onClose, onSaved }) {
  const options = useBriefOptions();
  const canBudget = detail.can.edit_budget && detail.budget_amount !== null;
  const [f, setF] = useState({
    title: detail.title, description: detail.description, budget_amount: detail.budget_amount ?? "", deadline: day(detail.deadline),
    min_followers: detail.min_followers ?? "", required_creator_count: detail.required_creator_count, platforms: detail.platforms,
    genres: detail.genres, deliverables: detail.deliverables.map((d) => d.title).join("\n"),
  });
  const [extra, setExtra] = useState(briefExtrasOf(detail));
  const [formats, setFormats] = useState(Object.fromEntries(detail.deliverables.filter((d) => d.format).map((d) => [d.title, d.format])));
  const titles = f.deliverables.split("\n").map((t) => t.trim()).filter(Boolean);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const toggle = (k, v) => set(k, f[k].includes(v) ? f[k].filter((i) => i !== v) : [...f[k], v]);
  const ok = f.title.trim() && f.description.trim() && Number(f.budget_amount) > 0;
  const save = async () => {
    if (isPastDay(f.deadline)) { setError("The deadline cannot be in the past."); return; }
    setBusy(true); setError("");
    // Deliverables keep their platform and due date when the title is unchanged.
    const old = new Map(detail.deliverables.map((d) => [d.title, d]));
    const deliverables = f.deliverables.split("\n").map((t) => t.trim()).filter(Boolean).map((title) => {
      const o = old.get(title);
      return { title, platform: o?.platform || null, format: formats[title] || null, quantity: o?.quantity || 1, due_at: o?.due_at || null, acceptance_criteria: o?.acceptance_criteria || null };
    });
    try {
      await api(`${base}/briefs/${detail.id}`, "PUT", {
        title: f.title.trim(), description: f.description.trim(), budget_amount: String(f.budget_amount),
        deadline: f.deadline ? new Date(f.deadline + "T23:59:00").toISOString() : null,
        min_followers: f.min_followers === "" ? null : Number(f.min_followers), required_creator_count: Number(f.required_creator_count) || 1,
        platforms: f.platforms, genres: f.genres, deliverables, ...briefExtrasBody(extra),
      });
      await onSaved();
    } catch (e) { setError(e.message); setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} wide title="Edit draft brief" footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!ok || busy || detail.budget_amount === null} onClick={save}>Save draft</Button></>}>
      {detail.budget_amount === null && <p className="mb-3 text-xs text-muted">You can see this brief but not its budget, so it cannot be edited here.</p>}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Title" className="sm:col-span-2"><Input value={f.title} onChange={(e) => set("title", e.target.value)} /></Field>
        <Field label="Description" className="sm:col-span-2"><Textarea value={f.description} onChange={(e) => set("description", e.target.value)} /></Field>
        <Field label="Deliverables" hint="One per line." className="sm:col-span-2"><Textarea value={f.deliverables} onChange={(e) => set("deliverables", e.target.value)} /></Field>
        <Field label={`Budget (${detail.currency})`} hint={canBudget ? undefined : "Changing the budget needs its own permission."}><Input type="number" min={1} disabled={!canBudget} value={f.budget_amount} onChange={(e) => set("budget_amount", e.target.value)} /></Field>
        <Field label="Deadline"><Input type="date" min={today()} value={f.deadline} onChange={(e) => set("deadline", e.target.value)} /></Field>
        <Field label="Creators needed"><Input type="number" min={1} value={f.required_creator_count} onChange={(e) => set("required_creator_count", e.target.value)} /></Field>
        <Field label="Minimum followers"><Input type="number" min={0} value={f.min_followers} onChange={(e) => set("min_followers", e.target.value)} /></Field>
        <Field label="Platforms" className="sm:col-span-2"><div className="flex flex-wrap gap-3 pt-1.5 text-sm">{options.platforms.map(({ value, label }) => <label key={value} className="flex items-center gap-1.5"><input type="checkbox" className="accent-ink" checked={f.platforms.includes(value)} onChange={() => toggle("platforms", value)} />{label}</label>)}</div></Field>
        <Field label="Genres" className="sm:col-span-2"><div className="flex flex-wrap gap-3 pt-1.5 text-sm">{options.genres.map((g) => <label key={g.id} className="flex items-center gap-1.5"><input type="checkbox" className="accent-ink" checked={f.genres.includes(g.name)} onChange={() => toggle("genres", g.name)} />{g.name}</label>)}</div></Field>
        <BriefExtraFields value={extra} onChange={setExtra} />
        <DeliverableFormats titles={titles} formats={formats} onChange={setFormats} />
      </div>
      {error && <p role="alert" className="mt-3 text-sm text-bad">{error}</p>}
    </Modal>
  );
}

// Files on a brief. Upload goes to quarantine, is scanned, and becomes downloadable once clean.
export function BriefAttachments({ briefId }) {
  const { session } = useApp();
  const base = orgPath(session.orgId);
  const detail = useResource(() => api(`${base}/briefs/${briefId}`), [briefId]);
  const input = useRef(null);
  const [state, setState] = useState({ busy: false, error: "" });
  const files = detail.data?.attachments || [];
  const can = detail.data?.can?.attach && detail.data.status === "draft";
  if (!detail.data || (!files.length && !can)) return null;
  const upload = async (file) => {
    setState({ busy: true, error: "" });
    try {
      const prepared = await api(`${base}/briefs/${briefId}/attachments/uploads`, "POST", { filename: file.name, mime_type: file.type || "application/octet-stream", size_bytes: file.size });
      const put = await fetch(prepared.url, { method: "PUT", headers: { "Content-Type": prepared.content_type }, body: file });
      if (!put.ok) throw new Error("The upload failed. Try again.");
      await api(`${base}/briefs/${briefId}/attachments/uploads/${prepared.id}/complete`, "POST");
      await api(`${base}/briefs/${briefId}/attachments`, "POST", { file_id: prepared.id });
      detail.retry();
      setState({ busy: false, error: "" });
    } catch (e) { setState({ busy: false, error: e.message }); }
  };
  const remove = (id) => api(`${base}/briefs/${briefId}/attachments/${id}`, "DELETE").then(detail.retry).catch((e) => setState({ busy: false, error: e.message }));
  const open = async (id) => { try { window.open((await api(`${base}/briefs/${briefId}/attachments/${id}/download`)).url, "_blank", "noopener"); } catch (e) { setState({ busy: false, error: e.message }); } };
  return (
    <div className="rounded-xl border border-line p-5 lg:col-span-2">
      <div className="flex items-center gap-2"><Paperclip size={14} /><p className="text-sm font-medium">Files</p><span className="text-xs text-faint">{files.length} of {detail.data.attachment_limit}</span>
        {can && <><input ref={input} type="file" hidden onChange={(e) => { if (e.target.files[0]) upload(e.target.files[0]); e.target.value = ""; }} />
          <Button size="sm" variant="secondary" className="ml-auto" disabled={state.busy || files.length >= detail.data.attachment_limit} onClick={() => input.current.click()}>{state.busy ? "Uploading" : "Attach file"}</Button></>}
      </div>
      <ul className="mt-3 divide-y divide-line text-sm">
        {files.map((f) => <li key={f.id} className="flex items-center gap-3 py-2"><span className="min-w-0 flex-1 truncate">{f.name}</span><span className="text-xs text-faint">{kb(f.size_bytes)}</span>
          {f.scan_status === "clean" ? <button className="text-xs text-accent" onClick={() => open(f.id)}>Download</button> : <span className="text-xs text-faint">{f.scan_status === "pending" ? "Scanning" : f.scan_status}</span>}
          {can && <button aria-label={`Remove ${f.name}`} className="text-faint hover:text-bad" onClick={() => remove(f.id)}><X size={13} /></button>}</li>)}
      </ul>
      {state.error && <p role="alert" className="mt-2 text-xs text-bad">{state.error}</p>}
    </div>
  );
}

// Internal shortlist of applicants (org.briefs.applicants.shortlist). Quotes show only with their own permission.
export function useApplicants(briefId) {
  const { session } = useApp();
  const base = orgPath(session.orgId);
  const [rows, setRows] = useState({});
  const [canShortlist, setCan] = useState(false);
  const load = useCallback(() => api(`${base}/briefs/${briefId}/applicants`).then((d) => { setRows(Object.fromEntries(d.applicants.map((a) => [a.id, a]))); setCan(d.can_shortlist); }).catch(() => setRows({})), [base, briefId]);
  useEffect(() => { load(); }, [load]);
  const toggle = (id, shortlisted) => api(`${base}/applications/${id}/shortlist`, "PUT", { shortlisted }).then(load);
  return { rows, toggle, canShortlist };
}

export function ShortlistButton({ applicant, toggle, allowed }) {
  const [error, setError] = useState("");
  if (!applicant || !allowed) return null;
  const on = !!applicant.shortlisted_at;
  return (
    <>
      <Button size="sm" variant={on ? "primary" : "ghost"} title={on ? `Shortlisted by ${applicant.shortlisted_by}` : "Add to the internal shortlist"} onClick={() => toggle(applicant.id, !on).catch((e) => setError(e.message))}><Star size={13} className={on ? "fill-current" : ""} />{on ? "Shortlisted" : "Shortlist"}</Button>
      {error && <span role="alert" className="text-xs text-bad">{error}</span>}
    </>
  );
}
