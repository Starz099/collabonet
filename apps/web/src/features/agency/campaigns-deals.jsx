import { Link } from "react-router-dom";
import { Card, Chip } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { campaignsApi } from "./campaigns-api.js";
import { FeeBlock } from "./campaigns-lists.jsx";
import { dealAccessNote } from "./campaigns-model.js";
import { Res } from "./campaigns-states.jsx";
import { dealTone, fmtAmount, fmtDay, humanize } from "./model.js";

function DealCard({ deal }) {
  const note = dealAccessNote(deal);
  const terms = deal.terms;
  const amounts = deal.amounts;
  return (
    <Card className="space-y-3 p-4" data-testid="deal-card">
      <div className="flex flex-wrap items-start gap-2">
        <div className="min-w-0 flex-1"><h3 className="break-words font-semibold">{deal.title}</h3><p className="text-sm text-muted">{deal.creator_name}{deal.deal_number ? ` · ${deal.deal_number}` : ""}</p></div>
        <Chip tone={dealTone(deal.status)}>{humanize(deal.status)}</Chip>
      </div>
      <FeeBlock fee={deal.fee} />
      {note && <p role="status" className="text-sm text-muted" data-testid="deal-readonly">{note}</p>}
      {terms && (
        <div className="space-y-1 text-sm" data-testid="deal-terms">
          <h4 className="font-medium">Terms</h4>
          {terms.starts_on && <p>{fmtDay(terms.starts_on)}{terms.ends_on ? ` to ${fmtDay(terms.ends_on)}` : ""}</p>}
          {terms.revision_rounds_included != null && <p>Revision rounds included: {terms.revision_rounds_included}</p>}
          {terms.usage_rights_text && <p className="break-words">Usage rights: {terms.usage_rights_text}</p>}
          <ul className="list-disc pl-5">{(terms.deliverables || []).map((d, i) => <li key={i} className="break-words">{d.quantity} × {d.title}{d.due_at ? `, due ${fmtDay(d.due_at)}` : ""}</li>)}</ul>
        </div>
      )}
      {amounts && (
        <div className="space-y-1 text-sm" data-testid="deal-amounts">
          <h4 className="font-medium">Amounts</h4>
          <p>Total {fmtAmount(amounts.total_amount, amounts.currency)}{amounts.funding_status ? `, ${humanize(amounts.funding_status)}` : ""}</p>
          <ul className="space-y-0.5">{(amounts.milestones || []).map((m, i) => <li key={i} className="flex flex-wrap justify-between gap-2"><span className="break-words">{m.title}</span><span>{fmtAmount(m.amount, amounts.currency)} · {humanize(m.status)}</span></li>)}</ul>
        </div>
      )}
      {deal.next_due_at && <p className="text-xs text-muted">Next due {fmtDay(deal.next_due_at)}</p>}
    </Card>
  );
}

export default function DealsSection({ orgId, campaignId, canView, messageTo }) {
  const res = useResource(() => (canView ? campaignsApi.deals(orgId, campaignId) : Promise.resolve({ deals: [] })), [orgId, campaignId, canView]);
  return (
    <section aria-label="Deals" className="space-y-3">
      <div className="flex flex-wrap items-center gap-3"><h2 className="text-base font-semibold">Deals</h2>{messageTo && <Link className="inline-flex min-h-10 items-center text-sm text-accent" to={messageTo}>Message brand</Link>}</div>
      <p className="text-xs text-muted">The brand signs and pays each creator. You see what the creator and campaign allow.</p>
      {!canView ? <p role="status" className="rounded-xl border border-line bg-soft px-4 py-4 text-sm text-muted">Your role cannot see deals. Ask your administrator.</p> : (
        <Res res={res} what="campaign deals" isEmpty={(d) => !d.deals.length} empty={{ title: "No deals yet", text: "A deal appears once the brand approves a creator." }}>
          {(d) => <div className="grid gap-3 lg:grid-cols-2">{d.deals.map((x) => <DealCard key={x.id} deal={x} />)}</div>}
        </Res>
      )}
    </section>
  );
}
