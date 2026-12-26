import { useState } from "react";
import { Button, Card, Chip, Field, Modal, Textarea } from "../../components/ui.jsx";
import { creatorAgencyApi } from "./api.js";
import { expiryText, stafferLine, swapAcceptBody } from "./model.js";
import RoleChoice from "./RoleChoice.jsx";
import { ActionError, useAction } from "./StateViews.jsx";

function SwapBox({ creatorId, rep, templates, onChanged }) {
  const swap = rep.pending_swap;
  const [template, setTemplate] = useState(templates[0]?.key || "");
  const [ask, setAsk] = useState(!!rep.ask_me_first);
  const accept = useAction();
  const decline = useAction();
  const doAccept = async () => {
    const ok = await accept.run(async () => {
      const stepUpEventId = await creatorAgencyApi.stepUp(creatorId);
      await creatorAgencyApi.acceptSwap(rep.id, swap.id, swapAcceptBody({ templateKey: template, askMeFirst: ask, stepUpEventId }));
    });
    if (ok) onChanged();
  };
  return (
    <div className="space-y-3 rounded-lg border border-amber-200 bg-amber-50 p-3" data-testid="pending-swap">
      <p className="text-sm font-medium">{rep.agency_name} proposes {swap.staffer_name} as your manager instead. {expiryText(swap.expires_at)}.</p>
      {swap.message && <p className="text-sm">“{swap.message}”</p>}
      <p className="text-xs text-muted">{stafferLine(rep)} keeps access until you accept.</p>
      {templates.length > 0 && <RoleChoice id={`swap-${swap.id}`} staffer={swap.staffer_name} templates={templates} value={template} onChange={setTemplate} askMeFirst={ask} onAsk={setAsk} />}
      <ActionError error={accept.error} /><ActionError error={decline.error} />
      <div className="flex flex-wrap gap-2">
        <Button className="min-h-10" disabled={accept.busy || !template} onClick={doAccept}>{accept.busy ? "Verifying…" : "Accept (verify)"}</Button>
        <Button className="min-h-10" variant="secondary" disabled={decline.busy} onClick={async () => { if (await decline.run(() => creatorAgencyApi.declineSwap(rep.id, swap.id))) onChanged(); }}>Decline</Button>
      </div>
    </div>
  );
}

export default function Representation({ creatorId, rep, templates, onChanged }) {
  const [ending, setEnding] = useState(false);
  const [reason, setReason] = useState("");
  const end = useAction();
  const doEnd = async () => { if (await end.run(() => creatorAgencyApi.end(creatorId, rep.id, reason.trim()))) { setEnding(false); onChanged(); } };
  return (
    <Card className="space-y-4 p-4" data-testid="representation">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <p className="font-medium">{rep.agency_name} represents you</p>
          <p className="text-sm text-muted">Staffer: {stafferLine(rep)}{rep.role ? ` · Role: ${rep.role}` : ""}</p>
          {rep.ask_me_first && <p className="text-xs text-muted">Ask me first is on.</p>}
        </div>
        <Chip tone="ok">Active</Chip>
        <Button className="min-h-10" variant="danger" onClick={() => setEnding(true)}>End representation</Button>
      </div>
      {rep.pending_swap && <SwapBox creatorId={creatorId} rep={rep} templates={templates} onChanged={onChanged} />}
      <Modal open={ending} onClose={() => setEnding(false)} title={`End representation by ${rep.agency_name}?`}
        footer={<><Button className="min-h-10" variant="secondary" onClick={() => setEnding(false)}>Cancel</Button><Button className="min-h-10" variant="danger" disabled={end.busy} onClick={doEnd}>{end.busy ? "Verifying…" : "Verify and end"}</Button></>}>
        <div className="space-y-3">
          <p className="text-sm text-muted">Their staffer loses access to your workspace. Running deals and chat history stay with you. You will be asked to verify this change.</p>
          <Field label="Reason (optional)"><Textarea value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} /></Field>
          <ActionError error={end.error} />
        </div>
      </Modal>
    </Card>
  );
}

