// Apply as a step sheet: pitch, rate per deliverable, work from the profile, (Ask me first note), review and send.
// The eligibility check runs before the sheet opens (the page does it). Loaded lazily.
import { useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Check, X } from "lucide-react";
import { cn } from "../../lib/cn.js";
import { money } from "./format.js";
import { findWorkApi, queued } from "./api.js";
import { useDetail } from "./useFindWork.js";
import { rateFor } from "./model.js";

const STEPS = ["Pitch", "Rate", "Work", "Review"];

export default function ApplySheet({ creatorId, brief, onClose, onSent }) {
  const reduce = useReducedMotion();
  const { data } = useDetail(creatorId, "brief", brief.id);
  const d = data || brief;
  const [step, setStep] = useState(0);
  const [pitch, setPitch] = useState("");
  const [rates, setRates] = useState(null);
  const [work, setWork] = useState([]);
  const [templates, setTemplates] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(null);
  const deliverables = d.deliverables?.length ? d.deliverables : [{ position: 0, title: "The brief", quantity: 1 }];
  const lines = rates || deliverables.map((x) => ({ key: x.position, title: x.title, quantity: x.quantity || 1, amount: rateFor(data?.rates, x, d.currency) }));
  const total = lines.reduce((s, l) => s + (Number(l.amount) || 0) * l.quantity, 0);
  const ppc = Number(d.pay_per_creator);
  const floor = data?.rate_floor && data.rate_floor.currency === d.currency ? Number(data.rate_floor.amount) : null;
  const belowFloor = floor != null && total > 0 && total < floor;
  const manager = data?.viewer?.manager;
  const loadTemplates = () => { if (!templates) findWorkApi.templates(creatorId).then((r) => setTemplates(r.templates)).catch(() => setTemplates([])); };
  const canNext = step === 0 ? pitch.trim().length > 0 : true;

  const send = async () => {
    setBusy(true); setError("");
    try {
      const body = { brief_id: d.id, pitch: pitch.trim(), ...(total > 0 ? { proposed_rate: String(total) } : {}), ...(work.length ? { portfolio_item_ids: work } : {}) };
      const out = await findWorkApi.apply(creatorId, body);
      const q = queued(out);
      setDone(q ? { queued: q } : { app: out });
      onSent(q ? null : out);
    } catch (e) { setError(e.message || "The application could not be sent"); } finally { setBusy(false); }
  };

  const panel = useMemo(() => ({ initial: reduce ? false : { opacity: 0, x: 12 }, animate: { opacity: 1, x: 0 }, exit: reduce ? undefined : { opacity: 0, x: -12 }, transition: { duration: 0.18, ease: "easeOut" } }), [reduce]);

  return createPortal(
    <div className="fixed inset-0 z-[55] flex items-end justify-center bg-black/30 sm:items-center sm:p-4" onMouseDown={onClose}>
      <motion.div role="dialog" aria-modal="true" aria-label={`Apply: ${d.title}`} onMouseDown={(e) => e.stopPropagation()}
        initial={reduce ? false : { y: 24, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ duration: 0.2, ease: "easeOut" }}
        className="flex max-h-[92vh] w-full max-w-lg flex-col overflow-hidden rounded-t-2xl bg-white shadow-2xl sm:rounded-2xl">
        <div className="flex items-center gap-3 border-b border-line px-5 py-3.5">
          <div className="min-w-0 flex-1"><p className="text-[11px] text-muted">Apply to</p><h2 className="truncate text-[15px] font-semibold">{d.title}</h2></div>
          <button type="button" onClick={onClose} aria-label="Close" className="rounded-md p-1 text-muted hover:bg-soft"><X size={16} /></button>
        </div>
        {!done && (
          <ol className="flex gap-1 px-5 pt-3" aria-label="Steps">
            {STEPS.map((s, i) => <li key={s} className="flex-1"><div className={cn("h-1 rounded-full", i <= step ? "bg-accent" : "bg-soft")} /><p className={cn("mt-1 text-[11px]", i === step ? "font-medium text-ink" : "text-faint")}>{s}</p></li>)}
          </ol>
        )}
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
          <AnimatePresence mode="wait" initial={false}>
            {done ? (
              <motion.div key="done" {...panel} className="flex flex-col items-center py-8 text-center">
                <motion.span initial={reduce ? false : { scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ duration: 0.22, ease: "easeOut" }}
                  className="flex size-14 items-center justify-center rounded-full bg-ok/10 text-ok"><Check size={28} /></motion.span>
                <p className="mt-3 text-[15px] font-semibold">{done.queued ? "Sent for approval" : "Application sent"}</p>
                <p className="mt-1 max-w-xs text-[13px] text-muted">{done.queued || "The brand sees your pitch and rate. You'll see Shortlisted, Accepted or Not selected here. Chat opens if they accept."}</p>
              </motion.div>
            ) : step === 0 ? (
              <motion.div key="pitch" {...panel} className="space-y-3">
                <label className="block text-[13px] font-medium" htmlFor="fw-pitch">Why you fit this brief</label>
                <textarea id="fw-pitch" value={pitch} onChange={(e) => setPitch(e.target.value)} maxLength={5000} rows={6} placeholder="A few lines on your idea, your audience and similar work."
                  className="w-full rounded-xl border border-line px-3 py-2 text-sm outline-none focus:border-accent" />
                <div className="flex flex-wrap gap-2 text-xs">
                  {data?.last_pitch && <button type="button" onClick={() => setPitch(data.last_pitch.pitch)} className="rounded-full border border-line px-3 py-1 hover:bg-soft">Reuse last pitch to {d.brand?.name || "this brand"}</button>}
                  <details className="relative" onToggle={loadTemplates}>
                    <summary className="cursor-pointer list-none rounded-full border border-line px-3 py-1 hover:bg-soft">Templates</summary>
                    <div className="absolute left-0 top-full z-10 mt-1 w-64 rounded-xl border border-line bg-white p-2 shadow-lg">
                      {templates == null ? <p className="p-2 text-muted">Loading…</p> : templates.length === 0 ? <p className="p-2 text-muted">No templates yet.</p>
                        : templates.map((t) => <button key={t.id} type="button" onClick={() => setPitch(t.body)} className="block w-full truncate rounded-lg px-2 py-1.5 text-left hover:bg-soft">{t.name}</button>)}
                    </div>
                  </details>
                  {pitch.trim() && <button type="button" onClick={() => { const name = window.prompt("Template name"); if (name) findWorkApi.addTemplate(creatorId, name.slice(0, 120), pitch.trim()).then((t) => setTemplates((x) => [t, ...(x || [])])).catch((e) => setError(e.message)); }} className="rounded-full border border-line px-3 py-1 hover:bg-soft">Save as template</button>}
                </div>
              </motion.div>
            ) : step === 1 ? (
              <motion.div key="rate" {...panel} className="space-y-3">
                <p className="text-[13px] text-muted">Your rate per deliverable, prefilled from your rate card. Leave empty to discuss it later.</p>
                <ul className="space-y-2">
                  {lines.map((l, i) => (
                    <li key={l.key} className="flex items-center gap-3">
                      <span className="min-w-0 flex-1 truncate text-[13px]">{l.title}{l.quantity > 1 ? ` × ${l.quantity}` : ""}</span>
                      <input type="number" min="0" inputMode="decimal" aria-label={`Rate for ${l.title}`} value={l.amount} placeholder="Rate"
                        onChange={(e) => setRates(lines.map((x, j) => (j === i ? { ...x, amount: e.target.value === "" ? "" : Number(e.target.value) } : x)))}
                        className="h-9 w-32 rounded-lg border border-line px-2 text-right text-sm outline-none focus:border-accent" />
                    </li>
                  ))}
                </ul>
                <div className="rounded-xl bg-soft px-3 py-2 text-[13px]">
                  <p className="flex justify-between"><span>Your total</span><b>{total ? money(total, d.currency) : "Not set"}</b></p>
                  <p className="flex justify-between text-muted"><span>The brief pays per creator</span><span>{money(ppc, d.currency)}</span></p>
                  {total > ppc && <p className="mt-1 text-xs text-warn">Your total is above what this brief pays per creator.</p>}
                </div>
                {belowFloor && <p className="rounded-lg bg-warn/10 px-3 py-2 text-xs text-warn">Only you see this: the total is below your private minimum of {money(floor, d.currency)}.</p>}
              </motion.div>
            ) : step === 2 ? (
              <motion.div key="work" {...panel} className="space-y-2">
                <p className="text-[13px] text-muted">Attach work from your profile (up to 6).</p>
                {!data?.portfolio?.length ? <p className="text-xs text-muted">No portfolio items on your profile yet.</p> : (
                  <ul className="space-y-1.5">{data.portfolio.map((p) => (
                    <li key={p.id}><label className="flex items-center gap-2 rounded-lg border border-line px-3 py-2 text-[13px]">
                      <input type="checkbox" className="accent-[#0f6b5c]" checked={work.includes(p.id)} disabled={!work.includes(p.id) && work.length >= 6}
                        onChange={(e) => setWork((w) => (e.target.checked ? [...w, p.id] : w.filter((x) => x !== p.id)))} />
                      <span className="min-w-0 flex-1 truncate">{p.title}</span>{p.platform && <span className="text-[11px] text-faint">{p.platform}</span>}</label></li>
                  ))}</ul>
                )}
              </motion.div>
            ) : (
              <motion.div key="review" {...panel} className="space-y-3 text-[13px]">
                {manager?.ask_me_first && <p className="rounded-lg bg-info/10 px-3 py-2 text-info">This goes to the creator for approval first.</p>}
                <div className="rounded-xl border border-line p-3"><p className="text-[11px] uppercase tracking-wide text-faint">Pitch</p><p className="mt-1 line-clamp-6 whitespace-pre-line">{pitch}</p></div>
                <p><span className="text-muted">Rate:</span> {total ? money(total, d.currency) : "To discuss"} · <span className="text-muted">Work attached:</span> {work.length}</p>
                <p className="text-xs text-muted">What happens next: the brand reviews applications and may shortlist you. You can withdraw while it says Applied. Chat opens only if they accept.</p>
              </motion.div>
            )}
          </AnimatePresence>
          {error && <p role="alert" className="mt-3 text-sm text-bad">{error}</p>}
        </div>
        <div className="flex items-center justify-between gap-2 border-t border-line px-5 py-3">
          {done ? <button type="button" onClick={onClose} className="press ml-auto h-10 rounded-xl bg-ink px-5 text-sm font-semibold text-white">Done</button> : (
            <>
              <button type="button" onClick={() => (step ? setStep(step - 1) : onClose())} className="h-10 rounded-xl px-3 text-sm text-muted hover:text-ink">{step ? "Back" : "Cancel"}</button>
              {step < STEPS.length - 1
                ? <button type="button" disabled={!canNext} onClick={() => setStep(step + 1)} className="press h-10 rounded-xl bg-ink px-5 text-sm font-semibold text-white disabled:bg-soft disabled:text-faint">Next</button>
                : <button type="button" disabled={busy || !pitch.trim()} onClick={send} className="press h-10 rounded-xl bg-ink px-5 text-sm font-semibold text-white disabled:opacity-60">{busy ? "Sending…" : manager?.ask_me_first ? "Send for approval" : "Send application"}</button>}
            </>
          )}
        </div>
        {!done && step === 0 && !pitch.trim() && <p className="px-5 pb-3 text-xs text-muted">Write a pitch to continue.</p>}
      </motion.div>
    </div>,
    document.body,
  );
}
