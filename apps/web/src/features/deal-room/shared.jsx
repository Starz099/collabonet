import { Lock } from "lucide-react";
import { Chip } from "../../components/ui.jsx";
import { cn } from "../../lib/cn.js";

export const NO_ACCESS = "Your role does not include this action";
export const fmt = (ts) => (ts ? new Date(ts).toLocaleString() : "");
export const money = (n, cur = "INR") => `${cur} ${Number(n || 0).toLocaleString()}`;

export const Notice = ({ error, children }) => (error || children) ? (
  <p role={error ? "alert" : "status"} className={cn("type-body-md rounded-lg border px-gutter-lg py-gutter-md", error ? "border-unread-container bg-unread-container text-on-unread-container" : "border-card-border bg-surface-container-lowest text-on-surface-variant")}>{error || children}</p>
) : null;

// A part of the deal room the caller's role does not include.
export const Locked = ({ children }) => (
  <div role="status" className="flex items-center gap-gutter-md rounded-xl border border-card-border bg-surface-container-lowest px-gutter-xl py-gutter-lg">
    <span className="grid size-9 shrink-0 place-items-center rounded-lg border border-card-border bg-surface-container-low text-on-surface-variant"><Lock size={16} aria-hidden="true" /></span>
    <p className="type-body-md text-on-surface-variant">{children}</p>
  </div>
);

export const Section = ({ title, sub, children, action }) => (
  <section className="@container rounded-xl border border-card-border bg-surface-container-lowest p-gutter-xl">
    <div className={cn("flex flex-wrap justify-between gap-gutter-md", children ? "items-start" : "items-center")}>
      <div className="min-w-0"><h3 className="type-title-lg text-on-surface">{title}</h3>{sub && <p className="type-body-md mt-gutter-xs text-on-surface-variant">{sub}</p>}</div>
      {action}
    </div>
    {children && <div className="mt-gutter-lg space-y-gutter-md">{children}</div>}
  </section>
);

export const StatusChip = ({ status }) => (
  <Chip tone={{ accepted: "ok", refunded: "ok", paid: "ok", approved: "ok", pending: "warn", requested: "warn", declined: "bad", cancelled: "muted", rejected: "bad", withdrawn: "muted" }[status] || "muted"}>{String(status).replace(/_/g, " ")}</Chip>
);
