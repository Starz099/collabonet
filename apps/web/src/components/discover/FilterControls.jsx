import { useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { TAXONOMY, optionsOf, profileOf } from "../../lib/discover.js";
import { Input, Select } from "../ui.jsx";
import { cn } from "../../lib/cn.js";

export const Pill = ({ on, onClick, children, count, disabled }) => (
  <button type="button" disabled={disabled} onClick={onClick} aria-pressed={on}
    className={cn("press inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs transition-colors disabled:cursor-not-allowed disabled:opacity-40", on ? "border-accent bg-accent-soft font-medium text-accent" : "border-line bg-white text-muted hover:border-faint hover:text-ink")}>
    {children}
    {count != null && <span className={cn("text-[11px]", on ? "text-accent/70" : "text-faint")}>{count}</span>}
  </button>
);

// One control per filter kind. `value` is undefined when the filter is off. Empty values call onChange(undefined).
export function FilterEditor({ def, value, onChange, creators, x, disabled }) {
  const countOf = (opt) => creators.filter((c) => { const v = def.get(c, profileOf(c.id), x); return Array.isArray(v) && v.includes(opt); }).length;
  const toggle = (opt) => {
    const cur = value || [];
    const next = cur.includes(opt) ? cur.filter((o) => o !== opt) : [...cur, opt];
    onChange(next.length ? next : undefined);
  };

  if (def.kind === "tree") {
    const rows = TAXONOMY.map((t) => ({ ...t, shown: t.niches.filter((n) => countOf(n) > 0 || (value || []).includes(n)) })).filter((t) => t.shown.length);
    return (
      <div className="space-y-3">
        {rows.map((t) => {
          const all = t.shown.every((n) => (value || []).includes(n));
          return (
            <div key={t.industry}>
              <button type="button" disabled={disabled} onClick={() => { const cur = value || []; const next = all ? cur.filter((n) => !t.shown.includes(n)) : [...new Set([...cur, ...t.shown])]; onChange(next.length ? next : undefined); }} className="mb-1.5 text-xs font-medium text-ink hover:text-accent">
                {t.industry} <span className="font-normal text-faint">{all ? "· clear all" : "· select all"}</span>
              </button>
              <div className="flex flex-wrap gap-1.5">{t.shown.map((n) => <Pill key={n} disabled={disabled} on={(value || []).includes(n)} onClick={() => toggle(n)} count={countOf(n)}>{n}</Pill>)}</div>
            </div>
          );
        })}
        <p className="text-[11px] text-faint">Any selected niche matches (OR). Different filters all have to match (AND).</p>
      </div>
    );
  }
  if (def.kind === "multi") {
    return <div className="flex flex-wrap gap-1.5">{optionsOf(def, creators).map((o) => <Pill key={o} disabled={disabled} on={(value || []).includes(o)} onClick={() => toggle(o)} count={countOf(o)}>{o}</Pill>)}</div>;
  }
  if (def.kind === "range") {
    const [lo, hi] = value || [null, null];
    const set = (a, b) => onChange(a == null && b == null ? undefined : [a, b]);
    const parse = (s) => (s === "" ? null : Number(s));
    return (
      <div>
        <div className="flex items-center gap-2">
          <Input type="number" min="0" disabled={disabled} className="h-8 w-24 text-[13px]" placeholder="Min" value={lo ?? ""} onChange={(e) => set(parse(e.target.value), hi)} />
          <span className="text-xs text-faint">to</span>
          <Input type="number" min="0" disabled={disabled} className="h-8 w-24 text-[13px]" placeholder="Max" value={hi ?? ""} onChange={(e) => set(lo, parse(e.target.value))} />
          <span className="text-xs text-muted">{def.unit}</span>
        </div>
        {def.note && <p className="mt-1.5 text-[11px] text-faint">{def.note}</p>}
      </div>
    );
  }
  if (def.kind === "bool") return <Pill disabled={disabled} on={value === true} onClick={() => onChange(value === true ? undefined : true)}>Yes</Pill>;
  if (def.kind === "date") return <Input type="date" disabled={disabled} className="h-8 w-44 text-[13px]" value={value || ""} onChange={(e) => onChange(e.target.value || undefined)} />;
  if (def.kind === "days") return <div className="flex flex-wrap gap-1.5">{def.options.map(([n, l]) => <Pill key={n} disabled={disabled} on={value === n} onClick={() => onChange(value === n ? undefined : n)}>{l}</Pill>)}</div>;
  if (def.kind === "rate") {
    const v = value || { format: "Any", max: "" };
    const set = (patch) => { const n = { ...v, ...patch }; onChange(n.max ? { format: n.format, max: Number(n.max) } : undefined); };
    return (
      <div>
        <div className="flex items-center gap-2">
          <Select disabled={disabled} className="h-8 w-32 text-[13px]" value={v.format} onChange={(e) => set({ format: e.target.value })}>{["Any", "Reel", "Story", "Post", "Video", "Short", "Event"].map((f) => <option key={f} value={f}>{f === "Any" ? "Any format" : f}</option>)}</Select>
          <span className="text-xs text-muted">up to ₹</span>
          <Input type="number" min="0" disabled={disabled} className="h-8 w-28 text-[13px]" placeholder="Max" value={v.max} onChange={(e) => set({ max: e.target.value })} />
        </div>
        <p className="mt-1.5 text-[11px] text-faint">Runs on the public starting-from band only. Creators who have not shared rates show "Rate not shared".</p>
      </div>
    );
  }
  return null;
}

// Small anchored popover for the quick filter bar. On phones it becomes a bottom sheet.
export function Popover({ label, active, summary, children, footer }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const h = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    const k = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", h);
    document.addEventListener("keydown", k);
    return () => { document.removeEventListener("mousedown", h); document.removeEventListener("keydown", k); };
  }, [open]);
  return (
    <div ref={ref} className="relative shrink-0">
      <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)}
        className={cn("press inline-flex h-9 items-center gap-1.5 rounded-lg border px-3 text-[13px] transition-colors", active ? "border-accent bg-accent-soft font-medium text-accent" : "border-line bg-white text-ink hover:bg-soft")}>
        {label}{summary && <span className="max-w-28 truncate text-xs font-normal opacity-80">{summary}</span>}
        <ChevronDown size={13} className={cn("transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="fixed inset-x-3 bottom-3 z-40 max-h-[70vh] overflow-y-auto rounded-xl border border-line bg-white p-4 shadow-xl sm:absolute sm:inset-x-auto sm:bottom-auto sm:left-0 sm:top-full sm:mt-1.5 sm:w-80">
          {children}
          {footer && <div className="mt-3 flex items-center justify-between border-t border-line pt-3 text-xs text-muted">{footer}</div>}
        </div>
      )}
    </div>
  );
}
