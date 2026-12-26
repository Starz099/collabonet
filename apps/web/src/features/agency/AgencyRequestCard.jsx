import { useState } from "react";
import { Button, Card, Field, Input, Modal, Textarea } from "../../components/ui.jsx";
import { creatorAgencyApi } from "./api.js";
import { acceptBody, expiryText } from "./model.js";
import RoleChoice from "./RoleChoice.jsx";
import { ActionError, useAction } from "./StateViews.jsx";

// Flow v3 21.4: an agency asks the creator to let one of its staff manage them.
export default function AgencyRequestCard({ creatorId, request: r, templates, onChanged }) {
  const suggested = templates.some((t) => t.key === r.suggested_role_key) ? r.suggested_role_key : templates[0]?.key || "";
  const [template, setTemplate] = useState(suggested);
  const [ask, setAsk] = useState(!!r.ask_me_first);
  const [signing, setSigning] = useState(false);
  const [cap, setCap] = useState("");
  const [currency, setCurrency] = useState("");
  const [declining, setDeclining] = useState(false);
  const [reason, setReason] = useState("");
  const [about, setAbout] = useState(false);
  const accept = useAction();
  const decline = useAction();
  const name = r.staffer_name || "your staffer";
  const signingOk = !signing || (Number(cap) > 0 && /^[A-Z]{3}$/.test(currency));
  const doAccept = async () => {
    const ok = await accept.run(async () => {
      const stepUpEventId = await creatorAgencyApi.stepUp(creatorId);
      await creatorAgencyApi.accept(creatorId, r.id, acceptBody({ templateKey: template, askMeFirst: ask, signing, cap, currency, stepUpEventId }));
    });
    if (ok) onChanged();
  };
  const doDecline = async () => { if (await decline.run(() => creatorAgencyApi.decline(creatorId, r.id, reason.trim()))) { setDeclining(false); onChanged(); } };
  return (
    <Card className="space-y-4 p-4" data-testid="agency-request">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="min-w-0 font-medium">{r.agency_name} wants {name}{r.staffer_title ? ` (${r.staffer_title})` : ""} to manage you</p>
        <span className="text-sm text-muted">{expiryText(r.expires_at)}</span>
      </div>
      <button type="button" className="min-h-10 text-sm text-accent" aria-expanded={about} onClick={() => setAbout(!about)}>Agency profile</button>
      {about && <div className="rounded-lg bg-soft p-3 text-sm"><p className="font-medium">{r.agency_name}</p>{r.agency_tagline && <p>{r.agency_tagline}</p>}{r.agency_description && <p className="mt-1 text-muted">{r.agency_description}</p>}{r.agency_website && <a className="text-accent" href={r.agency_website} target="_blank" rel="noreferrer noopener">{r.agency_website}</a>}</div>}
      {r.message && <p className="text-sm">“{r.message}”</p>}
      {templates.length > 0
        ? <RoleChoice id={r.id} staffer={name} templates={templates} value={template} onChange={setTemplate} askMeFirst={ask} onAsk={setAsk} />
        : <p className="text-sm text-muted">No role templates are available. Build a role in Team & Manager first.</p>}
      <div className="space-y-2">
        <label className="flex min-h-10 items-center gap-2 text-sm"><input type="checkbox" className="size-4" checked={signing} onChange={(e) => setSigning(e.target.checked)} />Delegated signing</label>
        {signing && (
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label="Cap"><Input className="h-10" inputMode="decimal" value={cap} onChange={(e) => setCap(e.target.value)} /></Field>
            <Field label="Currency" hint="Three letters"><Input className="h-10" maxLength={3} value={currency} onChange={(e) => setCurrency(e.target.value.toUpperCase())} /></Field>
          </div>
        )}
      </div>
      <ActionError error={accept.error} />
      <div className="flex flex-wrap justify-between gap-2">
        <Button className="min-h-10" variant="secondary" onClick={() => setDeclining(true)}>Decline</Button>
        <Button className="min-h-10" disabled={accept.busy || !template || !signingOk} onClick={doAccept}>{accept.busy ? "Verifying…" : "Accept (verify)"}</Button>
      </div>
      <Modal open={declining} onClose={() => setDeclining(false)} title={`Decline ${r.agency_name}?`}
        footer={<><Button className="min-h-10" variant="secondary" onClick={() => setDeclining(false)}>Cancel</Button><Button className="min-h-10" disabled={decline.busy} onClick={doDecline}>Decline</Button></>}>
        <div className="space-y-3"><Field label="Reason (optional)"><Textarea value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} /></Field><ActionError error={decline.error} /></div>
      </Modal>
    </Card>
  );
}
