import { useState } from "react";
import { Search } from "lucide-react";
import { Button, Chip, Field, Input, Modal, Textarea } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { campaignsApi } from "./campaigns-api.js";
import { FEE_NOTE, relationshipWord, validateInvite } from "./campaigns-model.js";
import { Res } from "./campaigns-states.jsx";
import { ActionError, useAction } from "./StateViews.jsx";

function InviteForm({ orgId, campaignId, creator, currency, onClose, onInvited }) {
  const [rate, setRate] = useState("");
  const [message, setMessage] = useState("");
  const [errors, setErrors] = useState({});
  const action = useAction();
  const send = async () => {
    const found = validateInvite({ proposed_rate: rate });
    setErrors(found);
    if (Object.keys(found).length) return;
    const ok = await action.run(() => campaignsApi.invite(orgId, campaignId, { creator_id: creator.id, proposed_rate: Number(rate), message: message.trim() || null }));
    if (ok) { onInvited(); onClose(); }
  };
  return (
    <Modal open onClose={onClose} title={`Invite ${creator.display_name}`}
      footer={<><Button className="min-h-10" variant="secondary" onClick={onClose}>Cancel</Button><Button className="min-h-10" disabled={action.busy} onClick={send}>{action.busy ? "Sending…" : "Send invitation"}</Button></>}>
      <div className="space-y-3">
        <p className="text-xs text-muted">{FEE_NOTE} The creator sees every fee and has to agree before you can propose them.</p>
        <Field label={`Proposed rate${currency ? ` (${currency})` : ""}`}>
          <Input className="h-10" type="number" inputMode="decimal" min="0" step="0.01" value={rate} onChange={(e) => setRate(e.target.value)} />
          {errors.proposed_rate && <p role="alert" className="mt-1 text-sm text-bad">{errors.proposed_rate}</p>}
        </Field>
        <Field label="Message (optional)"><Textarea value={message} maxLength={500} onChange={(e) => setMessage(e.target.value)} /></Field>
        <ActionError error={action.error} />
      </div>
    </Modal>
  );
}

// Find creators for one campaign. A 409 ("Not available for this brief") shows inline, without saying why.
export default function FindCreators({ orgId, campaignId, currency, onInvited, onClose }) {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [picked, setPicked] = useState(null);
  const res = useResource(() => campaignsApi.search(orgId, campaignId, term), [orgId, campaignId, term]);
  return (
    <Modal open onClose={onClose} title="Find creators" wide footer={<Button className="min-h-10" variant="secondary" onClick={onClose}>Close</Button>}>
      <form role="search" className="mb-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); setTerm(q.trim()); }}>
        <div className="relative min-w-0 flex-1"><Search size={14} className="absolute left-3 top-3 text-faint" /><Input className="h-10 w-full pl-9" aria-label="Search creators" placeholder="Name or handle" value={q} maxLength={80} onChange={(e) => setQ(e.target.value)} /></div>
        <Button className="min-h-10" type="submit" variant="secondary">Search</Button>
      </form>
      <Res res={res} what="creators" isEmpty={(d) => !d.creators.length} empty={{ title: "No creators to invite", text: "Creators you represent, and creators open to campaign invites, appear here." }}>
        {(d) => (
          <ul className="divide-y divide-line" data-testid="creator-search">
            {d.creators.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-2 py-3">
                <div className="min-w-0 flex-1">
                  <p className="break-words font-medium">{c.display_name} <span className="text-sm font-normal text-muted">{c.handle && `@${c.handle}`}</span></p>
                  <p className="text-sm text-muted">{[c.headline, c.city].filter(Boolean).join(" · ")}</p>
                  <div className="mt-1 flex flex-wrap gap-1"><Chip tone={c.relationship === "represented" ? "ok" : "muted"}>{relationshipWord(c.relationship)}</Chip>{(c.matched_genres || []).map((g) => <Chip key={g} tone="accent">{g}</Chip>)}</div>
                </div>
                <Button className="min-h-10" onClick={() => setPicked(c)}>Invite</Button>
              </li>
            ))}
          </ul>
        )}
      </Res>
      {picked && <InviteForm orgId={orgId} campaignId={campaignId} creator={picked} currency={currency} onClose={() => setPicked(null)} onInvited={() => { onInvited(); res.retry(); }} />}
    </Modal>
  );
}
