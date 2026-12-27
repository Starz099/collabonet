// Dashboard top row shared by brand, agency and creator: a "Finish setting up" checklist beside a dark "Up next" card.
// Each persona feeds it its own steps and its own next item; either half is hidden when it has nothing to show.
import { Link } from "react-router-dom";
import { CalendarDays, CheckCircle2, Circle } from "lucide-react";
import { dashboard, safeLink } from "../features/company/api.js";
import { useResource } from "../features/team/common.jsx";
import { CountPill, Reveal } from "./PageLayout.jsx";
import { Chip } from "./ui.jsx";
import { cn } from "../lib/cn.js";

// The server's setup checklist for an organization, as steps. Empty while loading, on error, or once complete.
export function useChecklistSteps(orgId, enabled = true) {
  const res = useResource(() => (enabled && orgId ? dashboard.checklist(orgId) : Promise.resolve(null)), [orgId, enabled]);
  const d = res.data;
  if (!d || !d.items?.length || d.complete) return [];
  return d.items.map((i) => ({ key: i.key, label: i.label, hint: i.done ? null : i.hint, done: Boolean(i.done), to: safeLink(i.link) }));
}

const COLS = { 1: "", 2: "sm:grid-cols-2", 3: "sm:grid-cols-3" };

function Step({ s }) {
  const icon = s.done
    ? <CheckCircle2 size={18} className="shrink-0 text-light-secondary" aria-label="Done" />
    : <Circle size={18} className="shrink-0 text-outline" aria-label="Not done" />;
  const body = (
    <>
      {icon}
      <span className="min-w-0">
        <span className="type-label-lg block text-on-surface">{s.label}</span>
        {s.hint && <span className="type-body-sm mt-1 block text-on-surface-variant">{s.hint}</span>}
      </span>
    </>
  );
  const cls = cn("flex h-full min-h-24 items-start gap-gutter-sm rounded-xl border border-card-border p-gutter-md transition-colors",
    s.done ? "bg-shell-canvas" : "bg-surface-container-lowest", s.to && !s.done && "hover:bg-surface-container-low");
  return s.to && !s.done ? <Link to={s.to} className={cls}>{body}</Link> : <div className={cls}>{body}</div>;
}

function NextCard({ next }) {
  return (
    <article className="flex h-full min-h-44 flex-col justify-between gap-gutter-md rounded-2xl bg-[#111315] p-6 text-white">
      <header className="flex items-center justify-between gap-gutter-sm">
        <p className="type-label-lg flex items-center gap-2 text-sm uppercase tracking-wide text-accent-lime"><CalendarDays size={16} />{next.kicker}</p>
        {next.chip && <Chip className="bg-white/10 px-gutter-lg py-1.5 text-sm text-white">{next.chip}</Chip>}
      </header>
      <div className="flex flex-wrap items-end justify-between gap-gutter-md">
        <div className="min-w-0">
          <h2 className="type-headline-md text-2xl leading-tight">{next.title}</h2>
          {next.sub && <p className="type-body-md mt-0.5 text-sm text-white/70">{next.sub}</p>}
        </div>
        <div className="flex shrink-0 flex-wrap items-center justify-end gap-gutter-sm">
          {(next.actions || []).map((a) => (
            <Link key={a.label} to={a.to}
              className={cn("press type-label-lg inline-flex h-10 items-center rounded-full px-5 text-sm transition-colors",
                a.primary ? "bg-accent-lime text-on-accent-lime hover:brightness-95" : "border border-white/25 text-white hover:bg-white/10")}>
              {a.label}
            </Link>
          ))}
        </div>
      </div>
    </article>
  );
}

export default function SetupNext({ title = "Finish setting up", steps = [], next }) {
  if (!next) return null;
  return (
    <Reveal>
      <section aria-label="Setup and next up" className="grid grid-cols-1 gap-gutter-lg lg:grid-cols-12">
        {next && <div className="lg:col-span-12"><NextCard next={next} /></div>}
      </section>
    </Reveal>
  );
}
