// Brand dashboard tiles (active deals, waiting for funding, applicants, approvals) as data for the shared MetricTiles.
// Counts and lists come from the API. The `fallback` counts show until the server answers, or when it refuses.
import { CheckCircle2, Clock3, Tag, UserRound } from "lucide-react";
import { api } from "../messaging/api.js";
import MetricTiles from "../../components/MetricTiles.jsx";

const money = (amount, currency) => (amount == null ? null : `${currency || ""} ${Number(amount).toLocaleString("en-IN")}`.trim());
const words = (s = "") => s.replaceAll("_", " ");

// Each kind: the endpoint, which rows count, and how a row reads in the dialog.
const KINDS = {
  active: {
    label: "Active deals", icon: Tag, all: "/brand/deals", empty: "No active deals in your view.",
    load: (org) => api(`/organizations/${org}/deals?limit=100`).then((r) => r.deals.filter((d) => d.status === "active")),
    row: (d) => ({ id: d.id, title: d.title, meta: [`#${d.deal_number}`, `Funding ${words(d.funding_status)}`], chip: words(d.status), to: `/brand/deals/${d.id}` }),
  },
  funding: {
    label: "Waiting for funding", icon: Clock3, all: "/brand/deals", empty: "No deals are waiting for funding.",
    load: (org) => api(`/organizations/${org}/deals?limit=100`).then((r) => r.deals.filter((d) => d.status === "pending_funding")),
    row: (d) => ({ id: d.id, title: d.title, meta: [`#${d.deal_number}`, `Funding ${words(d.funding_status)}`], chip: words(d.status), to: `/brand/deals/${d.id}` }),
  },
  applicants: {
    label: "Applicants to review", icon: UserRound, all: "/brand/briefs", empty: "No applicants are waiting.",
    load: (org) => api(`/organizations/${org}/applications`).then((r) => r.applications.filter((a) => a.status === "applied")),
    row: (a) => ({ id: a.id, title: a.creator_name, meta: [a.brief_title, money(a.proposed_rate, a.currency)], note: a.pitch, chip: "Applied", to: `/brand/briefs/${a.brief_id}` }),
  },
  approvals: {
    label: "Approvals waiting", icon: CheckCircle2, all: "/brand/approvals", empty: "No approvals are waiting.",
    load: (org) => api(`/organizations/${org}/approvals`).then((r) => r.approvals.filter((a) => a.status === "pending")),
    row: (a) => ({
      id: a.id, title: a.subject_title || words(a.type), meta: [words(a.type), `Requested by ${a.requested_by_name}`, money(a.amount, a.currency)],
      note: a.reason, chip: a.can_decide ? "Needs you" : "Pending", to: "/brand/approvals",
    }),
  },
};

const WAITING = new Set(["applicants", "approvals"]);

export default function StatTiles({ orgId, fallback }) {
  const tiles = Object.entries(KINDS).map(([key, k]) => ({
    key, label: k.label, icon: k.icon, value: fallback[key] ?? 0, waiting: WAITING.has(key), countFromLoad: Boolean(orgId),
    all: k.all, empty: k.empty, load: orgId ? () => k.load(orgId).then((rows) => rows.map(k.row)) : undefined,
    to: k.all,
  }));
  return <MetricTiles tiles={tiles} scope={orgId} home="/brand" />;
}