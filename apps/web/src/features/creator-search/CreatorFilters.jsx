// The Discover filter bar, reused by creator Network and agency Find Creators: search, quick filters, applied chips,
// sort, and the full FiltersPanel (grouped filters, Must / Nice to have, Advanced AND/OR, live count).
// `compact` puts search, filters, Flexible and Sort on one row (Network keeps it pinned while the list scrolls).
import { useState } from "react";
import { Select } from "../../components/ui.jsx";
import { Search, SlidersHorizontal, X } from "lucide-react";
import { FILTER_BY_ID, advCount, emptyAdv, entriesFor, filterLabel, isEmptyValue, optionsFor } from "../../lib/discover.js";
import { FilterEditor, Popover } from "../../components/discover/FilterControls.jsx";
import FiltersPanel from "../../components/discover/FiltersPanel.jsx";
import { cn } from "../../lib/cn.js";

const QUICK = ["genre", "platform", "city", "followers"];

export default function CreatorFilters({
  catalog, filters, setFilters, text, setText, strict, setStrict, adv, setAdv, sort, setSort,
  total = 0, pending = false, placeholder = "Search creators", quick = QUICK, onClear, onSubmitText, compact = false,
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

  const searchBox = (
    <div className={cn("relative", compact && "min-w-[200px] flex-1")}>
      <Search size={18} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-on-surface-variant" aria-hidden />
      <input type="search" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && onSubmitText?.()} placeholder={placeholder} aria-label="Search creators" maxLength={120}
        className={cn("type-body-md w-full [&::-webkit-search-cancel-button]:appearance-none rounded-full border border-card-border bg-surface-container-lowest pl-10 pr-10 text-on-surface outline-none transition-colors duration-state-change placeholder:text-on-surface-variant focus:border-primary focus:ring-2 focus:ring-primary/10", compact ? "h-10" : "h-11")} />
      {text && <button type="button" onClick={() => setText("")} aria-label="Clear search" className="absolute right-3 top-1/2 grid size-6 -translate-y-1/2 place-items-center rounded-full text-on-surface-variant hover:bg-surface-container-low"><X size={15} /></button>}
    </div>
  );
  const allBtn = (
    <button type="button" onClick={() => setPanel(true)} className="type-label-sm press inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full border border-primary bg-primary px-3 text-on-primary">
      <SlidersHorizontal size={14} />All filters{activeCount ? ` (${activeCount})` : ""}
    </button>
  );
  const pills = quickDefs.map((d) => {
    const cur = filters.find((f) => f.id === d.id);
    return (
      <Popover key={d.id} label={d.label} active={!!cur} summary={cur ? filterLabel(cur, { ...labels, short: true }) : ""}>
        <p className="mb-2 text-[13px] font-medium">{d.label}</p>
        <FilterEditor def={d} value={cur?.value} onChange={(v) => setFilter(d.id, v)} options={optionsFor(d, options)} limits={catalog.limits} currency={catalog.currency} />
      </Popover>
    );
  });
  const flexible = (
    <label className="type-body-sm flex shrink-0 items-center gap-1.5 text-on-surface-variant" title="Flexible also shows creators that miss one filter or do not share that data">
      <input type="checkbox" className="size-4 accent-ink" checked={!strict} onChange={(e) => setStrict(!e.target.checked)} />Flexible
    </label>
  );
  const sortSelect = (catalog.sorts || []).length > 0 && (
    <label className="type-body-sm flex shrink-0 items-center gap-1.5 text-on-surface-variant">Sort
      <Select value={sort || (catalog.sorts.find((s) => s.is_default) || catalog.sorts[0]).key} onChange={(e) => setSort(e.target.value)}
        className="type-label-sm h-8 rounded-full border border-card-border bg-surface-container-lowest px-3 text-on-surface outline-none hover:bg-surface-container-low focus:border-primary">
        {catalog.sorts.filter((s) => s.allowed !== false).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
      </Select>
    </label>
  );
  const chips = live.length > 0 && (
    <div className="flex flex-wrap items-center gap-1.5">
      {live.map((f) => (
        <span key={f.id} className={cn("type-label-sm inline-flex items-center gap-1 rounded-full border py-0.5 pl-2.5 pr-1", f.mode === "preferred" ? "border-dashed border-primary/50 text-on-surface" : "border-primary bg-primary text-on-primary")}>
          <button type="button" onClick={() => toggleMode(f.id)} title="Must or nice to have" className="max-w-56 truncate">{filterLabel(f, labels)}{f.mode === "preferred" ? " (nice to have)" : ""}</button>
          <button type="button" onClick={() => setFilter(f.id, undefined)} aria-label={`Remove ${filterLabel(f, labels)}`} className="rounded-full p-0.5 opacity-70 hover:opacity-100"><X size={12} /></button>
        </span>
      ))}
      <button type="button" onClick={clear} className="type-label-sm px-1 text-on-surface-variant hover:text-on-surface">Clear all</button>
    </div>
  );
  const panelEl = (
    <FiltersPanel open={panel} onClose={() => setPanel(false)} entries={entries} filters={live} setFilter={setFilter} toggleMode={toggleMode}
      search={{ options, limits: catalog.limits, currency: catalog.currency, can }} count={total} pending={pending}
      adv={adv} setAdv={setAdv} onClear={clear} />
  );

  if (compact) {
    return (
      <div className="space-y-gutter-sm">
        <div className="flex flex-wrap items-center gap-x-gutter-sm gap-y-gutter-sm">
          {searchBox}
          {allBtn}
          <div className="fw-snap -mx-1 flex min-w-0 items-center gap-2 overflow-x-auto px-1 py-0.5">{pills}</div>
          <span className="sr-only" aria-live="polite">{total} creator{total === 1 ? "" : "s"}</span>
          {flexible}
          {sortSelect}
        </div>
        {chips}
        {panelEl}
      </div>
    );
  }

  return (
    <div className="space-y-gutter-md">
      {searchBox}
      <div className="fw-snap -mx-1 flex items-center gap-2 overflow-x-auto px-1 pb-1">{allBtn}{pills}</div>
      {chips}
      <div className="type-body-sm flex flex-wrap items-center gap-3 text-on-surface-variant">
        <span className="type-label-md tabular-nums text-on-surface" aria-live="polite">{total} creator{total === 1 ? "" : "s"}</span>
        {flexible}
        {sortSelect && <span className="ml-auto">{sortSelect}</span>}
      </div>
      {panelEl}
    </div>
  );
}
