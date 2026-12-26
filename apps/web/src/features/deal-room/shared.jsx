import { Chip } from "../../components/ui.jsx";

export const NO_ACCESS = "Your role does not include this action";
export const fmt = (ts) => (ts ? new Date(ts).toLocaleString() : "");
export const money = (n, cur = "INR") => `${cur} ${Number(n || 0).toLocaleString()}`;

export const Notice = ({ error, children }) => (error || children) ? (
  <p role={error ? "alert" : "status"} className={`rounded-lg px-3 py-2 text-xs ${error ? "bg-bad/10 text-bad" : "bg-soft text-muted"}`}>{error || children}</p>
) : null;

export const Section = ({ title, sub, children, action }) => (
  <section className="space-y-3 rounded-xl border border-line bg-white p-4">
    <div className="flex items-start justify-between gap-3">
      <div><h3 className="text-sm font-semibold">{title}</h3>{sub && <p className="text-xs text-muted">{sub}</p>}</div>
      {action}
    </div>
    {children}
  </section>
);

export const StatusChip = ({ status }) => (
  <Chip tone={{ accepted: "ok", refunded: "ok", paid: "ok", approved: "ok", pending: "warn", requested: "warn", declined: "bad", cancelled: "muted", rejected: "bad", withdrawn: "muted" }[status] || "muted"}>{String(status).replace(/_/g, " ")}</Chip>
);
