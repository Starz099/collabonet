import { Lock } from "lucide-react";
import { Card, Chip, Empty } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { agencyApi } from "./api.js";
import { dealTone, fmtAmount, fmtDay, hiddenReason, humanize } from "./model.js";
import { Resource } from "./StateViews.jsx";

export const NotShared = ({ name, what }) => (
  <div role="status" data-testid="not-shared" className="flex items-start gap-2 rounded-xl border border-line bg-soft px-4 py-4 text-sm text-muted">
    <Lock size={14} className="mt-0.5 shrink-0" />
    <span>{name || "The creator"} has not shared {what} with you yet. The creator controls this and can turn it on at any time.</span>
  </div>
);

const Hidden = ({ label, reason }) => (
  <p className="flex items-start gap-1.5 text-xs text-muted" data-testid={`hidden-${label}`}><Lock size={12} className="mt-0.5 shrink-0" />{label === "terms" ? "Terms" : "Amounts"} hidden. {hiddenReason(reason)}</p>
);
const Row = ({ k, v }) => <div className="flex justify-between gap-3 text-sm"><dt className="text-muted">{k}</dt><dd className="min-w-0 text-right">{v}</dd></div>;

function Terms({ t }) {
  return (
    <div className="space-y-2 rounded-lg border border-line p-3" data-testid="terms">
      <p className="text-xs font-semibold uppercase text-muted">Terms</p>
      <dl className="space-y-1">
        <Row k="Dates" v={`${fmtDay(t.starts_on)} to ${fmtDay(t.ends_on)}`} />
        <Row k="Revision rounds" v={t.revision_rounds_included ?? "-"} />
      </dl>
      {t.deliverables?.length > 0 && <ul className="space-y-1 text-sm">{t.deliverables.map((d, i) => <li key={i} className="flex flex-wrap justify-between gap-2"><span className="min-w-0 break-words">{d.quantity > 1 ? `${d.quantity} x ` : ""}{d.title}{d.platform ? ` (${humanize(d.platform)})` : ""}</span><span className="text-muted">Due {fmtDay(d.due_at)}</span></li>)}</ul>}
      {t.usage_rights_text && <p className="text-sm"><span className="text-muted">Usage rights: </span>{t.usage_rights_text}</p>}
    </div>
  );
}

function Amounts({ a }) {
  return (
    <div className="space-y-2 rounded-lg border border-line p-3" data-testid="amounts">
      <p className="text-xs font-semibold uppercase text-muted">Amounts</p>
      <dl className="space-y-1">
        <Row k="Total" v={fmtAmount(a.total_amount, a.currency)} />
        <Row k="Funding" v={humanize(a.funding_status)} />
      </dl>
      {a.milestones?.length > 0 && <ul className="space-y-1 text-sm">{a.milestones.map((m, i) => <li key={i} className="flex flex-wrap items-center justify-between gap-2"><span className="min-w-0 break-words">{m.title}</span><span>{fmtAmount(m.amount, a.currency)} <Chip>{humanize(m.status)}</Chip></span></li>)}</ul>}
      <p className="text-xs text-muted">The brand pays the creator. Your agency fee is settled outside the platform.</p>
    </div>
  );
}

function DealCard({ d }) {
  return (
    <Card className="space-y-3 p-4" data-testid="talent-deal">
      <div className="flex flex-wrap items-start gap-2">
        <div className="min-w-0 flex-1"><p className="break-words font-medium">{d.title}</p><p className="text-sm text-muted">{d.brand_name}</p></div>
        <Chip tone={dealTone(d.status)}>{humanize(d.status)}</Chip>
      </div>
      <p className="text-sm text-muted">Next due {fmtDay(d.next_due_at)}. Final due {fmtDay(d.final_due_at)}.</p>
      {d.terms && <Terms t={d.terms} />}
      {d.amounts && <Amounts a={d.amounts} />}
      {d.hidden?.terms && <Hidden label="terms" reason={d.hidden.terms} />}
      {d.hidden?.amounts && <Hidden label="amounts" reason={d.hidden.amounts} />}
    </Card>
  );
}

export function DealsTab({ orgId, creatorId }) {
  const res = useResource(() => agencyApi.talentDeals(orgId, creatorId), [orgId, creatorId]);
  return (
    <Resource res={res} what="this creator's deals">
      {(d) => !d.shared ? <NotShared name={d.creator_name} what="deals" />
        : !d.deals.length ? <Empty title="No deals yet" text="Deals the creator signs with brands appear here." />
        : <div className="space-y-3">{d.deals.map((x) => <DealCard key={x.id} d={x} />)}</div>}
    </Resource>
  );
}

const Line = ({ title, sub, status, date }) => (
  <li className="flex flex-wrap items-start gap-2 px-4 py-3" data-testid="opportunity-row">
    <span className="min-w-0 flex-1"><span className="block break-words font-medium">{title}</span><span className="text-sm text-muted">{sub}{date ? ` - ${fmtDay(date)}` : ""}</span></span>
    <Chip>{humanize(status)}</Chip>
  </li>
);

export function OpportunitiesTab({ orgId, creatorId }) {
  const res = useResource(() => agencyApi.talentOpportunities(orgId, creatorId), [orgId, creatorId]);
  return (
    <Resource res={res} what="this creator's invites and applications">
      {(d) => !d.shared ? <NotShared name={d.creator_name} what="invites and applications" />
        : (
          <div className="space-y-5">
            <section className="space-y-2"><h2 className="font-semibold">Invites</h2>
              {d.invites.length ? <Card><ul className="divide-y divide-line">{d.invites.map((i) => <Line key={i.id} title={i.subject || "Invite"} sub={i.brand_name} status={i.status} date={i.sent_at} />)}</ul></Card> : <Empty title="No invites" />}
            </section>
            <section className="space-y-2"><h2 className="font-semibold">Applications</h2>
              {d.applications.length ? <Card><ul className="divide-y divide-line">{d.applications.map((a) => <Line key={a.id} title={a.subject} sub={a.brand_name} status={a.status} date={a.applied_at} />)}</ul></Card> : <Empty title="No applications" />}
            </section>
          </div>
        )}
    </Resource>
  );
}
