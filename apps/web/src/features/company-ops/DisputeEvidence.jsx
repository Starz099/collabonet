import { useRef, useState } from "react";
import { Download, FileText, Link2, Paperclip } from "lucide-react";
import { api } from "../messaging/api.js";
import { stepUp } from "../account/step-up.js";
import { canAny } from "../../lib/perms.js";
import { Button, Card, CardHead, Chip, Empty, Field, Input, Textarea } from "../../components/ui.jsx";
import { ErrorState, FormError, Skeleton, useResource } from "../team/common.jsx";
import { acceptOf, downloadPdf, failure, openSigned, sizeHint, uploadFile, when } from "./api.js";

const UPLOAD = ["org.disputes.evidence.upload"];
const STATEMENT = ["org.disputes.statement.write"];
const PACK = ["org.disputes.pack.export"];

// Evidence, statements and the dispute pack for one dispute. Each button is shown only when the
// caller's role holds the permission; the server checks the same keys.
export default function DisputeEvidence({ session, dealId, disputeId, open = true }) {
  const base = `/deals/${dealId}/disputes/${disputeId}`;
  const res = useResource(() => api(base + "/evidence"), [base]);
  const [statement, setStatement] = useState("");
  const [link, setLink] = useState({ url: "", note: "" });
  const [busy, setBusy] = useState("");
  const [error, setError] = useState(null);
  const input = useRef(null);
  const rules = res.data?.rules;
  const canUpload = canAny(session, UPLOAD) && open;
  const canStatement = canAny(session, STATEMENT) && open;
  const canPack = canAny(session, PACK);

  const run = (label, work) => async () => {
    setBusy(label); setError(null);
    try { await work(); await res.retry(); } catch (e) { setError(failure(e)); } finally { setBusy(""); }
  };
  const addStatement = run("statement", async () => { await api(base + "/evidence", "POST", { statement }); setStatement(""); });
  const addLink = run("link", async () => { await api(base + "/evidence/links", "POST", { url: link.url, ...(link.note.trim() ? { note: link.note } : {}) }); setLink({ url: "", note: "" }); });
  const addFile = (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (file) run("file", async () => { const id = await uploadFile(base + "/evidence/uploads", file); await api(base + "/evidence/files", "POST", { file_id: id, note: file.name }); })();
  };
  const exportPack = run("pack", async () => {
    // Exporting the pack is a verified action: a fresh proof each time.
    const proof = await stepUp("dispute_action", "dispute", disputeId);
    await downloadPdf(base + "/pack", { step_up_event_id: proof }, "dispute-pack.pdf");
  });

  if (res.loading && !res.data) return <Skeleton rows={3} />;
  if (res.error) return <ErrorState what="dispute evidence" error={res.error} onRetry={res.retry} />;
  const items = res.data.evidence;
  return (
    <Card>
      <CardHead title="Evidence and statements" sub={open ? "Both sides can add statements, links and files while the evidence window is open." : "The evidence window is closed."}
        action={canPack && <Button size="sm" variant="secondary" disabled={!!busy} onClick={exportPack}><Download size={14} />{busy === "pack" ? "Preparing" : "Dispute pack (PDF)"}</Button>} />
      {items.length === 0 ? <Empty title="No evidence yet" text="Statements, links and files appear here for both sides." /> : (
        <ul className="divide-y divide-line">
          {items.map((e) => (
            <li key={e.id} className="flex items-start gap-3 px-5 py-3 text-sm">
              <span className="mt-0.5 text-faint">{e.kind === "file" ? <Paperclip size={15} /> : e.kind === "link" ? <Link2 size={15} /> : <FileText size={15} />}</span>
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2"><Chip tone={e.party === "brand" ? "info" : "accent"}>{e.party === "brand" ? "Company" : "Creator"}</Chip><span className="text-xs text-muted">{e.submitted_by_name} · {when(e.created_at)}{e.via_manager ? " · via manager" : ""}</span></p>
                {e.kind === "statement" && <p className="mt-1 whitespace-pre-wrap">{e.statement}</p>}
                {e.kind === "link" && <p className="mt-1 break-all"><a className="text-accent underline" href={e.url} target="_blank" rel="noopener noreferrer">{e.url}</a></p>}
                {e.kind === "file" && (
                  <p className="mt-1">{e.file_name} <span className="text-xs text-muted">({Math.ceil(e.size_bytes / 1024)} KB)</span>{" "}
                    {e.scan_status === "clean"
                      ? <button className="text-accent underline" onClick={() => openSigned(`${base}/evidence/${e.id}/download`).catch((x) => setError(failure(x)))}>Download</button>
                      : <Chip tone="warn">{e.scan_status === "pending" ? "Being scanned" : "Unavailable"}</Chip>}</p>
                )}
                {e.note && e.kind !== "statement" && <p className="mt-1 text-muted">{e.note}</p>}
              </div>
            </li>
          ))}
        </ul>
      )}
      {(canStatement || canUpload) && (
        <div className="space-y-4 border-t border-line p-5">
          {canStatement && (
            <Field label="Statement"><Textarea value={statement} onChange={(e) => setStatement(e.target.value)} placeholder="What happened, and what the contract says" />
              <Button className="mt-2" size="sm" disabled={!statement.trim() || !!busy} onClick={addStatement}>Add statement</Button></Field>
          )}
          {canUpload && (
            <>
              <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
                <Field label="Link"><Input value={link.url} onChange={(e) => setLink({ ...link, url: e.target.value })} placeholder="https://" /></Field>
                <Field label="Note (optional)"><Input value={link.note} onChange={(e) => setLink({ ...link, note: e.target.value })} /></Field>
                <Button className="self-end" size="sm" variant="secondary" disabled={!/^https?:\/\/\S+$/.test(link.url) || !!busy} onClick={addLink}>Add link</Button>
              </div>
              <div>
                <input ref={input} type="file" hidden accept={acceptOf(rules)} onChange={addFile} />
                <Button size="sm" variant="secondary" disabled={!!busy} onClick={() => input.current?.click()}><Paperclip size={14} />{busy === "file" ? "Uploading" : "Upload a file"}</Button>
                <p className="mt-1 text-xs text-muted">Up to {rules?.max_files} files. {sizeHint(rules)}. Files are scanned before anyone can open them.</p>
              </div>
            </>
          )}
          <FormError error={error} />
        </div>
      )}
      {!(canStatement || canUpload) && error && <div className="p-5"><FormError error={error} /></div>}
    </Card>
  );
}
