import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus, Trash2 } from "lucide-react";
import { useApp } from "../store.jsx";
import { creatorById, day, inr } from "../lib/data.js";
import { isPastDay, today } from "../lib/dates.js";
import { Button, Field, Input, Modal, Textarea } from "./ui.jsx";
import TermsExtras from "../features/deal-room/TermsExtras.jsx";

// Milestones follow deliverables: the total is split evenly, the last one absorbs the remainder.
export function buildMilestones(total, deliverables, prev = []) {
  const n = deliverables.length || 1;
  const each = Math.floor(total / n);
  return deliverables.map((d, i) => ({
    id: `M${i + 1}`, label: `${d.title} approved`, deliverableId: d.id,
    amount: i === n - 1 ? total - each * (n - 1) : each, funded: prev.find((m) => m.deliverableId === d.id)?.funded || false,
  }));
}

export function TermsForm({ initial, onSubmit, onCancel, submitLabel, withTitle, hint }) {
  const [t, setT] = useState({ ...initial, deliverables: initial.deliverables.map((d) => ({ ...d })) });
  const set = (patch) => setT((x) => ({ ...x, ...patch }));
  const setD = (i, patch) => set({ deliverables: t.deliverables.map((d, k) => (k === i ? { ...d, ...patch } : d)) });
  const ms = useMemo(() => buildMilestones(Number(t.total) || 0, t.deliverables), [t.total, t.deliverables]);
  const ok = Number(t.total) > 0 && t.deliverables.length > 0 && t.deliverables.every((d) => d.title.trim() && d.due && !isPastDay(d.due)) && Number(t.rounds) >= 0;
  return (
    <div className="space-y-gutter-lg">
      {hint && <p className="type-body-sm rounded-lg bg-surface-container-low px-gutter-md py-gutter-sm text-on-surface-variant">{hint}</p>}
      {withTitle && <Field label="Deal title"><Input value={t.title} onChange={(e) => set({ title: e.target.value })} /></Field>}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Total (₹)"><Input type="number" min={0} value={t.total} onChange={(e) => set({ total: Number(e.target.value) })} /></Field>
        <Field label="Included revision rounds" hint="A dispute opens only after rounds are used or a deadline is missed."><Input type="number" min={0} max={5} value={t.rounds} onChange={(e) => set({ rounds: Number(e.target.value) })} /></Field>
      </div>
      <div>
        <p className="type-label-md mb-1.5 text-on-surface">Deliverables, due dates and the milestone each releases</p>
        <ul className="space-y-2">
          {t.deliverables.map((d, i) => (
            <li key={d.id} className="grid grid-cols-[1fr_9.5rem_6rem_auto] items-center gap-2">
              <Input value={d.title} onChange={(e) => setD(i, { title: e.target.value })} placeholder="Deliverable" />
              <Input type="date" min={today()} aria-invalid={isPastDay(d.due) || undefined} value={d.due} onChange={(e) => setD(i, { due: e.target.value })} />
              <span className="type-body-sm text-right text-on-surface-variant tabular-nums">{inr(ms[i]?.amount)}</span>
              <button type="button" aria-label="Remove deliverable" disabled={t.deliverables.length < 2} onClick={() => set({ deliverables: t.deliverables.filter((_, k) => k !== i) })} className="grid size-8 place-items-center rounded-full text-on-surface-variant hover:bg-surface-container-low disabled:opacity-30"><Trash2 size={14} /></button>
            </li>
          ))}
        </ul>
        <Button size="sm" variant="ghost" className="mt-2" onClick={() => set({ deliverables: [...t.deliverables, { id: `DL-${t.deliverables.length + 1}`, title: "", due: day(21) }] })}><Plus size={13} />Add deliverable</Button>
      </div>
      <TermsExtras t={t} set={set} />
      <Field label="Note to the other side"><Textarea value={t.note || ""} onChange={(e) => set({ note: e.target.value })} placeholder="What changed, and why" /></Field>
      <p className="type-body-sm text-on-surface-variant">Payee: the creator's own verified payout account. A manager can never redirect funds.</p>
      <div className="flex justify-end gap-2">
        {onCancel && <Button variant="secondary" onClick={onCancel}>Cancel</Button>}
        <Button disabled={!ok} onClick={() => onSubmit({ ...t, total: Number(t.total), rounds: Number(t.rounds), milestones: ms })}>{submitLabel}</Button>
      </div>
    </div>
  );
}

// Prefill from the thread's source, the application and the creator's rates. Nothing is re-typed.
export function prefillTerms(state, thread) {
  const cr = creatorById(thread.creatorId);
  const src = thread.source;
  if (src.kind === "event") {
    const ev = state.events.find((e) => e.id === src.refId);
    return { title: `${src.title}: appearance`, total: cr.rates.Event || 20000, rounds: 1, note: "Prefilled from the event.", deliverables: [{ id: "DL-1", title: `Attend and cover ${src.title}`, due: ev?.date && !isPastDay(ev.date) ? ev.date : day(14) }] };
  }
  const b = state.briefs.find((x) => x.id === src.refId);
  const app = state.applications.find((a) => a.briefId === src.refId && a.creatorId === cr.id && a.status === "accepted");
  const parts = (b?.deliverables || "Content piece").split(",").map((s) => s.trim()).filter(Boolean);
  return {
    title: src.title, total: app?.rate || Math.round((b?.budget || 100000) / (b?.needed || 1)), rounds: 2, note: "Prefilled from the brief, the accepted application and the chat.",
    deliverables: parts.map((title, i) => ({ id: `DL-${i + 1}`, title, due: b?.deadline && !isPastDay(b.deadline) ? b.deadline : day(21) })),
  };
}

export function ProposeContract({ thread, onClose }) {
  const { state, act, getState } = useApp();
  const nav = useNavigate();
  if (!thread) return null;
  const existing = state.deals.find((d) => d.creatorId === thread.creatorId && d.source.refId === thread.source.refId && !["closed"].includes(d.status));
  return (
    <Modal open onClose={onClose} wide title="Propose contract">
      {existing ? (
        <div className="type-body-md space-y-gutter-md text-on-surface"><p>A deal for this source already exists: <b>{existing.title}</b> ({existing.number || existing.id}).</p><Button onClick={() => nav(`/brand/deals/${existing.id}`)}>Open deal room</Button></div>
      ) : (
        <TermsForm withTitle initial={prefillTerms(state, thread)} submitLabel="Open deal room" onCancel={onClose} hint={`Prefilled from ${thread.source.kind} "${thread.source.title}" and the chat so far. You can edit before sending.`}
          onSubmit={async (terms) => { if (await act("DEAL_CREATE", { threadId: thread.id, originId: thread.source.originId, terms })) { const id = getState().lastDealId; onClose(); nav(`/brand/deals/${id}`); } }} />
      )}
    </Modal>
  );
}
