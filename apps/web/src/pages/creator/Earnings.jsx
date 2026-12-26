import { useState } from "react";
import { Link } from "react-router-dom";
import { Download } from "lucide-react";
import { useApp } from "../../store.jsx";
import { Button, Card, CardHead, Empty, PageHeader, Select } from "../../components/ui.jsx";
import { downloadPdf, roomApi, useAction, useLoad } from "../../features/deal-room/api.js";
import { earningsQuery, totalsLine } from "../../features/deal-room/creator.js";
import { Notice, StatusChip, fmt, money } from "../../features/deal-room/shared.jsx";

// Money released to the creator across all deals, and the receipts for it. Filters and page size come from the API.
export default function Earnings() {
  const { session } = useApp();
  const me = session.creatorId;
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const query = earningsQuery({ status, offset });
  const earnings = useLoad(() => roomApi.earnings(me, query), [me, query]);
  const invoices = useLoad(() => roomApi.creatorInvoices(me).catch(() => ({ invoices: [] })), [me]);
  const { run, busy, error } = useAction();
  const data = earnings.data;

  return (
    <div className="space-y-6">
      <PageHeader title="Earnings" sub={data ? totalsLine(data.totals) : "Money released to you, with receipts."} />
      <Notice error={error || earnings.error || invoices.error} />
      <Card>
        <CardHead title="History" action={data && (
          <Select className="w-40" value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
            <option value="">All</option>
            {data.status_options.map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
        )} />
        <ul className="divide-y divide-line px-5 text-sm">
          {data?.releases.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
              <span>
                {r.milestone_title || "Release"} <span className="text-xs text-muted">{r.organization_name}, </span>
                <Link className="draw text-xs" to={`/creator/deals/${r.deal_id}`}>{r.deal_title}</Link>
                <span className="block text-xs text-muted">{r.paid_at ? `Paid ${fmt(r.paid_at)}` : `Requested ${fmt(r.created_at)}`}</span>
              </span>
              <span className="flex items-center gap-2">{money(r.amount, r.currency)}<StatusChip status={r.status === "paid" ? "paid" : "pending"} /></span>
            </li>
          ))}
        </ul>
        {data && !data.releases.length && <Empty title="No earnings yet" text="Released payments show up here." />}
        {data && (
          <div className="flex justify-between px-5 py-3">
            <Button size="sm" variant="secondary" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - data.limit))}>Newer</Button>
            <Button size="sm" variant="secondary" disabled={data.releases.length < data.limit} onClick={() => setOffset(offset + data.limit)}>Older</Button>
          </div>
        )}
      </Card>
      <Card>
        <CardHead title="Receipts" />
        <ul className="divide-y divide-line px-5 text-sm">
          {invoices.data?.invoices.map((i) => (
            <li key={i.id} className="flex items-center justify-between py-2">
              <span>{i.invoice_number} <span className="text-xs text-muted">{i.organization_name}, {i.deal_title}, {money(i.amount, i.currency)}, {fmt(i.issued_at)}</span></span>
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(() => downloadPdf(`/deals/${i.deal_id}/payments/invoices/${i.id}/pdf`, `${i.invoice_number}.pdf`))}><Download size={13} />PDF</Button>
            </li>
          ))}
          {invoices.data && !invoices.data.invoices.length && <li className="py-3 text-xs text-muted">Receipts appear after a release is paid.</li>}
        </ul>
      </Card>
    </div>
  );
}
