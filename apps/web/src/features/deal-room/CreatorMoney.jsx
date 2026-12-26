import { Download } from "lucide-react";
import { Button } from "../../components/ui.jsx";
import { downloadPdf, roomApi, useAction, useLoad } from "./api.js";
import { earningsQuery, totalsLine } from "./creator.js";
import { Notice, Section, StatusChip, fmt, money } from "./shared.jsx";

// What this deal has paid the creator and the receipts for it. Totals and rows come from the API.
export default function CreatorMoney({ dealId, creatorId, can }) {
  const query = earningsQuery({ dealId });
  const earnings = useLoad(() => (can.earnings_view ? roomApi.earnings(creatorId, query) : Promise.resolve(null)), [creatorId, query, can.earnings_view]);
  const invoices = useLoad(() => (can.invoices_download ? roomApi.invoices(dealId) : Promise.resolve(null)), [dealId, can.invoices_download]);
  const { run, busy, error } = useAction();
  if (!can.earnings_view && !can.invoices_download) return <Notice>Payment details are not part of your role.</Notice>;
  return (
    <div className="space-y-4">
      <Notice error={error || earnings.error || invoices.error} />
      {earnings.data && (
        <Section title="Earnings from this deal" sub={totalsLine(earnings.data.totals)}>
          <ul className="divide-y divide-line text-sm">
            {earnings.data.releases.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-1.5">
                <span>{r.milestone_title || "Release"} <span className="text-xs text-muted">{r.paid_at ? fmt(r.paid_at) : `requested ${fmt(r.created_at)}`}</span></span>
                <span className="flex items-center gap-2">{money(r.amount, r.currency)}<StatusChip status={r.status === "paid" ? "paid" : "pending"} /></span>
              </li>
            ))}
            {!earnings.data.releases.length && <li className="py-2 text-xs text-muted">Nothing has been released on this deal yet.</li>}
          </ul>
        </Section>
      )}
      {invoices.data && (
        <Section title="Receipts">
          <ul className="divide-y divide-line text-sm">
            {invoices.data.invoices.map((i) => (
              <li key={i.id} className="flex items-center justify-between py-1.5">
                <span>{i.invoice_number} <span className="text-xs text-muted">{money(i.amount, i.currency)}, {fmt(i.issued_at)}</span></span>
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(() => downloadPdf(`/deals/${dealId}/payments/invoices/${i.id}/pdf`, `${i.invoice_number}.pdf`))}><Download size={13} />PDF</Button>
              </li>
            ))}
            {!invoices.data.invoices.length && <li className="py-2 text-xs text-muted">Receipts appear after a release is paid.</li>}
          </ul>
        </Section>
      )}
    </div>
  );
}
