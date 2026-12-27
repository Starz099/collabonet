import { useState } from "react";
import { Download, StickyNote, Tag, UserMinus } from "lucide-react";
import { Avatar, Button, Card, Chip, Empty, Field, Modal, Select, Textarea } from "../../components/ui.jsx";
import { api, downloadCsv, orgPath, stepUp } from "../company-side/api.js";
import { ErrorState, Skeleton, useResource } from "../team/common.jsx";

const day = (iso) => (iso ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "");

// The roster from the database: owner, tags, notes, ending a relationship and export. Rates and terms never appear here.
export default function RosterTable({ orgId, renderExtra }) {
  const base = orgPath(orgId);
  const res = useResource(() => api(`${base}/roster`), [orgId]);
  const [modal, setModal] = useState(null); // { kind: notes | tags | end, row }
  const [showEnded, setShowEnded] = useState(false);
  const [message, setMessage] = useState({ text: "", bad: false });
  if (res.loading && !res.data) return <Skeleton rows={4} />;
  if (res.error) return <ErrorState what="the roster" error={res.error} onRetry={res.retry} />;
  const { roster, options, can, export: quota } = res.data;
  const label = (list, code) => list.find((o) => o.code === code)?.label || code;
  const rows = roster.filter((r) => showEnded || !r.ended_at);
  const fail = (e) => setMessage({ text: e.message, bad: true });

  const exportRoster = async () => {
    try {
      const proof = await stepUp("export_data", "organization", orgId);
      const out = await api(`${base}/roster/export`, "POST", { step_up_event_id: proof });
      downloadCsv("roster", out.columns, out.rows);
      setMessage({ text: `Exported ${out.rows.length} creators. The export is logged. ${out.export.remaining} left today.`, bad: false });
      res.retry();
    } catch (e) { fail(e); }
  };

  return (
    <>
      <div className="mb-3 flex flex-wrap items-center gap-3 px-[26px] text-sm text-muted">
        <label className="flex items-center gap-1.5"><input type="checkbox" className="accent-ink" checked={showEnded} onChange={(e) => setShowEnded(e.target.checked)} />Show ended relationships</label>
        {can.export && <Button size="sm" variant="secondary" className="ml-auto" disabled={quota.remaining === 0} title={quota.remaining === 0 ? "Daily export limit reached" : ""} onClick={exportRoster}><Download size={13} />Export ({quota.remaining} of {quota.daily_limit} left today)</Button>}
      </div>
      {message.text && <p role={message.bad ? "alert" : "status"} className={`mb-3 text-sm ${message.bad ? "text-bad" : "text-muted"}`}>{message.text}</p>}
      {rows.length === 0 ? <Empty title="No creators yet" text="Accepted creators appear here." /> : (
        <Card className="divide-y divide-line">
          {rows.map((r) => (
            <div key={r.creator_id} className="flex flex-wrap items-center gap-4 px-5 py-4">
              <Avatar name={r.creator_name} />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium">{r.creator_name}</p>
                <p className="text-xs text-muted">@{r.handle}{r.city ? ` · ${r.city}` : ""} · {r.deal_count} deal{r.deal_count === 1 ? "" : "s"} · {r.owner_name ? `owner ${r.owner_name}${r.branch_name ? `, ${r.branch_name}` : ""}` : "no owner"}</p>
                {r.tags.length > 0 && <p className="mt-1 flex flex-wrap gap-1">{r.tags.map((t) => <Chip key={t}>{label(options.tags, t)}</Chip>)}</p>}
                {r.ended_at && <p className="mt-1 text-xs text-muted">Ended {day(r.ended_at)}: {label(options.end_reasons, r.end_reason)}.{r.preferred_contact_name && r.preferred_contact_until ? ` ${r.preferred_contact_name} is the preferred contact until ${day(r.preferred_contact_until)}.` : ""}</p>}
                {!r.ended_at && r.preferred_contact_name && r.preferred_contact_until && new Date(r.preferred_contact_until) > new Date() && <p className="mt-1 text-xs text-muted">Preferred contact until {day(r.preferred_contact_until)}: {r.preferred_contact_name}</p>}
              </div>
              <div className="flex w-28 shrink-0 justify-start"><Chip tone={r.ended_at ? "muted" : r.claim_state === "engaged" ? "ok" : "info"}>{r.ended_at ? "Ended" : r.claim_state ? r.claim_state : "Worked with"}</Chip></div>
              <div className="flex flex-wrap items-center gap-1.5">
                <Button size="sm" variant="ghost" onClick={() => setModal({ kind: "notes", row: r })}><StickyNote size={13} />Notes{r.note_count ? ` (${r.note_count})` : ""}</Button>
                {can.tags && <Button size="sm" variant="ghost" onClick={() => setModal({ kind: "tags", row: r })}><Tag size={13} />Tags</Button>}
                {can.end && !r.ended_at && <Button size="sm" variant="ghost" onClick={() => setModal({ kind: "end", row: r })}><UserMinus size={13} />End</Button>}
                <div className="flex w-40 shrink-0 items-center justify-end gap-1.5">{renderExtra?.(r)}</div>
              </div>
            </div>
          ))}
        </Card>
      )}
      {modal?.kind === "notes" && <NotesModal base={base} row={modal.row} canWrite={can.notes} max={res.data.note_max_chars} onClose={() => { setModal(null); res.retry(); }} />}
      {modal?.kind === "tags" && <TagsModal base={base} row={modal.row} options={options.tags} onClose={() => setModal(null)} onSaved={() => { setModal(null); res.retry(); }} />}
      {modal?.kind === "end" && <EndModal base={base} row={modal.row} reasons={options.end_reasons} onClose={() => setModal(null)} onSaved={() => { setModal(null); res.retry(); }} />}
    </>
  );
}

function NotesModal({ base, row, canWrite, max, onClose }) {
  const notes = useResource(() => api(`${base}/roster/${row.creator_id}/notes`), [row.creator_id]);
  const [body, setBody] = useState("");
  const [error, setError] = useState("");
  const add = async () => { setError(""); try { await api(`${base}/roster/${row.creator_id}/notes`, "POST", { body }); setBody(""); notes.retry(); } catch (e) { setError(e.message); } };
  return (
    <Modal open onClose={onClose} title={`Notes on ${row.creator_name}`}>
      <p className="mb-3 text-xs text-muted">Internal. The creator never sees these.</p>
      {canWrite && <div className="mb-4"><Textarea maxLength={max} value={body} onChange={(e) => setBody(e.target.value)} placeholder="Add a note" /><Button size="sm" className="mt-2" disabled={!body.trim()} onClick={add}>Add note</Button></div>}
      {error && <p role="alert" className="mb-2 text-sm text-bad">{error}</p>}
      {notes.loading && !notes.data ? <p className="text-sm text-muted">Loading</p> : (notes.data?.notes || []).length === 0 ? <p className="text-sm text-muted">No notes yet.</p> : (
        <ul className="space-y-2">{notes.data.notes.map((n) => <li key={n.id} className="rounded-lg bg-soft px-3 py-2 text-sm"><p className="whitespace-pre-wrap">{n.body}</p><p className="mt-1 text-[11px] text-faint">{n.author} · {day(n.created_at)}</p></li>)}</ul>)}
    </Modal>
  );
}

function TagsModal({ base, row, options, onClose, onSaved }) {
  const [tags, setTags] = useState(row.tags);
  const [error, setError] = useState("");
  const toggle = (code) => setTags((t) => (t.includes(code) ? t.filter((i) => i !== code) : [...t, code]));
  const save = async () => { try { await api(`${base}/roster/${row.creator_id}/tags`, "PUT", { tags }); onSaved(); } catch (e) { setError(e.message); } };
  return (
    <Modal open onClose={onClose} title={`Tags for ${row.creator_name}`} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save}>Save tags</Button></>}>
      <div className="flex flex-wrap gap-3 text-sm">{options.map((o) => <label key={o.code} className="flex items-center gap-1.5"><input type="checkbox" className="accent-ink" checked={tags.includes(o.code)} onChange={() => toggle(o.code)} />{o.label}</label>)}</div>
      {error && <p role="alert" className="mt-3 text-sm text-bad">{error}</p>}
    </Modal>
  );
}

function EndModal({ base, row, reasons, onClose, onSaved }) {
  const [reason, setReason] = useState(reasons[0]?.code || "");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const end = async () => { try { await api(`${base}/roster/${row.creator_id}/end`, "POST", { reason, note: note.trim() || null }); onSaved(); } catch (e) { setError(e.message); } };
  return (
    <Modal open onClose={onClose} title={`End the relationship with ${row.creator_name}?`} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant="danger" onClick={end}>End relationship</Button></>}>
      <p className="mb-3 text-sm text-muted">This releases your claim on the creator. The previous owner stays the preferred contact for a set period, then anyone can reach out.</p>
      <div className="space-y-3">
        <Field label="Reason"><Select value={reason} onChange={(e) => setReason(e.target.value)}>{reasons.map((o) => <option key={o.code} value={o.code}>{o.label}</option>)}</Select></Field>
        <Field label="Note (optional)"><Textarea maxLength={240} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      </div>
      {error && <p role="alert" className="mt-3 text-sm text-bad">{error}</p>}
    </Modal>
  );
}
