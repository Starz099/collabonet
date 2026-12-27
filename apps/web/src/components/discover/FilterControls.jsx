import { useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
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
// `options` are this filter's choices from the API: [{ value, label }].
export function FilterEditor({ def, value, onChange, options = [], disabled, limits = {}, currency = "", advancedLocked = false }) {
  const toggle = (opt) => {
    const cur = value || [];
    const next = cur.includes(opt) ? cur.filter((o) => o !== opt) : [...cur, opt];
    onChange(next.length ? next : undefined);
  };
  const share = def.limitKey && limits[def.limitKey] != null ? `Counts creators whose audience share is at least ${limits[def.limitKey]}%.` : "";

  if (def.kind === "multi") {
    return (
      <div>
        <div className="flex flex-wrap gap-1.5">{options.map((o) => <Pill key={o.value} disabled={disabled} on={(value || []).includes(o.value)} onClick={() => toggle(o.value)}>{o.label}</Pill>)}</div>
        {(def.note || share) && <p className="mt-1.5 text-[11px] text-faint">{[def.note, share].filter(Boolean).join(" ")}</p>}
      </div>
    );
  }
  if (def.kind === "range") {
    const [lo, hi] = value || [null, null];
    const set = (a, b) => onChange(a == null && b == null ? undefined : [a, b]);
    const parse = (s) => (s === "" ? null : Number(s));
    const maxLocked = advancedLocked && def.advancedParam === 1;
    return (
      <div>
        <div className="flex items-center gap-2">
          <Input type="number" min="0" disabled={disabled} className="h-8 w-24 text-[13px]" placeholder="Min" value={lo ?? ""} onChange={(e) => set(parse(e.target.value), hi)} />
          <span className="text-xs text-faint">to</span>
          <Input type="number" min="0" disabled={disabled || maxLocked} title={maxLocked ? "A maximum needs advanced search permission." : undefined} className="h-8 w-24 text-[13px]" placeholder="Max" value={hi ?? ""} onChange={(e) => set(lo, parse(e.target.value))} />
          <span className="text-xs text-muted">{def.unit}</span>
        </div>
        {def.note && <p className="mt-1.5 text-[11px] text-faint">{def.note}</p>}
      </div>
    );
  }
  if (def.kind === "toggle") {
    return (
      <label className="flex items-center gap-2 text-[13px] text-muted">
        <input type="checkbox" className="size-4 accent-ink" disabled={disabled} checked={value === true} onChange={(e) => onChange(e.target.checked ? true : undefined)} />
        {def.note || "On"}
      </label>
    );
  }
  if (def.kind === "single") {
    const opts = def.choices || options;
    return <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label={def.label}>{opts.map((o) => <Pill key={o.value} disabled={disabled} on={value === o.value} onClick={() => onChange(value === o.value ? undefined : o.value)}>{o.label}</Pill>)}</div>;
  }
  if (def.kind === "number") {
    return (
      <div className="flex items-center gap-2">
        <Input type="number" min="0" max={def.max} step={def.step || 1} disabled={disabled} aria-label={def.label} className="h-8 w-28 text-[13px]" value={value ?? ""} onChange={(e) => onChange(e.target.value === "" ? undefined : Number(e.target.value))} />
        <span className="text-xs text-muted">{def.unit === "stars" ? "stars" : def.unit}</span>
      </div>
    );
  }
  if (def.kind === "window") {
    const v = value || { days: null, from: "", to: "" };
    const set = (patch) => { const n = { ...v, ...patch }; onChange(n.days == null && !n.from && !n.to ? undefined : n); };
    return (
      <div className="space-y-2">
        <div className="flex flex-wrap gap-1.5">{options.map((o) => <Pill key={o.value} disabled={disabled} on={v.days === Number(o.value)} onClick={() => set({ days: v.days === Number(o.value) ? null : Number(o.value), from: "", to: "" })}>{o.label}</Pill>)}</div>
        <div className="flex items-center gap-2">
          <Input type="date" aria-label={`${def.label} from`} disabled={disabled} className="h-8 w-36 text-[13px]" value={v.from || ""} onChange={(e) => set({ from: e.target.value, days: null })} />
          <span className="text-xs text-faint">to</span>
          <Input type="date" aria-label={`${def.label} to`} disabled={disabled} className="h-8 w-36 text-[13px]" value={v.to || ""} onChange={(e) => set({ to: e.target.value, days: null })} />
        </div>
      </div>
    );
  }
  if (def.kind === "tri") return <TriEditor def={def} value={value} onChange={onChange} options={options} disabled={disabled} />;
  if (def.kind === "days") return <div className="flex flex-wrap gap-1.5">{options.map((o) => <Pill key={o.value} disabled={disabled} on={value === Number(o.value)} onClick={() => onChange(value === Number(o.value) ? undefined : Number(o.value))}>{o.label}</Pill>)}</div>;
  if (def.kind === "rate") return <RateEditor value={value} onChange={onChange} options={options} disabled={disabled} currency={currency} />;
  return null;
}

function RateEditor({ value, onChange, options, disabled, currency }) {
    const v = value || { format: "any", max: "" };
    const set = (patch) => { const n = { ...v, ...patch }; onChange(n.max ? { format: n.format, max: Number(n.max) } : undefined); };
    return (
      <div>
        <div className="flex items-center gap-2">
          <Select disabled={disabled} className="h-8 w-32 text-[13px]" value={v.format} onChange={(e) => set({ format: e.target.value })}>
            <option value="any">Any format</option>
            {(options || []).map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
          </Select>
          <span className="text-xs text-muted">up to {currency}</span>
          <Input type="number" min="0" disabled={disabled} className="h-8 w-28 text-[13px]" placeholder="Max" value={v.max} onChange={(e) => set({ max: e.target.value })} />
        </div>
        <p className="mt-1.5 text-[11px] text-faint">Runs on the public starting-from band only, never an exact amount. Creators without a public rate show as "Data not shared".</p>
      </div>
    );
}

// Each value is off, include or exclude (tap cycles). Optional "match all" and "include items with none".
function TriEditor({ def, value, onChange, options, disabled }) {
  const [find, setFind] = useState("");
  const v = value || { include: [], exclude: [], mode: "any", none: false };
  const state = (x) => (v.include.includes(x) ? "include" : v.exclude.includes(x) ? "exclude" : "off");
  const emit = (n) => onChange(!n.include.length && !n.exclude.length ? undefined : n);
  const cycle = (x) => {
    const s = state(x);
    const include = v.include.filter((i) => i !== x);
    const exclude = v.exclude.filter((i) => i !== x);
    if (s === "off") include.push(x); else if (s === "include") exclude.push(x);
    emit({ ...v, include, exclude });
  };
  const shown = options.filter((o) => !find || String(o.label).toLowerCase().includes(find.toLowerCase()));
  return (
    <div className="space-y-2">
      {options.length > 8 && <Input aria-label={`Find a ${def.label.toLowerCase()}`} placeholder={`Find a ${def.label.toLowerCase()}`} className="h-8 text-[13px]" value={find} onChange={(e) => setFind(e.target.value)} />}
      <div className="flex max-h-48 flex-wrap gap-1.5 overflow-y-auto">
        {shown.map((o) => {
          const s = state(o.value);
          return (
            <button key={o.value} type="button" disabled={disabled} onClick={() => cycle(o.value)} aria-label={`${o.label}: ${s === "off" ? "not used" : s}. Tap to change.`}
              className={cn("press inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs", s === "include" ? "border-accent bg-accent-soft font-medium text-accent" : s === "exclude" ? "border-bad/40 bg-bad/5 text-bad line-through" : "border-line bg-white text-muted hover:text-ink")}>
              {s === "include" ? "✓ " : s === "exclude" ? "✕ " : ""}{o.label}{o.count != null && <span className="text-[11px] opacity-70">{o.count}</span>}
            </button>
          );
        })}
      </div>
      {!def.noMode && (
        <div className="flex flex-wrap items-center gap-3 text-xs text-muted">
          <span className="inline-flex overflow-hidden rounded-md border border-line" role="group" aria-label="Match">
            {[["any", "Match any"], ["all", "Match all"]].map(([m, l]) => <button key={m} type="button" aria-pressed={v.mode === m} onClick={() => emit({ ...v, mode: m })} className={cn("px-2 py-0.5", v.mode === m ? "bg-ink text-white" : "")}>{l}</button>)}
          </span>
          <label className="flex items-center gap-1.5"><input type="checkbox" className="accent-ink" checked={!!v.none} onChange={(e) => emit({ ...v, none: e.target.checked })} />Include ones with no {def.label.toLowerCase()}</label>
        </div>
      )}
      <p className="text-[11px] text-faint">Tap once to include, twice to exclude, three times to clear.</p>
    </div>
  );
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
        className={cn("type-label-sm press inline-flex h-9 items-center gap-1 rounded-full border px-3 transition-colors duration-state-change ease-state-change", active ? "border-primary bg-primary text-on-primary" : "border-card-border bg-surface-container-lowest text-on-surface hover:bg-surface-container-low")}>
        {label}{summary && <span className="max-w-28 truncate text-xs font-normal opacity-80">{summary}</span>}
        <ChevronDown size={15} className={cn("transition-transform", active ? "text-on-primary" : "text-on-surface-variant", open && "rotate-180")} />
      </button>
      {open && (
        <div className="fixed inset-x-3 bottom-3 z-40 max-h-[70vh] overflow-y-auto rounded-xl border border-line bg-white p-4 shadow-xl sm:absolute sm:inset-x-auto sm:bottom-auto sm:right-0 sm:top-full sm:mt-1.5 sm:w-80">
          {children}
          {footer && <div className="mt-3 flex items-center justify-between border-t border-line pt-3 text-xs text-muted">{footer}</div>}
        </div>
      )}
    </div>
  );
}
