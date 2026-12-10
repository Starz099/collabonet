import { Link } from "react-router-dom";
import { Check, ChevronRight } from "lucide-react";
import { Card, CardHead, Chip, Empty } from "./ui.jsx";
import { STAGES, STATUS_LABEL, stageOf } from "../lib/deal.js";
import { cn } from "../lib/cn.js";

export const dealTone = { draft: "muted", negotiating: "info", signing: "warn", pending_funding: "warn", active: "ok", disputed: "bad", completed: "accent", closed: "muted" };
export const DealChip = ({ status }) => <Chip tone={dealTone[status]}>{STATUS_LABEL[status]}</Chip>;

export function Pipeline({ deal }) {
  const at = stageOf(deal);
  const done = deal.status === "closed" || deal.status === "completed";
  return (
    <ol className="flex flex-wrap items-center gap-x-1 gap-y-2">
      {STAGES.map((s, i) => {
        const state = i < at || (done && i <= at) ? "done" : i === at ? "now" : "todo";
        return (
          <li key={s} className="flex items-center gap-1">
            <span className={cn("flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs", state === "done" && "border-accent/25 bg-accent-soft text-accent", state === "now" && "border-ink bg-ink text-white", state === "todo" && "border-line text-faint")}>
              {state === "done" ? <Check size={11} /> : <span className="text-[10px]">{i + 1}</span>}{s}
            </span>
            {i < STAGES.length - 1 && <ChevronRight size={12} className="text-faint" />}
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
        <div className="p-5"><Empty title={empty} /></div>
      ) : (
        <ul className="divide-y divide-line">
          {tasks.slice(0, 8).map((t, i) => (
            <li key={i}>
              <Link to={t.to} className="group flex items-center gap-3 px-5 py-3 transition-colors hover:bg-soft">
                <span className={cn("size-2 shrink-0 rounded-full", { info: "bg-info", warn: "bg-warn", bad: "bg-bad", muted: "bg-faint" }[t.tone])} />
                <span className="min-w-0 flex-1"><span className="block truncate text-sm font-medium">{t.label}</span><span className="block truncate text-xs text-muted">{t.sub}</span></span>
                <ChevronRight size={14} className="text-faint transition-transform group-hover:translate-x-0.5" />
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
