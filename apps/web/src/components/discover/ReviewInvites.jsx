import { useEffect, useMemo, useRef, useState } from "react";
import { Timer } from "lucide-react";
import { useApp } from "../../store.jsx";
import { ORG, TODAY, creatorById } from "../../lib/data.js";
import { cooldownBlocks, fmtLong, outreachChip } from "../../lib/outreach.js";
import { brandScope } from "../../lib/scope.js";
import { Button, Chip, Field, Modal, Select, Textarea } from "../ui.jsx";
import { brandMay } from "../../lib/perms.js";
import { BlockedActions, OutreachChip } from "../InviteFlow.jsx";

// Selecting creators claims nothing. Opening this review checks each creator on its own and takes a
// A claim (the company's lock time) on every free one. Blocked creators are listed with the reason and a way to resolve them.
export default function ReviewInvites({ creatorIds, campaign, onClose }) {
  const { state, session, act } = useApp();
  const p = session.person;
  const open = creatorIds.length > 0;
  const [target, setTarget] = useState("");
  const [message, setMessage] = useState("");
  const ran = useRef("");

  const sc = brandScope(state, session);
  const briefs = sc.briefs.filter((b) => b.status === "open");
  const events = sc.events.filter((e) => e.mode === "invite" && ["published", "full"].includes(e.status) && (brandMay(p, "hostEvent") || e.ownerId === p.id));
  const [kind, refId] = target.split(":");
  const titleOf = (id) => [...state.briefs, ...state.events].find((x) => x.id === id)?.title;

  useEffect(() => {
    if (!open) { ran.current = ""; return; }
    const key = creatorIds.join(",");
    if (ran.current === key) return;
    ran.current = key;
    setTarget(campaign && [...briefs, ...events].some((x) => x.id === campaign.id) ? `${campaign.kind}:${campaign.id}` : "");
    setMessage("");
    act("CLAIM_MANY", { creatorIds, refId: campaign?.id });
  }, [open, creatorIds.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps

  const check = state.lastCheck;
  const rows = useMemo(() => creatorIds.map((id) => {
    const claim = state.claims[id];
    const conflict = check?.conflicts.find((c) => c.creatorId === id);
    const claimed = check?.claimed.includes(id);
    const blockedHere = claimed && !!refId && cooldownBlocks(claim, refId);
    const warn = claimed && !blockedHere && claim?.cooldownUntil >= TODAY ? claim : null;
    return { id, claim, claimed, conflict, blockedHere, warn };
  }), [creatorIds.join(","), check, state.claims, refId]); // eslint-disable-line react-hooks/exhaustive-deps

  const sendIds = rows.filter((r) => r.claimed && !r.blockedHere).map((r) => r.id);
  const blocked = rows.filter((r) => r.conflict || r.blockedHere);
  const releaseUnsent = (sent) => rows.filter((r) => r.claimed && !sent.includes(r.id)).forEach((r) => act("RELEASE_CLAIM", { creatorId: r.id }));
  const cancel = () => { releaseUnsent([]); onClose(creatorIds); };
  const send = async () => {
    if (!(await act("SEND_INVITES", { creatorIds: sendIds, kind, refId, message }))) return;
    releaseUnsent(sendIds);
    onClose(creatorIds.filter((id) => !sendIds.includes(id)));
  };
  const minsLeft = (claim) => Math.max(0, Math.round(((claim?.until || 0) - Date.now()) / 60000));

  return (
    <Modal open={open} onClose={cancel} wide title={`Review invites for ${creatorIds.length} creator${creatorIds.length === 1 ? "" : "s"}`}
      footer={<><Button variant="secondary" onClick={cancel}>Cancel and release claims</Button><Button disabled={!target || !sendIds.length} onClick={send}>Send to {sendIds.length} free creator{sendIds.length === 1 ? "" : "s"}</Button></>}>
      <div className="space-y-4">
        <div className="flex items-center gap-2 rounded-lg bg-accent-soft px-3 py-2 text-xs text-accent"><Timer size={13} className="shrink-0" />Free creators are claimed for you for {ORG.claimMinutes} minutes. Cancel, or let the time run out, and the claims are released.</div>
        <Field label="Invite to" hint="Each creator gets one invite from your brand with you as the named contact. Chat opens only if they accept.">
          <Select value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">Choose a brief or event</option>
            {briefs.length > 0 && <optgroup label="Open briefs">{briefs.map((b) => <option key={b.id} value={`brief:${b.id}`}>{b.title} ({b.branch})</option>)}</optgroup>}
            {events.length > 0 && <optgroup label="Invite-only events">{events.map((e) => <option key={e.id} value={`event:${e.id}`}>{e.title} ({e.branch})</option>)}</optgroup>}
          </Select>
        </Field>
        <ul className="divide-y divide-line rounded-lg border border-line">
          {rows.map((r) => {
            const cr = creatorById(r.id);
            const chip = outreachChip(state, r.id, p);
            return (
              <li key={r.id} className="px-3 py-2.5 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium">{cr.name}</span>
                  {r.conflict ? <Chip tone="bad">Blocked: {r.conflict.reason}</Chip>
                    : r.blockedHere ? <Chip tone="bad">Declined {titleOf(r.claim.cooldownRef) || "this"}, cooling down until {fmtLong(r.claim.cooldownUntil)}</Chip>
                    : r.claimed ? <Chip tone="ok">Free{r.claim?.status === "claimed" ? `, claimed for ${minsLeft(r.claim)} min` : ""}</Chip>
                    : <OutreachChip chip={chip} />}
                </div>
                {r.warn && <p className="mt-1.5 text-xs text-warn">Declined {titleOf(r.warn.cooldownRef) || "another brief"} and is cooling down until {fmtLong(r.warn.cooldownUntil)}. A different brief is allowed.</p>}
                {r.blockedHere && <p className="mt-1.5 text-xs text-muted">Pick a different brief or event, or leave this creator out. The claim is released when you cancel.</p>}
                {r.conflict && <details className="mt-2"><summary className="cursor-pointer text-xs text-accent">Resolve</summary><div className="mt-2"><BlockedActions creatorId={r.id} /></div></details>}
              </li>
            );
          })}
        </ul>
        {blocked.length > 0 && <p className="text-xs text-muted">{blocked.length} creator{blocked.length === 1 ? "" : "s"} stay selected in your "resolve" list. The free creators go out now.</p>}
        <Field label="Message (optional)"><Textarea value={message} onChange={(e) => setMessage(e.target.value)} placeholder="A line on why these creators fit" /></Field>
      </div>
    </Modal>
  );
}
