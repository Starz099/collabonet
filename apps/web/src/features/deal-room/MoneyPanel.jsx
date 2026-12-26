import { useState } from "react";
import { Download } from "lucide-react";
import { Button, Field, Input, Select } from "../../components/ui.jsx";
import { downloadPdf, roomApi, useAction, useConfig, useLoad } from "./api.js";
import { NO_ACCESS, Notice, Section, StatusChip, fmt, money } from "./shared.jsx";

export default function MoneyPanel({ dealId, can, memberId }) {
  const config = useConfig();
  const ledger = useLoad(() => (can.ledger_view ? roomApi.ledger(dealId) : Promise.resolve(null)), [dealId, can.ledger_view]);
  const refunds = useLoad(() => (can.payments_amounts_view && can.refund_request !== undefined ? roomApi.refunds(dealId) : Promise.resolve(null)), [dealId, can.payments_amounts_view]);
  const room = useLoad(() => (can.release_second_approve ? roomApi.workspace(dealId) : Promise.resolve(null)), [dealId, can.release_second_approve]);
  const invoices = useLoad(() => (can.invoices_download ? roomApi.invoices(dealId) : Promise.resolve(null)), [dealId, can.invoices_download]);
  const after = async () => { ledger.reload(); refunds.reload(); room.reload(); invoices.reload(); };
  const { run, busy, error } = useAction(after);
  const [hold, setHold] = useState("");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const reasons = config?.refund_request_reasons || [];
  const holds = refunds.data?.holds || [];
  const chosen = holds.find((h) => h.id === (hold || holds[0]?.id));
  const waiting = (room.data?.releases || []).filter((r) => r.status === "pending_second_approval");

  return (
    <div className="space-y-4">
      <Notice error={error || ledger.error || refunds.error || invoices.error} />
      {waiting.length > 0 && (
        <Section title="Releases waiting for a second approval" sub="A different person from the requester and the reviewer approves.">
          {waiting.map((r) => (
            <div key={r.id} className="flex items-center justify-between gap-2 text-sm">
              <span>{money(r.amount, r.currency)} requested by {r.requested_by_name}</span>
              {r.can_second_approve ? (<span className="flex gap-2"><Button size="sm" disabled={busy} onClick={() => run(() => roomApi.secondApproval(dealId, r.id, "approved"))}>Approve</Button><Button size="sm" variant="secondary" disabled={busy} onClick={() => run(() => roomApi.secondApproval(dealId, r.id, "rejected"))}>Decline</Button></span>) : <span className="text-xs text-muted">Waiting for another approver</span>}
            </div>
          ))}
        </Section>
      )}
      {ledger.data && (
        <Section title="Ledger" sub="Append-only record of what entered and left the protected hold. No payment provider is called.">
          <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
            {[["Paid into hold", ledger.data.totals.held_in], ["Released", ledger.data.totals.released_out], ["Refunded", ledger.data.totals.refunded_out], ["Held", ledger.data.totals.balance]].map(([label, value]) => <div key={label}><dt className="text-xs text-muted">{label}</dt><dd className="font-medium">{money(value, ledger.data.currency)}</dd></div>)}
          </dl>
          <ul className="max-h-60 divide-y divide-line overflow-auto text-sm">
            {ledger.data.entries.map((e) => <li key={e.id} className="flex justify-between py-1.5"><span>{e.entry_type.replace(/_/g, " ")} <span className="text-xs text-muted">{e.direction === "in" ? "into the hold" : "out of the hold"}</span></span><span>{money(e.amount, e.currency)} <span className="text-xs text-muted">{fmt(e.created_at)}</span></span></li>)}
          </ul>
        </Section>
      )}
      {refunds.data && (
        <Section title="Refunds">
          <ul className="divide-y divide-line text-sm">
            {refunds.data.refunds.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span>{money(r.amount, r.currency)} <span className="text-xs text-muted">{r.reason.replace(/_/g, " ")}, by {r.requested_by_name}{r.request_note ? `: ${r.request_note}` : ""}</span></span>
                <span className="flex items-center gap-2">
                  <StatusChip status={r.status} />
                  {r.status === "requested" && can.refund_approve && (
                    <>
                      <Button size="sm" disabled={busy || r.requested_by_member_id === memberId} title={r.requested_by_member_id === memberId ? "A different person approves your request" : ""} onClick={() => run(() => roomApi.decideRefund(dealId, r.id, "approved"))}>Approve</Button>
                      <Button size="sm" variant="secondary" disabled={busy} onClick={() => run(() => roomApi.decideRefund(dealId, r.id, "rejected"))}>Reject</Button>
                    </>
                  )}
                </span>
              </li>
            ))}
            {!refunds.data.refunds.length && <li className="py-2 text-xs text-muted">No refunds requested.</li>}
          </ul>
          <div className="grid items-end gap-2 sm:grid-cols-[1fr_8rem_1fr_1fr_auto]">
            <Field label="Hold" hint={chosen ? `Refundable ${money(chosen.refundable, chosen.currency)}` : "Nothing to refund"}><Select value={chosen?.id || ""} disabled={!can.refund_request} onChange={(e) => setHold(e.target.value)}>{holds.map((h) => <option key={h.id} value={h.id}>{money(h.amount, h.currency)}</option>)}</Select></Field>
            <Field label="Amount"><Input type="number" min={0} value={amount} disabled={!can.refund_request} onChange={(e) => setAmount(e.target.value)} /></Field>
            <Field label="Reason"><Select value={reason || reasons[0] || ""} disabled={!can.refund_request} onChange={(e) => setReason(e.target.value)}>{reasons.map((r) => <option key={r} value={r}>{r.replace(/_/g, " ")}</option>)}</Select></Field>
            <Field label="Note"><Input value={note} disabled={!can.refund_request} onChange={(e) => setNote(e.target.value)} /></Field>
            <Button disabled={!can.refund_request || busy || !chosen || !Number(amount)} title={can.refund_request ? "" : NO_ACCESS}
              onClick={() => run(async () => { await roomApi.requestRefund(dealId, { hold_id: chosen.id, amount: String(amount), reason: reason || reasons[0], note: note || null }); setAmount(""); setNote(""); })}>Request refund</Button>
          </div>
        </Section>
      )}
      {invoices.data && (
        <Section title="Invoices and receipts">
          <ul className="divide-y divide-line text-sm">
            {invoices.data.invoices.map((i) => (
              <li key={i.id} className="flex items-center justify-between py-1.5"><span>{i.invoice_number} <span className="text-xs text-muted">{i.kind.replace(/_/g, " ")}, {money(i.amount, i.currency)}</span></span>
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(() => downloadPdf(`/deals/${dealId}/payments/invoices/${i.id}/pdf`, `${i.invoice_number}.pdf`))}><Download size={13} />PDF</Button></li>
            ))}
            {!invoices.data.invoices.length && <li className="py-2 text-xs text-muted">Receipts appear after a release is paid or a refund is recorded.</li>}
          </ul>
        </Section>
      )}
      {!can.ledger_view && !can.payments_amounts_view && !can.invoices_download && <Notice>Payment details are not part of your role.</Notice>}
    </div>
  );
}
