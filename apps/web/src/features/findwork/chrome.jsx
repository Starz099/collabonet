// Find Work page chrome: the pinned header (search, tabs, quick filters, applied chips, progress bar) and the rails.
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { LayoutGroup, motion, useReducedMotion } from "motion/react";
import { Bell, BellRing, Copy, History, Search, SlidersHorizontal, Trash2, X } from "lucide-react";
import { cn } from "../../lib/cn.js";
import { FilterEditor, Pill, Popover } from "../../components/discover/FilterControls.jsx";
import { FMT, money } from "./format.js";
import { QUICK, STATUS_LABEL, chipLabel, filtersFor } from "./model.js";

const TAB_LABEL = { briefs: "Briefs", events: "Events", saved: "Saved", applied: "My applications" };

export function Tabs({ tab, counts, onChange }) {
  const reduce = useReducedMotion();
  return (
    <LayoutGroup id="fw-tabs">
      <div role="tablist" aria-label="Find Work" className="fw-snap flex gap-1 overflow-x-auto rounded-xl bg-soft p-1">
        {Object.entries(TAB_LABEL).map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => onChange(key)}
            className={cn("relative flex h-9 shrink-0 items-center gap-1.5 rounded-lg px-3 text-[13px] font-medium transition-colors duration-150", tab === key ? "text-ink" : "text-muted hover:text-ink")}>
            {tab === key && <motion.span layoutId="fw-tab" transition={reduce ? { duration: 0 } : { duration: 0.2, ease: "easeOut" }} className="absolute inset-0 rounded-lg bg-white shadow-sm" />}
            <span className="relative">{label}</span>
            <span className="relative min-w-[3ch] text-[11px] tabular-nums text-faint">{counts?.[key] ?? ""}</span>
          </button>
        ))}
      </div>
    </LayoutGroup>
  );
}

export function SearchBox({ value, onChange, kind, recent, onPickRecent, onClearRecent }) {
  const [focus, setFocus] = useState(false);
  const showRecent = focus && !value && recent?.length > 0;
  return (
    <div className="relative">
      <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-faint" aria-hidden />
      <input type="search" value={value} onChange={(e) => onChange(e.target.value)} onFocus={() => setFocus(true)} onBlur={() => setTimeout(() => setFocus(false), 150)}
        placeholder={kind === "events" ? "Search events, brands, cities, genres" : "Search briefs, brands, genres"} aria-label="Search Find Work" maxLength={120}
        className="h-11 w-full rounded-xl border border-line bg-white pl-9 pr-9 text-sm outline-none transition-shadow focus:border-accent focus:shadow-[0_0_0_3px_var(--color-accent-soft)]" />
      {value && <button type="button" onClick={() => onChange("")} aria-label="Clear search" className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-faint hover:text-ink"><X size={15} /></button>}
      {showRecent && (
        <div className="absolute inset-x-0 top-full z-30 mt-1 overflow-hidden rounded-xl border border-line bg-white shadow-lg" role="listbox" aria-label="Recent searches">
          <div className="flex items-center justify-between px-3 pt-2 text-[11px] font-medium uppercase tracking-wide text-faint"><span>Recent</span>
            <button type="button" onMouseDown={(e) => e.preventDefault()} onClick={onClearRecent} className="normal-case text-muted hover:text-ink">Clear</button></div>
          {recent.slice(0, 8).map((r) => (
            <button key={r.id} type="button" role="option" aria-selected="false" onMouseDown={(e) => e.preventDefault()} onClick={() => onPickRecent(r)}
              className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-soft"><History size={14} className="text-faint" />{r.q || "Filters only"}<span className="ml-auto text-[11px] text-faint">{r.kind}</span></button>
          ))}
        </div>
      )}
    </div>
  );
}

// One horizontally scrolling row of quick filters (snaps per pill), plus "All filters (n)".
export function QuickFilters({ kind, chips, setChip, options, onAll, activeCount }) {
  const defs = filtersFor(kind).filter((d) => QUICK[kind].includes(d.id));
  const ctx = { options, money: (n) => money(n, "INR"), kind };
  return (
    <div className="fw-snap -mx-1 flex items-center gap-2 overflow-x-auto px-1 pb-1">
      <button type="button" onClick={onAll} className="press inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg border border-ink bg-ink px-3 text-[13px] font-medium text-white">
        <SlidersHorizontal size={14} />All filters{activeCount ? ` (${activeCount})` : ""}
      </button>
      {defs.map((d) => {
        const cur = chips.find((c) => c.id === d.id);
        if (d.kind === "toggle") {
          return <span key={d.id} className="shrink-0"><Pill on={!!cur} onClick={() => setChip(d.id, cur ? undefined : true)}>{d.label}</Pill></span>;
        }
        return (
          <Popover key={d.id} label={d.label} active={!!cur} summary={cur ? chipLabel(cur, ctx).replace(`${d.label}: `, "") : ""}>
            <p className="mb-2 text-[13px] font-medium">{d.label}</p>
            <FilterEditor def={d} value={cur?.value} onChange={(v) => setChip(d.id, v)} options={options[d.options || d.id] || []} />
          </Popover>
        );
      })}
    </div>
  );
}

export function AppliedChips({ chips, ctx, onRemove, onClear, onToggleMode }) {
  if (!chips.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5 pt-1">
      {chips.map((c) => (
        <span key={c.id} className={cn("inline-flex items-center gap-1 rounded-full border py-0.5 pl-2.5 pr-1 text-xs", c.mode === "preferred" ? "border-dashed border-accent/60 text-accent" : "border-line bg-white text-ink")}>
          <button type="button" onClick={() => onToggleMode(c.id)} title="Must or nice to have" className="max-w-56 truncate">{chipLabel(c, ctx)}{c.mode === "preferred" ? " (nice to have)" : ""}</button>
          <button type="button" onClick={() => onRemove(c.id)} aria-label={`Remove ${chipLabel(c, ctx)}`} className="rounded-full p-0.5 text-faint hover:bg-soft hover:text-ink"><X size={12} /></button>
        </span>
      ))}
      <button type="button" onClick={onClear} className="px-1 text-xs font-medium text-muted hover:text-ink">Clear all</button>
    </div>
  );
}

// Collapse the tabs and filters on scroll down, bring them back on scroll up. The search stays pinned.
export function useHideOnScroll(scroller) {
  const [hidden, setHidden] = useState(false);
  const last = useRef(0);
  useEffect(() => {
    const el = scroller.current;
    if (!el) return undefined;
    let frame = 0;
    const onScroll = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const y = el.scrollTop;
        if (Math.abs(y - last.current) < 8) return;
        setHidden(y > last.current && y > 160);
        last.current = y;
      });
    };
    el.addEventListener("scroll", onScroll, { passive: true });
    return () => { el.removeEventListener("scroll", onScroll); cancelAnimationFrame(frame); };
  }, [scroller]);
  return hidden;
}

// ---------------------------------------------------------------- left rail
export function LeftRail({ genres = [], myGenres, onMyGenres, pickedGenres, onGenre, searches, alerts, onOpenSearch, onDeleteSearch, onDuplicateSearch, onAlerts, pipeline, onTab }) {
  const alertOf = (id) => alerts?.find((a) => a.id === id);
  return (
    <div className="space-y-5">
      <section aria-label="Genres" className="min-h-[22rem] rounded-2xl border border-line bg-white p-4">
        <h2 className="mb-2 text-[13px] font-semibold">Genres</h2>
        <label className="mb-2 flex items-center justify-between gap-2 text-[13px]"><span>My genres</span>
          <input type="checkbox" className="size-4 accent-[#0f6b5c]" checked={myGenres} onChange={(e) => onMyGenres(e.target.checked)} /></label>
        <ul className="space-y-0.5">
          {genres.slice(0, 10).map((g) => (
            <li key={g.value}><button type="button" onClick={() => onGenre(g.value)} aria-pressed={pickedGenres.includes(g.value)}
              className={cn("flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left text-[13px] hover:bg-soft", pickedGenres.includes(g.value) && "bg-accent-soft font-medium text-accent")}>
              <span className="truncate">{g.label}</span><span className="text-[11px] text-faint">{g.count}</span></button></li>
          ))}
        </ul>
      </section>
      <section aria-label="Saved searches" className="min-h-[7.5rem] rounded-2xl border border-line bg-white p-4">
        <h2 className="mb-2 text-[13px] font-semibold">Saved searches</h2>
        {!searches?.length ? <p className="text-xs text-muted">Save a search from the end of the feed to come back to it.</p> : (
          <ul className="space-y-1">
            {searches.map((s) => {
              const a = alertOf(s.id);
              return (
                <li key={s.id} className="group flex items-center gap-1">
                  <button type="button" onClick={() => onOpenSearch(s)} className="min-w-0 flex-1 truncate rounded-lg px-2 py-1.5 text-left text-[13px] hover:bg-soft">
                    {s.name}{a?.new_count > 0 && <span className="ml-1.5 rounded-full bg-accent px-1.5 text-[10px] font-semibold text-white">{a.new_count} new</span>}
                  </button>
                  <button type="button" aria-label={s.alerts_enabled ? `Turn off alerts for ${s.name}` : `Alert me for ${s.name}`} aria-pressed={s.alerts_enabled} onClick={() => onAlerts(s)} className="rounded-md p-1 text-faint hover:text-ink">{s.alerts_enabled ? <BellRing size={13} /> : <Bell size={13} />}</button>
                  <button type="button" aria-label={`Duplicate ${s.name}`} onClick={() => onDuplicateSearch(s)} className="rounded-md p-1 text-faint hover:text-ink"><Copy size={13} /></button>
                  <button type="button" aria-label={`Delete ${s.name}`} onClick={() => onDeleteSearch(s)} className="rounded-md p-1 text-faint hover:text-bad"><Trash2 size={13} /></button>
                </li>
              );
            })}
          </ul>
        )}
      </section>
      <section aria-label="My pipeline" className="rounded-2xl border border-line bg-white p-4">
        <h2 className="mb-2 text-[13px] font-semibold">My pipeline</h2>
        <div className="grid grid-cols-3 gap-2 text-center">
          {[["Saved", pipeline.saved, "saved"], ["Applied", pipeline.applied, "applied"], ["Shortlisted", pipeline.shortlisted, "applied"]].map(([label, n, tab]) => (
            <button key={label} type="button" onClick={() => onTab(tab)} className="rounded-xl bg-soft px-1 py-2 hover:bg-line/60">
              <dd className="text-lg font-semibold">{n ?? "–"}</dd><dt className="text-[11px] text-muted">{label}</dt>
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}

// ---------------------------------------------------------------- right rail
export function RightRail({ closing, boosts, events, onOpen }) {
  return (
    <div className="space-y-5">
      <section aria-label="Closing soon" className="rounded-2xl border border-line bg-white p-4">
        <h2 className="mb-2 text-[13px] font-semibold">Closing soon</h2>
        <ul className="min-h-[132px] space-y-2">
          {closing == null ? [0, 1, 2].map((i) => <li key={i} className="fw-shimmer h-10 rounded-lg" />) : closing.length === 0
            ? <li className="text-xs text-muted">Nothing closes soon.</li>
            : closing.map((b) => {
              const d = FMT.countdown(b.deadline);
              return (
                <li key={b.id}><button type="button" onClick={() => onOpen(b)} className="w-full rounded-lg px-2 py-1.5 text-left hover:bg-soft">
                  <p className="line-clamp-1 text-[13px] font-medium">{b.title}</p>
                  <p className={cn("text-[11px]", d.urgent ? "text-bad" : "text-muted")}>{d.text} · {money(b.pay_per_creator, b.currency)}</p>
                </button></li>
              );
            })}
        </ul>
      </section>
      {boosts.length > 0 && (
        <section aria-label="Profile boosts" className="rounded-2xl border border-line bg-white p-4">
          <h2 className="mb-2 text-[13px] font-semibold">Profile boosts</h2>
          <ul className="space-y-2">{boosts.map((b) => <li key={b.text}><Link to={b.to} className="block rounded-lg bg-accent-soft px-3 py-2 text-[13px] text-accent hover:bg-accent-soft/70">{b.text} →</Link></li>)}</ul>
        </section>
      )}
      <section aria-label="Events this week" className="rounded-2xl border border-line bg-white p-4">
        <h2 className="mb-2 text-[13px] font-semibold">Events this week</h2>
        <ul className="min-h-[88px] space-y-2">
          {events == null ? [0, 1].map((i) => <li key={i} className="fw-shimmer h-10 rounded-lg" />) : events.length === 0
            ? <li className="text-xs text-muted">No events this week.</li>
            : events.map((e) => (
              <li key={e.id}><button type="button" onClick={() => onOpen(e)} className="w-full rounded-lg px-2 py-1.5 text-left hover:bg-soft">
                <p className="line-clamp-1 text-[13px] font-medium">{e.title}</p>
                <p className="text-[11px] text-muted">{new Date(e.starts_at).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" })} · {e.is_online ? "Online" : e.city}{e.my_status ? ` · ${STATUS_LABEL[e.my_status]}` : ""}</p>
              </button></li>
            ))}
        </ul>
      </section>
    </div>
  );
}
