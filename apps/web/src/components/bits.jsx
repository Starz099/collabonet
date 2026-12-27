import { Link } from "react-router-dom";
import { Check, ChevronRight } from "lucide-react";
import { Card, CardHead, Chip, Empty } from "./ui.jsx";
import { STAGES, STATUS_LABEL, stageOf } from "../lib/deal.js";
import { cn } from "../lib/cn.js";

export const dealTone = { draft: "muted", negotiating: "info", signing: "warn", pending_funding: "warn", active: "ok", disputed: "bad", completed: "accent", closed: "muted" };
export const DealChip = ({ status }) => <Chip tone={dealTone[status]}>{STATUS_LABEL[status]}</Chip>;

const DOT = { info: "bg-on-info-container", warn: "bg-warn", ok: "bg-ok", bad: "bg-bad", accent: "bg-on-periwinkle-container", muted: "bg-on-surface-variant" };

// Deal status as a coloured dot; the label shows in a tooltip and is the accessible name.
export function StatusDot({ status, focusable }) {
  const label = STATUS_LABEL[status];
  return (
    <span role="img" aria-label={label} tabIndex={focusable ? 0 : undefined} className="group/dot relative inline-flex shrink-0 cursor-default items-center justify-center rounded-full p-1.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary">
      <span aria-hidden="true" className={cn("block size-3 rounded-full", DOT[dealTone[status]])} />
      <span aria-hidden="true" className="type-label-sm pointer-events-none invisible absolute right-0 bottom-full z-10 mb-1.5 rounded-full bg-primary px-2.5 py-1 whitespace-nowrap text-on-primary shadow-card-hover group-hover/dot:visible group-focus-visible/dot:visible">{label}</span>
    </span>
  );
}

export function Pipeline({ deal }) {
  const at = stageOf(deal);
  const done = deal.status === "closed" || deal.status === "completed";
  return (
    <ol className="flex flex-wrap items-center gap-x-1 gap-y-2">
      {STAGES.map((s, i) => {
        const state = i < at || (done && i <= at) ? "done" : i === at ? "now" : "todo";
        return (
          <li key={s} className="flex items-center gap-1">
            <span aria-current={state === "now" ? "step" : undefined} className={cn("type-label-sm inline-flex items-center gap-1 rounded-full border px-2.5 py-1", state === "done" && "border-periwinkle-container bg-periwinkle-container text-on-periwinkle-container", state === "now" && "border-on-info-container/20 bg-info-container text-on-info-container", state === "todo" && "border-card-border bg-surface-container-low text-on-surface-variant")}>
              {state === "done" ? <Check size={13} /> : <span className="tabular-nums">{i + 1}</span>}{s}
            </span>
            {i < STAGES.length - 1 && <ChevronRight size={14} className="text-on-surface-variant" />}
          </li>
        );
      })}
    </ol>
  );
}

export function TaskList({ title = "Needs your action", tasks, empty = "Nothing waiting. You are caught up." }) {
  return (
    <Card>
      <CardHead title={title} sub={tasks.length ? `${tasks.length} item${tasks.length > 1 ? "s" : ""}` : undefined} />
      {tasks.length === 0 ? (
        <div className="p-gutter-xl"><Empty title={empty} /></div>
      ) : (
        <ul className="divide-y divide-card-border">
          {tasks.slice(0, 8).map((t, i) => (
            <li key={i}>
              <Link to={t.to} className="group flex items-center gap-gutter-md px-gutter-xl py-gutter-md transition-colors last:rounded-b-xl hover:bg-surface-container-low">
                <span className={cn("size-2 shrink-0 rounded-full", { info: "bg-info", warn: "bg-warn", bad: "bg-bad", muted: "bg-on-surface-variant" }[t.tone])} />
                <span className="min-w-0 flex-1"><span className="type-title-md block truncate text-on-surface">{t.label}</span><span className="type-body-sm block truncate text-on-surface-variant">{t.sub}</span></span>
                <ChevronRight size={14} className="text-on-surface-variant transition-transform group-hover:translate-x-0.5" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export const invTone = { invited: "info", accepted: "ok", declined: "bad", expired: "muted", withdrawn: "muted", applied: "info", rejected: "bad", pending: "warn", confirmed: "ok" };
export const StatusChip = ({ status }) => <Chip tone={invTone[status] || "muted"}>{status.replace("_", " ")}</Chip>;
