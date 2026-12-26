import { useEffect, useMemo, useRef, useState } from "react";
import { Lock, Timer } from "lucide-react";
import { useApp } from "../store.jsx";
import { outreachChip, canSendOutreach, cooldownBlocks, fmtLong } from "../lib/outreach.js";
import { brandScope } from "../lib/scope.js";
import { canAny } from "../lib/perms.js";
import { ORG, TODAY, creatorById } from "../lib/data.js";
import { Button, Chip, Field, Modal, Select, Textarea } from "./ui.jsx";

const toneOf = { ok: "ok", warn: "warn", info: "info", muted: "muted" };
// Long labels (for example a cooldown with a brief title) wrap inside the card instead of running out of it.
export const OutreachChip = ({ chip }) => <Chip tone={toneOf[chip.tone] || "muted"} className="max-w-full whitespace-normal rounded-xl text-left leading-snug">{chip.label}</Chip>;

// What a blocked colleague can do: ask, request handoff, ask for delegation, get notified.
export function BlockedActions({ creatorId, onDone, initialMode = "ask" }) {
  const { state, session, act } = useApp();
  const p = session.person;
  const chip = outreachChip(state, creatorId, p);
  const [mode, setMode] = useState(initialMode === "handoff" && chip.kind === "manager" ? "delegation" : initialMode);
  const [reason, setReason] = useState("");
  const [to, setTo] = useState("");
  const scope = brandScope(state, session);
  const briefs = scope.briefs.filter((b) => b.status === "open");
  const campaigns = [
    ...briefs.map((b) => ({ id: b.id, target: "brief", title: b.title, branch: b.branch })),
    ...scope.events.filter((e) => e.mode === "invite" && ["published", "full"].includes(e.status)).map((e) => ({ id: e.id, target: "event", title: e.title, branch: e.branch })),
  ];
  const managerOnly = chip.kind === "manager";
  const delegate = (c) => { act("REQUEST_HANDOFF", { creatorId, mode: "delegation", target: c.target, campaignId: c.id, reason }); onDone?.(); };
  const canForce = canAny(session, ["org.outreach.owner.reassign"]);
  const unassigned = chip.kind === "unassigned";

  if (chip.kind === "cooldown") return <p className="text-sm text-muted">{chip.label}. {chip.note}</p>;
  return (
    <div className="space-y-3">
      {unassigned ? (
        <p className="text-sm text-muted">{chip.claim.ownerName ? <><b className="text-ink">{chip.claim.ownerName}</b> was offboarded, so this </> : "This "}relationship is in the reassignment queue. {canForce ? "Pick the colleague who takes it over." : chip.note}</p>
      ) : (
        <>
          {managerOnly
            ? <p className="text-sm text-muted"><b className="text-ink">{chip.ownerName}</b>, {chip.branch}, already talks to this creator&apos;s manager about another creator. Delegation lets you reach them for one campaign.</p>
            : <p className="text-sm text-muted">The owner is <b className="text-ink">{chip.claim.ownerName}</b>{chip.claim.branch ? `, ${chip.claim.branch}` : ""}. Only the owner sends outreach, so the creator hears one voice. The conflict stays internal.</p>}
          <Field label="What do you need?">
            <Select value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="ask">Ask the owner</option>
              {!managerOnly && <option value="handoff">Request a handoff</option>}
              <option value="delegation">Ask for delegation (one brief)</option>
              <option value="notify">Notify me when free</option>
            </Select>
          </Field>
          {mode === "delegation" && (
            <div>
              <p className="mb-1.5 text-xs font-medium text-muted">One click sends the request. Pick the campaign.</p>
              <div className="flex flex-wrap gap-2">
                {campaigns.map((c) => <Button key={c.id} size="sm" variant="secondary" onClick={() => delegate(c)}>{c.title} ({c.branch})</Button>)}
                {!campaigns.length && <span className="text-sm text-muted">You have no open brief or event.</span>}
              </div>
            </div>
          )}
          {mode !== "notify" && <Field label={mode === "delegation" ? "Reason (optional)" : "Reason"}><Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why you need this creator, in a sentence" /></Field>}
          {mode !== "delegation" && (
            <div className="flex gap-2">
              <Button size="sm" disabled={mode !== "notify" && !reason.trim()} onClick={() => { act("REQUEST_HANDOFF", { creatorId, mode, reason }); onDone?.(); }}>
                {mode === "notify" ? "Notify me" : "Send"}
              </Button>
            </div>
          )}
        </>
      )}
      {canForce && (
        <div className="border-t border-line pt-3">
          <p className="mb-1.5 text-xs font-medium text-muted">Manager override (logged)</p>
          <div className="flex gap-2">
            <Select value={to} onChange={(e) => setTo(e.target.value)} className="h-8 text-[13px]"><option value="">Reassign to...</option>{state.members.filter((x) => x.status === "active" && x.id !== chip.claim.ownerId).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</Select>
            <Button size="sm" variant="secondary" disabled={!to} onClick={() => { act("FORCE_REASSIGN", { creatorId, toPersonId: to }); onDone?.(); }}>Reassign</Button>
          </div>
        </div>
      )}
    </div>
  );
}

// Single invite: claim first (the company's soft lock), then compose and send.
export function InviteModal({ creatorId, onClose, presetKind, presetRef }) {
  const { state, session, act } = useApp();
  const p = session.person;
  const open = !!creatorId;
  const claimed = useRef(null);
  useEffect(() => {
    if (!open) { claimed.current = null; return; }
    if (claimed.current === creatorId) return;
    claimed.current = creatorId;
    // A strict manager lock would only refuse the claim: show the delegation options instead.
    const before = outreachChip(state, creatorId, p);
    if (!(before.kind === "manager" && !before.canClaim)) act("CLAIM", { creatorId, kind: presetKind, refId: presetRef || undefined });
  }, [open, creatorId]); // eslint-disable-line react-hooks/exhaustive-deps

  const sc = brandScope(state, session);
  const briefs = sc.briefs.filter((b) => b.status === "open");
  const events = sc.events.filter((e) => e.mode === "invite" && ["published", "full"].includes(e.status) && (canAny(session, ["org.events.event.publish", "org.events.invitees.edit"]) || e.ownerId === p.id));
  const [target, setTarget] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => { setTarget(presetRef ? `${presetKind}:${presetRef}` : ""); setMessage(""); }, [creatorId, presetKind, presetRef]);

  if (!open) return null;
  const cr = creatorById(creatorId);
  const chip = outreachChip(state, creatorId, p);
  const holding = chip.mine || canSendOutreach(state, creatorId, p, target.split(":")[1]);
  const [kind, refId] = target.split(":");

  const close = () => { act("RELEASE_CLAIM", { creatorId }); onClose(); };
  // A decline cools down one brief or event, not the whole brand (unless the creator chose that).
  const cd = chip.claim?.cooldownUntil >= TODAY ? chip.claim : null;
  const cdBlocks = !!cd && !!refId && cooldownBlocks(cd, refId);
  const cdTitle = cd && [...state.briefs, ...state.events].find((x) => x.id === cd.cooldownRef)?.title;
  return (
    <Modal open title={`Invite ${cr.name}`} onClose={close} wide={!holding}
      footer={holding && <><Button variant="secondary" onClick={close}>Cancel</Button><Button disabled={!target || cdBlocks} onClick={async () => { if (await act("SEND_INVITES", { creatorIds: [creatorId], kind, refId, message })) onClose(); }}>Send invite</Button></>}>
      {holding ? (
        <div className="space-y-4">
          <div className="flex items-center gap-2 rounded-lg bg-accent-soft px-3 py-2 text-xs text-accent"><Timer size={13} /> You hold the claim for {ORG.claimMinutes} minutes. It becomes an engagement when the invite is sent.</div>
          <Field label="Invite to" hint={`The creator gets one invite from ${ORG.name} with you as the named contact. Chat opens only if they accept.`}>
            <Select value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="">Choose a brief or event</option>
              {briefs.length > 0 && <optgroup label="Open briefs">{briefs.map((b) => <option key={b.id} value={`brief:${b.id}`}>{b.title} ({b.branch})</option>)}</optgroup>}
              {events.length > 0 && <optgroup label="Invite-only events">{events.map((e) => <option key={e.id} value={`event:${e.id}`}>{e.title} ({e.branch})</option>)}</optgroup>}
            </Select>
          </Field>
          {chip.claim.managerContact && <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-warn">{chip.claim.managerContact.ownerName}, {chip.claim.managerContact.branch}, is already in contact with this creator&apos;s manager.</p>}
          {cd && refId && (
            <p className={`rounded-lg border px-3 py-2 text-xs ${cdBlocks ? "border-red-200 bg-red-50 text-bad" : "border-amber-200 bg-amber-50 text-warn"}`}>
              {cdBlocks ? `${cr.name} declined ${cdTitle || "this"} and is cooling down until ${fmtLong(cd.cooldownUntil)}. Pick another brief or event.` : `${cr.name} declined ${cdTitle || "another brief"} and is cooling down until ${fmtLong(cd.cooldownUntil)}. A different brief is allowed, but expect a cautious reply.`}
            </p>
          )}
          <Field label="Message (optional)"><Textarea value={message} onChange={(e) => setMessage(e.target.value)} placeholder="A line on why this creator fits" /></Field>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex items-center gap-2"><Lock size={14} className="text-muted" /><OutreachChip chip={chip} /></div>
          <BlockedActions creatorId={creatorId} onDone={onClose} />
        </div>
      )}
    </Modal>
  );
}

// Bulk invites to an invite-only event: the check runs on every invitee, conflicts are listed, free ones go out.
export function BulkInviteModal({ creatorIds, onClose, presetEventId = "" }) {
  const { state, session, act } = useApp();
  const p = session.person;
  const [eventId, setEventId] = useState(presetEventId);
  useEffect(() => { if (presetEventId) setEventId(presetEventId); }, [presetEventId]);
  const [checked, setChecked] = useState(false);
  const events = brandScope(state, session).events.filter((e) => e.mode === "invite" && ["published", "full"].includes(e.status) && (canAny(session, ["org.events.event.publish", "org.events.invitees.edit"]) || e.ownerId === p.id));
  useEffect(() => { setChecked(false); }, [creatorIds.join(",")]);
  const check = state.lastCheck;
  const free = useMemo(() => (checked && check ? check.claimed.filter((id) => creatorIds.includes(id)) : []), [checked, check, creatorIds]);
  const conflicts = useMemo(() => (checked && check ? check.conflicts.filter((c) => creatorIds.includes(c.creatorId)) : []), [checked, check, creatorIds]);
  return (
    <Modal open={creatorIds.length > 0} onClose={onClose} wide title={`Invite ${creatorIds.length} creators to an event`}
      footer={<><Button variant="secondary" onClick={onClose}>Close</Button>{checked ? <Button disabled={!eventId || !free.length} onClick={async () => { if (await act("SEND_INVITES", { creatorIds: free, kind: "event", refId: eventId })) onClose(); }}>Send to {free.length} free creator{free.length === 1 ? "" : "s"}</Button> : <Button onClick={async () => { if (await act("CLAIM_MANY", { creatorIds, kind: "event", refId: eventId || undefined })) setChecked(true); }}>Run outreach check</Button>}</>}>
      <div className="space-y-4">
        <Field label="Invite-only event"><Select value={eventId} onChange={(e) => setEventId(e.target.value)}><option value="">Choose an event</option>{events.map((e) => <option key={e.id} value={e.id}>{e.title} ({e.branch})</option>)}</Select></Field>
        <ul className="divide-y divide-line rounded-lg border border-line">
          {creatorIds.map((id) => {
            const chip = outreachChip(state, id, p);
            const conflict = conflicts.find((c) => c.creatorId === id);
            return (
              <li key={id} className="px-3 py-2.5 text-sm">
                <div className="flex items-center justify-between gap-2"><span className="font-medium">{creatorById(id).name}</span>{checked ? (conflict ? <Chip tone="bad">Conflict: {conflict.reason}</Chip> : <Chip tone="ok">Free, claimed for you</Chip>) : <OutreachChip chip={chip} />}</div>
                {conflict && <details className="mt-2"><summary className="cursor-pointer text-xs text-muted">Resolve</summary><div className="mt-2"><BlockedActions creatorId={id} /></div></details>}
              </li>
            );
          })}
        </ul>
        <p className="text-xs text-muted">Selecting many creators runs the check on each one. Conflicts must be resolved first. The free creators go out.</p>
      </div>
    </Modal>
  );
}
