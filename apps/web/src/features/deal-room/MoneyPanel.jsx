import { useState } from "react";
import { Download } from "lucide-react";
import { Button, Field, Input, Select } from "../../components/ui.jsx";
import { downloadPdf, roomApi, useAction, useConfig, useLoad } from "./api.js";
import { Locked, NO_ACCESS, Notice, Section, StatusChip, fmt, money } from "./shared.jsx";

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
    <div className="space-y-gutter-lg">
      <Notice error={error || ledger.error || refunds.error || invoices.error} />
      {waiting.length > 0 && (
        <Section title="Releases waiting for a second approval" sub="A different person from the requester and the reviewer approves.">
          {waiting.map((r) => (
            <div key={r.id} className="type-body-md flex flex-wrap items-center justify-between gap-gutter-sm text-on-surface">
              <span>{money(r.amount, r.currency)} requested by {r.requested_by_name}</span>
              {r.can_second_approve ? (<span className="flex gap-gutter-sm"><Button size="sm" disabled={busy} onClick={() => run(() => roomApi.secondApproval(dealId, r.id, "approved"))}>Approve</Button><Button size="sm" variant="secondary" disabled={busy} onClick={() => run(() => roomApi.secondApproval(dealId, r.id, "rejected"))}>Decline</Button></span>) : <span className="type-body-sm text-on-surface-variant">Waiting for another approver</span>}
            </div>
          ))}
        </Section>
      )}
      {ledger.data && (
        <Section title="Ledger" sub="Append-only record of what entered and left the protected hold. No payment provider is called.">
          <dl className="grid grid-cols-2 gap-gutter-md @min-[640px]:grid-cols-4">
            {[["Paid into hold", ledger.data.totals.held_in], ["Released", ledger.data.totals.released_out], ["Refunded", ledger.data.totals.refunded_out], ["Held", ledger.data.totals.balance]].map(([label, value]) => <div key={label} className="rounded-lg border border-card-border bg-surface-container-low p-gutter-lg"><dt className="type-label-md text-on-surface-variant">{label}</dt><dd className="type-title-lg mt-gutter-xs text-on-surface tabular-nums">{money(value, ledger.data.currency)}</dd></div>)}
          </dl>
          <ul className="type-body-md max-h-60 divide-y divide-card-border overflow-auto text-on-surface">
            {ledger.data.entries.map((e) => <li key={e.id} className="flex justify-between gap-gutter-md py-gutter-sm"><span>{e.entry_type.replace(/_/g, " ")} <span className="type-body-sm text-on-surface-variant">{e.direction === "in" ? "into the hold" : "out of the hold"}</span></span><span className="text-right tabular-nums">{money(e.amount, e.currency)} <span className="type-body-sm text-on-surface-variant">{fmt(e.created_at)}</span></span></li>)}
          </ul>
        </Section>
      )}
      {refunds.data && (
        <Section title="Refunds">
          <ul className="type-body-md divide-y divide-card-border text-on-surface">
            {refunds.data.refunds.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-gutter-sm py-gutter-sm">
                <span>{money(r.amount, r.currency)} <span className="type-body-sm text-on-surface-variant">{r.reason.replace(/_/g, " ")}, by {r.requested_by_name}{r.request_note ? `: ${r.request_note}` : ""}</span></span>
                <span className="flex items-center gap-gutter-sm">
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
            {!refunds.data.refunds.length && <li className="type-body-sm py-gutter-sm text-on-surface-variant">No refunds requested.</li>}
          </ul>
          <div className="grid items-end gap-gutter-sm border-t border-card-border pt-gutter-lg @min-[520px]:grid-cols-2 @min-[820px]:grid-cols-[1fr_8rem_1fr_1fr_auto]">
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
          <ul className="type-body-md divide-y divide-card-border text-on-surface">
            {invoices.data.invoices.map((i) => (
              <li key={i.id} className="flex items-center justify-between gap-gutter-sm py-gutter-sm"><span>{i.invoice_number} <span className="type-body-sm text-on-surface-variant">{i.kind.replace(/_/g, " ")}, {money(i.amount, i.currency)}</span></span>
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(() => downloadPdf(`/deals/${dealId}/payments/invoices/${i.id}/pdf`, `${i.invoice_number}.pdf`))}><Download size={13} />PDF</Button></li>
            ))}
            {!invoices.data.invoices.length && <li className="type-body-sm py-gutter-sm text-on-surface-variant">Receipts appear after a release is paid or a refund is recorded.</li>}
          </ul>
        </Section>
      )}
      {!can.ledger_view && !can.payments_amounts_view && !can.invoices_download && <Locked>Payment details are not part of your role.</Locked>}
    </div>
  );
}
