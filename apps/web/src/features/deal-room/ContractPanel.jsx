import { useState } from "react";
import { Download } from "lucide-react";
import { Button, Chip, Select } from "../../components/ui.jsx";
import { downloadPdf, roomApi, useAction, useLoad } from "./api.js";
import CreatorContract from "./CreatorContract.jsx";
import { Locked, NO_ACCESS, Notice, Section, StatusChip, fmt } from "./shared.jsx";

export default function ContractPanel({ dealId, can, party }) {
  const list = useLoad(() => (can.terms_view ? roomApi.contracts(dealId) : Promise.resolve({ contracts: [] })), [dealId, can.terms_view]);
  const [picked, setPicked] = useState("");
  const versions = list.data?.contracts || [];
  const current = picked || versions[0]?.id;
  const detail = useLoad(() => (current ? roomApi.contract(dealId, current) : Promise.resolve(null)), [dealId, current]);
  const { run, busy, error } = useAction(async () => { list.reload(); detail.reload(); });
  const [later, setLater] = useState({});
  const v = detail.data;
  const newer = versions.filter((x) => v && x.version_no > v.version_no && x.status !== "withdrawn");

  if (!can.terms_view) return <Locked>Contract terms are not part of your role.</Locked>;
  return (
    <div className="space-y-gutter-lg">
      <Notice error={error || list.error || detail.error} />
      {!versions.length && !list.loading && <Notice>No contract version has been shared yet.</Notice>}
      {versions.length > 0 && (
        <Select className="w-60" value={current} onChange={(e) => setPicked(e.target.value)}>
          {versions.map((x) => <option key={x.id} value={x.id}>Version {x.version_no}, {x.status.replace(/_/g, " ")}</option>)}
        </Select>
      )}
      {v && (
        <>
          <Section title={`Version ${v.version_no}`} action={
            v.status === "signed" && <Button size="sm" variant="secondary" disabled={!can.snapshot_download || busy} title={can.snapshot_download ? "" : NO_ACCESS}
              onClick={() => run(() => downloadPdf(`/deals/${dealId}/contracts/${v.id}/pdf`, `contract-v${v.version_no}.pdf`))}><Download size={13} />Signed PDF</Button>}>
            <div className="flex flex-wrap gap-gutter-sm">
              <StatusChip status={v.status} />
              {v.is_confidential && <Chip tone="warn">Confidential</Chip>}
              {v.second_signature_required && <Chip tone="info">Second signature required</Chip>}
            </div>
            <dl className="grid gap-x-gutter-2xl gap-y-gutter-md @min-[560px]:grid-cols-2">
              <Term label="Exclusivity">{v.exclusivity_text ? `${v.exclusivity_text}${v.exclusivity_days ? `, ${v.exclusivity_days} days` : ""}` : "None agreed"}</Term>
              <Term label="Paid-content disclosure">{v.disclosure_required ? v.disclosure_text || "Required" : "Not required"}</Term>
              <Term label="Cancellation fee">{v.cancellation_fee_percent != null ? `${v.cancellation_fee_percent}%${v.cancellation_terms_text ? `, ${v.cancellation_terms_text}` : ""}` : "None agreed"}</Term>
              <Term label="Confidential">{v.is_confidential ? "Yes" : "No"}</Term>
            </dl>
            {v.signatures.length > 0 && <p className="type-body-sm text-on-surface-variant">Signatures: {v.signatures.map((s) => `${s.party} ${s.capacity.replace(/_/g, " ")}`).join(", ")}.</p>}
            {v.status === "accepted" && v.second_signature_required && !v.signatures.some((s) => s.capacity === "second_signatory") && (
              <Notice>The first signer's limit is below this contract total. A second authorized member signs next.</Notice>
            )}
          </Section>
          {party === "creator" && <CreatorContract dealId={dealId} version={v} onChanged={() => { list.reload(); detail.reload(); }} />}
          <Section title="Change requests">
            {!v.change_requests.length && <p className="type-body-sm text-on-surface-variant">None on this version.</p>}
            {v.change_requests.map((r) => (
              <div key={r.id} className="space-y-gutter-sm rounded-lg border border-card-border bg-surface-container-low p-gutter-lg">
                <div className="type-title-md flex items-center justify-between gap-gutter-md text-on-surface"><span>{r.summary}</span><StatusChip status={r.status} /></div>
                <ul className="type-body-sm list-disc pl-5 text-on-surface-variant">{r.items.map((i, k) => <li key={k}>{i.field_path}: {JSON.stringify(i.proposed_value)}{i.comment ? `, ${i.comment}` : ""}</li>)}</ul>
                <p className="type-body-sm text-on-surface-variant">Asked by {r.requested_by_party}, {fmt(r.created_at)}</p>
                {r.status === "open" && (
                  <div className="flex flex-wrap items-center gap-gutter-sm">
                    <Select className="w-52" value={later[r.id] || ""} onChange={(e) => setLater({ ...later, [r.id]: e.target.value })} disabled={!can.changes_resolve}>
                      <option value="">Resolved in version</option>
                      {newer.map((x) => <option key={x.id} value={x.id}>Version {x.version_no}</option>)}
                    </Select>
                    <Button size="sm" disabled={!can.changes_resolve || !later[r.id] || busy} title={can.changes_resolve ? "" : NO_ACCESS}
                      onClick={() => run(() => roomApi.resolveChange(dealId, v.id, r.id, later[r.id]))}>Resolve</Button>
                  </div>
                )}
              </div>
            ))}
          </Section>
        </>
      )}
    </div>
  );
}

const Term = ({ label, children }) => <div><dt className="type-label-md text-on-surface-variant">{label}</dt><dd className="type-title-md mt-gutter-xs text-on-surface">{children}</dd></div>;
