import { useState } from "react";
import { Button, Chip, Field, Input } from "../../components/ui.jsx";
import { roomApi, useAction, useLoad } from "./api.js";
import { changeRequestBody, signingLine } from "./creator.js";
import { NO_ACCESS, Notice, Section } from "./shared.jsx";

// The creator side's authority on the current version: who can counter, ask for changes, accept and sign.
// Counter stays in the Contract tab (it needs the full terms form). Every verdict comes from the API.
export default function CreatorContract({ dealId, version, onChanged }) {
  const ctx = useLoad(() => roomApi.creatorContext(dealId), [dealId, version?.id, version?.status]);
  const { run, busy, error, notice } = useAction(async () => { ctx.reload(); onChanged?.(); });
  const [summary, setSummary] = useState("");
  const [rows, setRows] = useState([{ field_path: "", proposed_value: "", comment: "" }]);
  const c = ctx.data;
  if (ctx.error) return <Notice error={ctx.error} />;
  if (!c || !version) return null;
  const a = c.actions;
  const isCurrent = c.version?.id === version.id;
  const setRow = (i, patch) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const why = (action) => (a[action].allowed ? "" : a[action].reason || NO_ACCESS);
  const line = signingLine(c);

  return (
    <Section title="Your side of this contract" sub={c.role === "manager" ? "You act for the creator inside the access they set." : "You decide for yourself."}>
      <Notice error={error} />
      <Notice>{notice}</Notice>
      <div className="flex flex-wrap items-center gap-gutter-sm">
        <Chip tone="info">{c.role === "manager" ? "Manager" : "Creator"}</Chip>
        {c.role === "manager" && c.ask_me_first && <Chip tone="warn">Ask me first</Chip>}
        {line && <span className="type-body-sm text-on-surface-variant">{line}</span>}
      </div>
      {isCurrent && (
        <div className="flex flex-wrap items-center gap-gutter-sm">
          <Button size="sm" disabled={!a.accept.allowed || busy} title={why("accept")} onClick={() => run(() => roomApi.acceptVersion(dealId, version))}>Accept version {version.version_no}</Button>
          <Button size="sm" disabled={!a.sign.allowed || busy} title={why("sign")} onClick={() => run(() => roomApi.signVersion(dealId, version))}>{c.role === "manager" ? "Sign within my cap" : "Sign"}</Button>
          {!a.accept.allowed && a.accept.reason && <span className="type-body-sm text-on-surface-variant">{a.accept.reason}</span>}
          {!a.sign.allowed && a.sign.reason && (version.status === "accepted" || (c.agency_source && c.role === "manager")) && <span className="type-body-sm text-on-surface-variant">{a.sign.reason}</span>}
        </div>
      )}
      {isCurrent && (
        <div className="space-y-gutter-md border-t border-card-border pt-gutter-lg">
          <p className="type-title-md text-on-surface">Ask for changes</p>
          <Field label="What should change"><Input value={summary} disabled={!a.request_changes.allowed} onChange={(e) => setSummary(e.target.value)} /></Field>
          {rows.map((r, i) => (
            <div key={i} className="grid gap-gutter-sm @min-[560px]:grid-cols-3">
              <Field label="Term"><Input placeholder="e.g. response_window_hours" value={r.field_path} disabled={!a.request_changes.allowed} onChange={(e) => setRow(i, { field_path: e.target.value })} /></Field>
              <Field label="Proposed value"><Input value={r.proposed_value} disabled={!a.request_changes.allowed} onChange={(e) => setRow(i, { proposed_value: e.target.value })} /></Field>
              <Field label="Comment"><Input value={r.comment} disabled={!a.request_changes.allowed} onChange={(e) => setRow(i, { comment: e.target.value })} /></Field>
            </div>
          ))}
          <div className="flex flex-wrap gap-gutter-sm">
            <Button size="sm" variant="secondary" disabled={!a.request_changes.allowed} onClick={() => setRows([...rows, { field_path: "", proposed_value: "", comment: "" }])}>Add a term</Button>
            <Button size="sm" disabled={!a.request_changes.allowed || busy || !summary.trim()} title={why("request_changes")}
              onClick={async () => { if (await run(() => roomApi.requestChanges(dealId, version.id, changeRequestBody(summary, rows)))) { setSummary(""); setRows([{ field_path: "", proposed_value: "", comment: "" }]); } }}>Send change request</Button>
          </div>
          {!a.request_changes.allowed && a.request_changes.reason && <p className="type-body-sm text-on-surface-variant">{a.request_changes.reason}</p>}
        </div>
      )}
    </Section>
  );
}
