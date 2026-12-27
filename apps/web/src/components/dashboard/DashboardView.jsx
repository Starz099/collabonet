// The one dashboard layout shared by brand, agency and creator homes (reference: Stitch "Collabonet Dashboard").
// Pages pass plain data built from API responses; this file never fetches or invents numbers.
// A "detail" is { title, load: () => rows | Promise<rows>, to, empty }; rows are { id, title, meta[], note, chip, to }.
// Every section is optional: leave it null and it is not shown.
import { createContext, useContext, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ArrowUpRight, CalendarDays, Clock3, Lock, MapPin, TrendingUp, Wallet } from "lucide-react";
import { Avatar, Modal } from "../ui.jsx";
import { ShellTitle } from "../ShellTitle.jsx";
import { ErrorState, Skeleton } from "../../features/team/common.jsx";
import { safeLink } from "../../features/company/api.js";
import { cn } from "../../lib/cn.js";

const CARD = "rounded-xl border border-card-border bg-surface-container-lowest";
const INSET = "rounded-lg border border-card-border bg-surface-container-low";
const FOCUS = "outline-none focus-visible:ring-2 focus-visible:ring-primary";
const PILL = "type-label-sm shrink-0 rounded-full px-2 py-0.5 tabular-nums";
const TONES = { lime: "bg-accent-lime text-on-accent-lime", info: "bg-info-container text-on-info-container", hero: "bg-periwinkle-container text-on-periwinkle-container", bad: "bg-unread-container text-on-unread-container", muted: "border border-card-border bg-surface-container-low text-on-surface-variant" };
const FILLS = ["bg-primary", "bg-accent-lime", "bg-periwinkle-container", "bg-info-container", "bg-unread-container"];
const STATUS_TONE = { active: "lime", negotiating: "info", disputed: "bad", pending_funding: "hero", signing: "hero" };
export const words = (s = "") => String(s).replaceAll("_", " ");
const capital = (s = "") => { const w = words(s); return w.charAt(0).toUpperCase() + w.slice(1); };

// Which routes this person may open. A link the role cannot open is never rendered.
const Allow = createContext(() => true);
function useLink() {
  const allow = useContext(Allow);
  return (to) => {
    if (typeof to !== "string") return null;
    const [path, query] = to.split("?");
    return safeLink(path) && allow(path) ? (query ? `${path}?${query}` : path) : null;
  };
}

// Hover or keyboard-focus card with a short explanation of the thing under the pointer.
function Tip({ text, children, className, side = "bottom", align = "right" }) {
  if (!text) return children;
  return (
    <span className={cn("group/tip relative inline-flex", className)}>
      {children}
      <span role="tooltip" className={cn("type-label-sm pointer-events-none absolute z-30 hidden w-max whitespace-nowrap rounded-full bg-primary px-2.5 py-1 text-left font-normal normal-case text-on-primary shadow-card-hover group-focus-within/tip:block group-hover/tip:block", align === "left" ? "left-0" : "right-0", side === "top" ? "bottom-full mb-1" : "top-full mt-1")}>{text}</span>
    </span>
  );
}

// A link when there is a route, otherwise a button that opens the detail dialog.
function Act({ to, detail, onOpen, className, children, title: _title, ...p }) {
  const link = useLink()(to);
  if (link) return <Link to={link} className={cn(FOCUS, className)} {...p}>{children}</Link>;
  if (!detail) return <div className={className}>{children}</div>;
  return <button type="button" onClick={() => onOpen(detail)} aria-haspopup="dialog" className={cn(FOCUS, "text-left", className)} {...p}>{children}</button>;
}

function BranchPills({ branches, value, onChange }) {
  return (
    <div role="group" aria-label="Branch view" className="flex flex-wrap gap-gutter-xs">
      {branches.map((b) => (
        <button key={b} type="button" aria-pressed={value === b} onClick={() => onChange(b)} title={`Show ${b}`}
          className={cn("type-label-md press rounded-full border px-gutter-md py-1.5 transition-colors", FOCUS, value === b ? "border-primary bg-primary text-on-primary" : "border-card-border bg-surface-container-lowest text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface")}>{b}</button>
      ))}
    </div>
  );
}

function Tracker({ t }) {
  const cells = Math.max(1, Math.min(t.total || 25, 25));
  const scale = (n) => Math.min(cells, Math.round(((n || 0) / Math.max(t.total || cells, 1)) * cells));
  const dark = scale(t.used);
  return (
    <Act to={t.to} data-testid="event-tracker" aria-label={`${t.date}: ${t.used} of ${t.total} spots filled`} className={cn(CARD, "trk flex w-44 shrink-0 flex-col justify-start gap-gutter-sm self-start p-gutter-sm transition-[color,background-color,border-color,translate,box-shadow] duration-300 ease-[cubic-bezier(.34,1.56,.64,1)] hover:-translate-y-1 hover:border-[#C9F236] hover:bg-[#C9F236] hover:shadow-card-hover @min-[520px]:self-stretch")}>
      <span className="flex items-center justify-between gap-gutter-xs">
        <span className="type-label-lg flex items-center gap-1.5 text-on-surface"><CalendarDays size={14} />{t.date}</span>
        <span className="type-label-sm tabular-nums text-on-surface-variant">{t.used} / {t.total}</span>
      </span>
      <span className="grid grid-cols-5 gap-1" role="img" aria-label={`${t.used} of ${t.total} spots filled`}>
        {Array.from({ length: cells }, (_, i) => <span key={i} style={{ "--i": i }} className={cn("h-2 rounded-sm", i < dark ? "bg-primary" : "border border-card-border bg-surface-container-low")} />)}
      </span>
    </Act>
  );
}

function Spotlight({ s, onOpen }) {
  const link = useLink();
  return (
    <article data-testid="spotlight" data-tilt className="relative flex flex-col gap-gutter-sm rounded-xl border border-card-border bg-periwinkle-container p-gutter-md text-on-periwinkle-container">
      <div className="flex flex-col items-stretch justify-between gap-gutter-md @min-[520px]:flex-row">
        <div className="flex min-w-0 flex-1 flex-col gap-gutter-xs">
          <div className="flex flex-wrap items-center gap-gutter-xs">
            <span className={cn(PILL, TONES.lime, "inline-flex items-center gap-1.5")}><span className="size-1.5 rounded-full bg-on-accent-lime" />{s.kicker}</span>
            {(s.chips || []).filter(Boolean).map((c) => <span key={c} className={cn(PILL, "bg-surface-container-lowest text-on-surface")}>{c}</span>)}
          </div>
          <h2 className="type-headline-lg text-balance">{s.title}</h2>
          {s.description && <p className="type-body-md line-clamp-2 text-on-surface-variant">{s.description}</p>}
          <div className="type-body-sm flex flex-wrap gap-x-gutter-md gap-y-1 text-on-surface-variant">
            {s.place && <span className="inline-flex items-center gap-1"><MapPin size={14} />{s.place}</span>}
            {s.time && <span className="inline-flex items-center gap-1"><Clock3 size={14} />{s.time}</span>}
          </div>
        </div>
        {s.tracker && <Tracker t={s.tracker} />}
      </div>
      <footer className="flex flex-wrap items-center justify-between gap-gutter-sm border-t border-card-border pt-gutter-sm">
        <div className="flex items-center gap-gutter-sm">
          {s.people?.length > 0 && (
            <div className="flex -space-x-2">
              {s.people.slice(0, 4).map((n, i) => <Tip key={`${n}-${i}`} text={n}><span tabIndex={0} aria-label={n} className={cn("rounded-full", FOCUS)}><Avatar name={n} size={28} className="border-2 border-periwinkle-container" /></span></Tip>)}
            </div>
          )}
          {s.moreLabel && <Act detail={s.peopleDetail} onOpen={onOpen} className={cn(PILL, "bg-surface-container-lowest text-on-surface hover:bg-surface-container-low")}>{s.moreLabel}</Act>}
        </div>
        {s.action && (s.action.detail || link(s.action.to)) && (
          <Act to={s.action.to} detail={s.action.detail} onOpen={onOpen} className="press type-label-lg inline-flex w-full items-center justify-center gap-1.5 rounded-full bg-primary px-gutter-lg py-2 text-on-primary hover:bg-primary-container @min-[520px]:w-44">
            {s.action.label}<ArrowUpRight size={15} />
          </Act>
        )}
      </footer>
    </article>
  );
}

function Bars({ viz, readout, setReadout }) {
  const max = Math.max(1, ...viz.items.map((b) => b.value));
  return (
    <div className="relative z-10 flex h-9 shrink-0 items-end gap-1" role="group" aria-label={viz.label} onMouseLeave={() => setReadout(null)}>
      {viz.items.map((b, i) => (
        <button key={b.key} type="button" aria-label={b.info} title={b.info} aria-pressed={readout === b.info}
          onMouseEnter={() => setReadout(b.info)} onFocus={() => setReadout(b.info)} onClick={() => setReadout(b.info)}
          style={{ height: 10 + Math.round((b.value / max) * 26), animationDelay: `${i * 45}ms` }}
          className={cn("bar-grow w-2.5 rounded-t-sm transition-[height,background-color] duration-500 ease-out hover:bg-primary", FOCUS, !b.value ? "bg-surface-container" : b.value === max ? "bg-accent-lime" : i % 2 ? "bg-primary" : "bg-periwinkle-container")} />
      ))}
    </div>
  );
}

function Segments({ viz, setReadout }) {
  return (
    <div className="relative z-10 flex h-2 w-full gap-0.5 overflow-hidden rounded-full bg-surface-container transition-colors hover:bg-primary" role="group" aria-label={viz.label} onMouseLeave={() => setReadout(null)}>
      {viz.items.filter((s) => s.value > 0).map((s, i) => (
        <button key={s.key} type="button" aria-label={s.info} title={s.info} style={{ flexGrow: s.value }}
          onMouseEnter={() => setReadout(s.info)} onFocus={() => setReadout(s.info)} onClick={() => setReadout(s.info)}
          className={cn("h-full basis-0 transition-[flex-grow,background-color] duration-500 hover:!bg-primary", FOCUS, FILLS[i % FILLS.length])} />
      ))}
    </div>
  );
}

const Stack = ({ viz }) => (
  <Tip side="top">
    <span className="relative z-10 block h-10 w-[68px] shrink-0" tabIndex={0} aria-label={viz.info}>
      <span className="absolute left-0 top-2 h-7 w-10 -rotate-12 rounded-md border border-card-border bg-periwinkle-container" />
      <span className="absolute left-2.5 top-1.5 h-7 w-10 -rotate-6 rounded-md border border-primary bg-accent-lime" />
      <span className="type-label-sm absolute left-5 top-1 flex h-7 w-12 items-center justify-center gap-0.5 rounded-md bg-primary tabular-nums text-on-primary"><Lock size={11} className="text-accent-lime" />{viz.text}</span>
    </span>
  </Tip>
);

function Widget({ w, onOpen }) {
  const [readout, setReadout] = useState(null);
  const Icon = w.icon;
  const wide = w.viz?.type === "segments";
  return (
    <article data-testid={`widget-${w.key}`} data-tilt className={cn(CARD, "relative flex h-full flex-col justify-between gap-gutter-xs p-gutter-sm transition-colors hover:border-[#C9F236] hover:bg-[#C9F236]")}>
      {/* Covers the card; the chart buttons sit above it. */}
      <button type="button" aria-haspopup="dialog" aria-label={`${w.label}: ${w.value}. Show details`} onClick={() => onOpen(w.detail)} className={cn("absolute inset-0 rounded-xl", FOCUS)} />
      <header className="flex items-center justify-between gap-gutter-xs">
        <p className="type-label-lg flex min-w-0 items-center gap-1.5 font-normal text-on-surface"><span className="grid size-6 shrink-0 place-items-center rounded-md bg-surface-container-low"><Icon size={14} /></span>{w.label}</p>
        {w.badge && <span className={cn(PILL, TONES[w.badge.tone || "lime"])}>{w.badge.text}</span>}
      </header>
      <div className={cn("flex justify-between gap-gutter-sm", wide ? "items-baseline" : "items-end")}>
        <div className="min-w-0">
          <p className="type-headline-md font-normal tabular-nums text-on-surface" data-testid={`value-${w.key}`}>{w.value}</p>
          {!wide && <p className="type-body-sm truncate text-on-surface-variant" data-testid={`readout-${w.key}`}>{readout || w.caption}</p>}
        </div>
        {wide && <p className="type-body-sm truncate text-on-surface-variant" data-testid={`readout-${w.key}`}>{readout || w.caption}</p>}
        {w.viz?.type === "bars" && <Bars viz={w.viz} readout={readout} setReadout={setReadout} />}
        {w.viz?.type === "stack" && <Stack viz={w.viz} />}
      </div>
      {wide && (
        <>
          <Segments viz={w.viz} setReadout={setReadout} />
          <p className="type-label-sm flex justify-between gap-gutter-xs font-normal text-on-surface-variant"><span>{w.viz.left}</span><span>{w.viz.right}</span></p>
        </>
      )}
    </article>
  );
}

const Section = ({ title, badge, action, sub, children, className, testId }) => (
  <section data-testid={testId} data-tilt className={cn(CARD, "flex flex-col gap-gutter-sm p-gutter-md", className)}>
    <header className="flex items-start justify-between gap-gutter-sm">
      <div className="min-w-0">
        <h2 className="type-title-lg flex items-center gap-gutter-sm text-on-surface">{title}{badge && <span className={cn(PILL, TONES.muted)}>{badge}</span>}</h2>
        {sub && <p className="type-body-sm text-on-surface-variant">{sub}</p>}
      </div>
      {action}
    </header>
    {children}
  </section>
);
const SECTION_LINK = "type-label-md shrink-0 rounded text-on-surface-variant hover:text-on-surface";

function Actions({ a, onOpen }) {
  const [lead, ...rest] = a.items;
  const cta = (i, primary) => (
    <Act to={i.to} detail={i.detail} onOpen={onOpen} aria-label={`${i.cta}: ${i.label}, ${i.sub || ""}`}
      className={cn("press type-label-md shrink-0 rounded-full px-gutter-md py-1.5", primary ? "bg-primary text-on-primary hover:bg-primary-container" : "border border-card-border bg-surface-container-lowest text-on-surface hover:bg-surface-container-low")}>{i.cta}</Act>
  );
  return (
    <Section testId="needs-action" title={a.title || "Needs your action"} badge={`${a.items.length} item${a.items.length === 1 ? "" : "s"}`}
      action={a.items.length > 0 && <Act detail={{ title: "Your action queue", to: a.to, load: () => a.items.map((i, n) => ({ id: n, title: i.label, meta: [i.sub], chip: i.cta, to: i.to })) }} onOpen={onOpen} className={SECTION_LINK}>View queue</Act>}>
      {!lead && <p className="type-body-md text-on-surface-variant">Nothing needs your action.</p>}
      {lead && (
        <div className="flex flex-wrap items-center justify-between gap-gutter-sm rounded-xl bg-accent-lime p-gutter-sm text-on-accent-lime">
          <Tip align="left"><span tabIndex={0} className={cn("min-w-0 rounded", FOCUS)}><span className="type-label-lg block">{lead.label}</span><span className="type-body-sm block opacity-80">{lead.sub}</span></span></Tip>
          <span className="flex shrink-0 items-center gap-gutter-sm">
            {lead.names?.length > 0 && <span className="flex -space-x-2">{lead.names.slice(0, 3).map((n, i) => <Tip key={`${n}-${i}`} text={n}><Avatar name={n} size={28} className="border-2 border-accent-lime" /></Tip>)}</span>}
            {cta(lead, true)}
          </span>
        </div>
      )}
      {rest.length > 0 && (
        <div className="grid grid-cols-1 gap-gutter-xs @min-[520px]:grid-cols-2">
          {rest.slice(0, 6).map((i, n) => (
            <div key={`${i.label}-${n}`} className={cn(INSET, "flex items-center justify-between gap-gutter-sm p-gutter-sm transition-colors hover:border-primary/30")}>
              <span className="min-w-0"><span className="type-label-lg block truncate text-on-surface">{i.label}</span><span className="type-body-sm block truncate text-on-surface-variant">{i.sub}</span></span>
              {cta(i)}
            </div>
          ))}
        </div>
      )}
    </Section>
  );
}

function Deals({ d }) {
  const link = useLink();
  return (
    <Section testId="deals" className="grow" title={d.title} action={link(d.to) && <Link to={link(d.to)} className={cn(SECTION_LINK, FOCUS)}>{d.linkLabel || "All deals"}</Link>}>
      {d.items.length === 0 ? <p className="type-body-md text-on-surface-variant">{d.empty || "No deals in this view."}</p> : (
        <ul className="divide-y divide-card-border">
          {d.items.map((x) => (
            <li key={x.id}>
              <Act to={x.to} title={x.hint} className={cn("flex w-full flex-wrap items-center justify-between gap-gutter-sm -mx-2 rounded-lg px-2 py-1.5 hover:bg-surface-container-low")}>
                <span className="flex min-w-0 flex-1 basis-56 items-center gap-gutter-sm">
                  <Avatar name={x.name} size={32} />
                  <span className="min-w-0"><span className="type-title-md block truncate text-on-surface">{x.title}</span><span className="type-body-sm block truncate text-on-surface-variant">{x.sub}</span></span>
                </span>
                <span className="flex shrink-0 items-center gap-gutter-sm">
                  {x.money && <span className="type-body-sm tabular-nums text-on-surface-variant">{x.money}</span>}
                  <span className={cn(PILL, TONES[STATUS_TONE[x.status] || "muted"])}>{capital(x.status)}</span>
                </span>
              </Act>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function Pipeline({ p, onOpen }) {
  return (
    <Section testId="pipeline" title="Pipeline" action={<Act to={p.to} detail={p.detail} onOpen={onOpen} className={SECTION_LINK}>Open</Act>}>
      <ul className="divide-y divide-card-border">
        {p.rows.map((r) => (
          <li key={r.key}>
            <Act to={r.to} detail={r.detail} onOpen={onOpen} title={r.hint || `Open ${r.text}`} className="flex w-full items-center gap-gutter-sm -mx-2 rounded-lg px-2 py-1.5 hover:bg-surface-container-low">
              <span className="grid size-6 shrink-0 place-items-center rounded-full bg-periwinkle-container/60 text-on-periwinkle-container"><r.icon size={14} /></span>
              <span className="type-body-md text-on-surface"><span className="font-semibold tabular-nums">{r.count}</span> {r.text}</span>
            </Act>
          </li>
        ))}
      </ul>
      <Act to={p.to} detail={p.detail} onOpen={onOpen} title={p.hint || "View full pipeline"} className="flex w-full items-center justify-between rounded border-t border-card-border pt-gutter-xs text-on-surface hover:opacity-70">
        <span className="type-label-lg">View full pipeline</span><ArrowRight size={17} />
      </Act>
    </Section>
  );
}

function Finance({ f, onOpen }) {
  const total = f.segments.reduce((n, s) => n + s.value, 0);
  return (
    <Section testId="finance" title="Financial overview" sub={f.sub}
      action={<button type="button" aria-label="Show the money breakdown" title="Show the money breakdown" onClick={() => onOpen(f.detail)} className={cn(INSET, FOCUS, "grid size-8 shrink-0 place-items-center text-on-surface hover:bg-surface-container")}><Wallet size={15} /></button>}>
      <Act detail={f.detail} onOpen={onOpen} title={f.hint} className={cn(INSET, "flex w-full flex-col gap-gutter-sm p-gutter-sm hover:border-primary/30")}>
        <span className="flex items-end justify-between gap-gutter-sm">
          <span className="min-w-0"><span className="type-label-sm block uppercase text-on-surface-variant">{f.label}</span><span className="type-display-lg block tabular-nums text-on-surface" data-testid="finance-value">{f.value}</span></span>
          <span className="flex shrink-0 flex-col items-end gap-1">
            <span className={cn(PILL, TONES.lime, "inline-flex items-center gap-1")}><TrendingUp size={12} />{f.badge}</span>
            <span className="type-body-sm text-on-surface-variant">{f.scope}</span>
          </span>
        </span>
        <span className="flex h-2 w-full gap-0.5 overflow-hidden rounded-full bg-surface-container transition-colors hover:bg-primary">
          {total > 0 && f.segments.filter((s) => s.value > 0).map((s) => <span key={s.label} title={`${s.label}: ${s.text}`} style={{ flexGrow: s.value }} className={cn("h-full basis-0 transition-colors hover:!bg-primary", s.fill)} />)}
        </span>
        <span className="type-body-sm flex justify-between text-on-surface-variant"><span>{f.poolLabel}</span><span className="font-medium tabular-nums text-on-surface">{f.pool}</span></span>
      </Act>
      <div className="grid grid-cols-2 gap-gutter-xs">
        {f.cards.map((c) => (
          <Act key={c.label} detail={c.detail} onOpen={onOpen} title={c.hint} className={cn(INSET, "flex flex-col gap-1 p-gutter-sm hover:border-primary/30")}>
            <span className="type-label-sm flex items-center gap-1.5 text-on-surface-variant"><span className={cn("size-2 shrink-0 rounded-full border border-card-border", c.fill)} />{c.label}</span>
            <span className="type-title-lg tabular-nums text-on-surface">{c.value}</span>
            <span className="type-body-sm truncate text-on-surface-variant">{c.sub}</span>
          </Act>
        ))}
      </div>
    </Section>
  );
}

function Pending({ p, onOpen }) {
  return (
    <Section testId="pending" title="My pending actions" action={<span className={cn(PILL, TONES.muted)}>{p.open} open</span>}>
      {p.rows.length === 0 ? <p className="type-body-md text-on-surface-variant">Nothing is waiting for you.</p> : (
        <ul className="divide-y divide-card-border">
          {p.rows.map((r) => (
            <li key={r.key}>
              <Act to={r.to} detail={r.detail} onOpen={onOpen} className="flex w-full items-center justify-between gap-gutter-sm -mx-2 rounded-lg px-2 py-1.5 hover:bg-surface-container-low">
                <span className="type-body-md truncate text-on-surface">{r.label}</span>
                <span className={cn(PILL, TONES.muted)}>{r.pill}</span>
              </Act>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function Team({ t, onOpen }) {
  const link = useLink();
  return (
    <Section testId="team" className="grow" title={t.title || "Team"} action={link(t.to) && <Link to={link(t.to)} className={cn(SECTION_LINK, FOCUS)}>Open</Link>}>
      <div className="grid grid-cols-3 gap-gutter-xs">
        {t.tiles.map((x) => (
          <Act key={x.label} to={x.to} detail={x.detail} onOpen={onOpen} title={x.hint} aria-label={`${x.label}: ${x.value}`} className={cn(INSET, "block w-full p-gutter-xs !text-center hover:border-primary/30")}>
            <span className="type-headline-md block tabular-nums text-on-surface">{x.value}</span>
            <span className="type-body-sm block text-on-surface-variant">{x.label}</span>
          </Act>
        ))}
      </div>
    </Section>
  );
}

function DetailDialog({ detail, onClose, view, retry }) {
  const link = useLink();
  const full = link(detail?.to);
  return (
    <Modal open={Boolean(detail)} onClose={onClose} wide title={detail ? `${detail.title}${view.rows ? ` (${view.rows.length})` : ""}` : ""}
      footer={full && <Link to={full} onClick={onClose} className="type-label-lg rounded-full bg-accent-lime px-4 py-2 text-on-accent-lime">Open full list</Link>}>
      {view.loading && <Skeleton rows={3} />}
      {view.error && <ErrorState what={detail?.title.toLowerCase()} error={view.error} onRetry={retry} />}
      {view.rows?.length === 0 && <p className="type-body-md text-on-surface-variant">{detail?.empty || "Nothing here right now."}</p>}
      {view.rows?.length > 0 && (
        <ul className="divide-y divide-card-border">
          {view.rows.map((r) => {
            const to = link(r.to) || full;
            const body = (
              <>
                <span className="min-w-0">
                  <span className="type-title-md block truncate text-on-surface">{r.title}</span>
                  {r.meta?.filter(Boolean).length > 0 && <span className="type-body-sm block text-on-surface-variant">{r.meta.filter(Boolean).join(" · ")}</span>}
                  {r.note && <span className="type-body-sm mt-1 line-clamp-2 block text-on-surface-variant">{r.note}</span>}
                </span>
                {r.chip && <span className={cn(PILL, TONES.muted)}>{capital(r.chip)}</span>}
              </>
            );
            const cls = "flex items-start justify-between gap-gutter-md py-gutter-md";
            return <li key={r.id}>{to ? <Link to={to} onClick={onClose} className={cn(cls, "hover:bg-surface-container-low")}>{body}</Link> : <div className={cls}>{body}</div>}</li>;
          })}
        </ul>
      )}
    </Modal>
  );
}


// Pointer-driven 3D tilt for cards marked data-tilt. Small angles, reset on leave.
function tilt(e) {
  if (e.pointerType === "touch") return;
  const el = e.target.closest?.("[data-tilt]");
  if (!el) return;
  const r = el.getBoundingClientRect();
  const x = (e.clientX - r.left) / r.width - 0.5;
  const y = (e.clientY - r.top) / r.height - 0.5;
  const k = Math.min(1, 360 / r.width) * 2;
  el.style.setProperty("--ty", `${(x * k).toFixed(2)}deg`);
  el.style.setProperty("--tx", `${(-y * k).toFixed(2)}deg`);
}
function untilt(e) {
  e.currentTarget.querySelectorAll("[data-tilt]").forEach((el) => { el.style.removeProperty("--tx"); el.style.removeProperty("--ty"); });
}
// Several events sit as a deck: the front card is shown in full, the rest peek out above it. Back cards pop on hover and the shuffle is animated.
function SpotlightStack({ items, onOpen }) {
  const [top, setTop] = useState(0);
  const n = items.length;
  const show = Math.min(n - 1, 2);
  const goTo = (to) => setTop(to);
  const next = () => goTo((top + 1) % n);
  const place = (k) => {
    const p = (k - top + n) % n;
    const s = Math.min(p, 2);
    return {
      transform: `translateY(${-s * 5}px) scale(${1 - s * 0.025})`, opacity: p > 2 ? 0 : 1, zIndex: n - p,
      filter: p === 0 ? "none" : `brightness(${1 - s * 0.04})`, pointerEvents: p > 2 ? "none" : "auto",
    };
  };
  return (
    <div className="@container">
      <div className="grid" style={{ paddingTop: show * 5 }}>
        {items.map((s, k) => {
          const live = k === top;
          return (
            <div key={k} onClick={live ? undefined : () => goTo(k)} role={live ? undefined : "button"} aria-label={live ? undefined : `Show event: ${s.title}`}
              className={cn("deck-card col-start-1 row-start-1 origin-top", !live && "deck-back cursor-pointer")} style={place(k)}>
              <div ref={(el) => { if (el) (live ? el.removeAttribute("inert") : el.setAttribute("inert", "")); }} className={cn("h-full", !live && "pointer-events-none")}><Spotlight s={s} onOpen={onOpen} /></div>
            </div>
          );
        })}
      </div>
      {n > 1 && (
        <div className="type-label-sm mt-gutter-xs flex items-center justify-end gap-gutter-xs text-on-surface-variant">
          <span className="tabular-nums">Event {top + 1} of {n}</span>
          <button type="button" onClick={next} className={cn("press rounded-full border border-card-border bg-surface-container-lowest px-gutter-sm py-1 text-on-surface hover:bg-primary hover:text-on-primary", FOCUS)}>Next</button>
        </div>
      )}
    </div>
  );
}
export default function DashboardView({ title, branches, branch, onBranch, notice, spotlight, moreSpotlights = [], widgets = [], actions, deals, pipeline, finance, pending, team, extra, allow = () => true }) {
  const [detail, setDetail] = useState(null);
  const [view, setView] = useState({ rows: null, loading: false, error: null });
  const open = async (next) => {
    if (!next) return;
    setDetail(next);
    setView({ rows: null, loading: true, error: null });
    try { setView({ rows: await next.load(), loading: false, error: null }); }
    catch (error) { setView({ rows: null, loading: false, error }); }
  };
  return (
    <Allow.Provider value={allow}>
    <div className="@container dash-fx" onPointerMove={tilt} onPointerLeave={untilt}>
      <div className="dash-aurora" aria-hidden="true"><i /><i /><i /></div>
      <ShellTitle>
        <div className="flex w-full flex-wrap items-center justify-between gap-gutter-md">
          <h1 className="type-headline-lg text-balance text-on-surface">{title}</h1>
          {branches && <BranchPills branches={branches} value={branch} onChange={onBranch} />}
        </div>
      </ShellTitle>
      {notice}
      <div key={branch || "all"} className="grid grid-cols-1 items-stretch gap-gutter-sm @min-[860px]:grid-cols-12">
        <div className="flex min-w-0 flex-col gap-gutter-sm @min-[860px]:col-span-8">
          {spotlight && <SpotlightStack items={[spotlight, ...moreSpotlights]} onOpen={open} />}
          {widgets.length > 0 && (
            <div className="@container">
              <div data-testid="dashboard-widgets" className="grid grid-cols-1 gap-gutter-sm @min-[520px]:grid-cols-2">
                {widgets.map((w) => <Widget key={w.key} w={w} onOpen={open} />)}
              </div>
            </div>
          )}
          {actions && <div className="@container"><Actions a={actions} onOpen={open} /></div>}
          {deals && <Deals d={deals} />}
        </div>
        <aside aria-label="Highlights" className="flex min-w-0 flex-col gap-gutter-sm @min-[860px]:col-span-4">
          {pipeline && <Pipeline p={pipeline} onOpen={open} />}
          {finance && <Finance f={finance} onOpen={open} />}
          {pending && <Pending p={pending} onOpen={open} />}
          {team && <Team t={team} onOpen={open} />}
          {extra}
        </aside>
      </div>
      <DetailDialog detail={detail} onClose={() => setDetail(null)} view={view} retry={() => open(detail)} />
    </div>
    </Allow.Provider>
  );
}
