// The Discover filter bar, reused by creator Network and agency Find Creators: search, quick filters, applied chips,
// sort, and the full FiltersPanel (grouped filters, Must / Nice to have, Advanced AND/OR, live count).
import { useState } from "react";
import { Search, SlidersHorizontal, X } from "lucide-react";
import { FILTER_BY_ID, advCount, emptyAdv, entriesFor, filterLabel, isEmptyValue, optionsFor } from "../../lib/discover.js";
import { FilterEditor, Popover } from "../../components/discover/FilterControls.jsx";
import FiltersPanel from "../../components/discover/FiltersPanel.jsx";
import { cn } from "../../lib/cn.js";

const QUICK = ["genre", "platform", "city", "followers"];

export default function CreatorFilters({
  catalog, filters, setFilters, text, setText, strict, setStrict, adv, setAdv, sort, setSort,
  total = 0, pending = false, placeholder = "Search creators", quick = QUICK, onClear,
}) {
  const options = catalog.options || {};
  const [panel, setPanel] = useState(false);
  const can = { advanced: false, rates: false, ...(catalog.can || {}) };
  const allowed = catalog.filters || [];
  const entries = entriesFor(options, can).filter((e) => !allowed.length || allowed.includes(e.def.id));
  const live = filters.filter((f) => FILTER_BY_ID[f.id] && !isEmptyValue(FILTER_BY_ID[f.id], f.value));
  const setFilter = (id, value) => setFilters((cur) => {
    const def = FILTER_BY_ID[id];
    if (!def) return cur;
    const next = cur.filter((f) => f.id !== id);
    return value === undefined || isEmptyValue(def, value) ? next : [...next, { id, value, mode: cur.find((f) => f.id === id)?.mode || "mandatory" }];
  });
  const toggleMode = (id) => setFilters((cur) => cur.map((f) => (f.id === id ? { ...f, mode: f.mode === "mandatory" ? "preferred" : "mandatory" } : f)));
  const labels = { options, currency: catalog.currency || "" };
  const quickDefs = quick.map((id) => FILTER_BY_ID[id]).filter((d) => d && (!allowed.length || allowed.includes(d.id)));
  const activeCount = live.length + advCount(adv);
  const clear = () => { setFilters([]); setAdv(emptyAdv()); setText(""); setStrict(true); setSort(""); onClear?.(); };

  return (
    <div className="space-y-2">
      <div className="relative">
        <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-faint" aria-hidden />
        <input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder={placeholder} aria-label="Search creators" maxLength={120}
          className="h-10 w-full rounded-xl border border-line bg-white pl-9 pr-9 text-sm outline-none focus:border-accent focus:shadow-[0_0_0_3px_var(--color-accent-soft)]" />
        {text && <button type="button" onClick={() => setText("")} aria-label="Clear search" className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-faint hover:text-ink"><X size={15} /></button>}
      </div>
      <div className="fw-snap -mx-1 flex items-center gap-2 overflow-x-auto px-1 pb-1">
        <button type="button" onClick={() => setPanel(true)} className="press inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg border border-ink bg-ink px-3 text-[13px] font-medium text-white">
          <SlidersHorizontal size={14} />All filters{activeCount ? ` (${activeCount})` : ""}
        </button>
        {quickDefs.map((d) => {
          const cur = filters.find((f) => f.id === d.id);
          return (
            <Popover key={d.id} label={d.label} active={!!cur} summary={cur ? filterLabel(cur, { ...labels, short: true }) : ""}>
              <p className="mb-2 text-[13px] font-medium">{d.label}</p>
              <FilterEditor def={d} value={cur?.value} onChange={(v) => setFilter(d.id, v)} options={optionsFor(d, options)} limits={catalog.limits} currency={catalog.currency} />
            </Popover>
          );
        })}
      </div>
      {live.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          {live.map((f) => (
            <span key={f.id} className={cn("inline-flex items-center gap-1 rounded-full border py-0.5 pl-2.5 pr-1 text-xs", f.mode === "preferred" ? "border-dashed border-accent/60 text-accent" : "border-line bg-white text-ink")}>
              <button type="button" onClick={() => toggleMode(f.id)} title="Must or nice to have" className="max-w-56 truncate">{filterLabel(f, labels)}{f.mode === "preferred" ? " (nice to have)" : ""}</button>
              <button type="button" onClick={() => setFilter(f.id, undefined)} aria-label={`Remove ${filterLabel(f, labels)}`} className="rounded-full p-0.5 text-faint hover:bg-soft hover:text-ink"><X size={12} /></button>
            </span>
          ))}
          <button type="button" onClick={clear} className="px-1 text-xs font-medium text-muted hover:text-ink">Clear all</button>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3 text-xs text-muted">
        <span aria-live="polite">{total} creator{total === 1 ? "" : "s"}</span>
        <label className="flex items-center gap-1.5" title="Flexible also shows creators that miss one filter or do not share that data">
          <input type="checkbox" className="accent-[#0f6b5c]" checked={!strict} onChange={(e) => setStrict(!e.target.checked)} />Flexible
        </label>
        {(catalog.sorts || []).length > 0 && (
          <label className="ml-auto flex items-center gap-1.5">Sort
            <select value={sort || (catalog.sorts.find((s) => s.is_default) || catalog.sorts[0]).key} onChange={(e) => setSort(e.target.value)} className="h-8 rounded-lg border border-line bg-white px-2 text-xs text-ink">
              {catalog.sorts.filter((s) => s.allowed !== false).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
            </select>
          </label>
        )}
      </div>
      <FiltersPanel open={panel} onClose={() => setPanel(false)} entries={entries} filters={live} setFilter={setFilter} toggleMode={toggleMode}
        search={{ options, limits: catalog.limits, currency: catalog.currency, can }} count={total} pending={pending}
        adv={adv} setAdv={setAdv} onClear={clear} />
    </div>
  );
}
