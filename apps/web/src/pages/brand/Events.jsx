import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Plus } from "lucide-react";
import { useApp } from "../../store.jsx";
import { CREATORS, ORG, TODAY, creatorById, fmtDate } from "../../lib/data.js";
import { brandScope } from "../../lib/scope.js";
import { isPastDay, today } from "../../lib/dates.js";
import { authorize, brandMay, canAny } from "../../lib/perms.js";
import { outreachChip } from "../../lib/outreach.js";
import { Button, Card, Chip, Confirm, Empty, Field, Input, Modal, PageHeader, Row, Select, Tabs, Textarea, Toggle } from "../../components/ui.jsx";
import { StatusChip } from "../../components/bits.jsx";
import { BulkInviteModal, OutreachChip } from "../../components/InviteFlow.jsx";
import { ProposeContract } from "../../components/TermsForm.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";
import { EventPanels, EventToolbar } from "../../features/briefs-events/EventTools.jsx";
import { EventExtraFields, eventExtrasBody, eventExtrasOf } from "../../features/briefs-events/FindWorkFields.jsx";

const eventTone = { draft: "muted", pending_approval: "warn", published: "ok", full: "info", live: "accent", ended: "muted", cancelled: "bad" };
const shown = (e) => (["published", "full"].includes(e.status) ? (e.date < TODAY ? "ended" : e.date === TODAY ? "live" : e.status) : e.status);
// The server count covers everyone, including attendees a creator cannot see.
export const confirmed = (e) => (typeof e.confirmedCount === "number" ? e.confirmedCount : e.attendees.filter((a) => a.status === "confirmed").length);

function EventEditor({ open, onClose }) {
  const { act, session, lastError } = useApp();
  const p = session.person;
  const [f, setF] = useState({ title: "", mode: "walkin", date: "", venue: "", capacity: 20, approval: false, paid: false, description: "", branch: p.branch || ORG.branches[0] || "" });
  const [extra, setExtra] = useState(eventExtrasOf());
  const [saving, setSaving] = useState({ busy: false, error: "" });
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  // Close only once the draft is saved; on failure keep the form and say why.
  const save = async () => {
    setSaving({ busy: true, error: "" });
    const saved = await act("EVENT_SAVE", { event: { ...f, capacity: Number(f.capacity), extra: eventExtrasBody(extra) } });
    setSaving({ busy: false, error: saved ? "" : lastError() || "The event was not saved. Check the fields and try again." });
    if (saved) onClose();
  };
  return (
    <Modal open={open} onClose={onClose} wide title="New event" footer={<>{saving.error && <span role="alert" className="mr-auto text-xs text-bad">{saving.error}</span>}<Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!f.title || !f.date || isPastDay(f.date) || !f.venue || saving.busy} onClick={save}>{saving.busy ? "Saving..." : "Save draft"}</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Title" className="sm:col-span-2"><Input value={f.title} onChange={(e) => set("title", e.target.value)} /></Field>
        <Field label="Mode" hint={f.mode === "walkin" ? "Listed in Find Work. Creators tap Join." : "Not listed. Only invitees see it."}><Select value={f.mode} onChange={(e) => set("mode", e.target.value)}><option value="walkin">Walk-in (open)</option><option value="invite">Invite-only</option></Select></Field>
        <Field label="Capacity"><Input type="number" min={1} value={f.capacity} onChange={(e) => set("capacity", e.target.value)} /></Field>
        <Field label="Date"><Input type="date" min={today()} value={f.date} onChange={(e) => set("date", e.target.value)} /></Field>
        <Field label="Venue"><Input value={f.venue} onChange={(e) => set("venue", e.target.value)} /></Field>
        <Field label="Description" className="sm:col-span-2"><Textarea value={f.description} onChange={(e) => set("description", e.target.value)} /></Field>
        {f.mode === "walkin" && <label className="flex items-center gap-3 text-sm"><Toggle checked={f.approval} onChange={(v) => set("approval", v)} />Host approves each walk-in</label>}
        <label className="flex items-center gap-3 text-sm"><Toggle checked={f.paid} onChange={(v) => set("paid", v)} />Paid participation (attach a deal)</label>
        {p.scope === "org" && <Field label="Branch"><Select value={f.branch} onChange={(e) => set("branch", e.target.value)}>{ORG.branches.map((b) => <option key={b}>{b}</option>)}</Select></Field>}
        <EventExtraFields value={extra} onChange={setExtra} />
      </div>
    </Modal>
  );
}

export function EventList() {
  const { state, session } = useApp();
  const p = session.person;
  const [edit, setEdit] = useState(false);
  const list = brandScope(state, session).events;
  return (
    <>
      <PageHeader title="Events" sub="Host walk-in or invite-only events. Marketing drafts, a Branch Manager or above publishes." actions={brandMay(p, "draftBrief") && <Button onClick={() => setEdit(true)}><Plus size={15} />New event</Button>} />
      {list.length === 0 ? <Empty title="No events in this view" /> : (
        <div className="grid gap-4 md:grid-cols-2">
          {list.map((e, i) => (
            <BlurFade key={e.id} delay={i * 0.04}>
              <Link to={`/brand/events/${e.id}`}>
                <Card className="lift h-full p-5">
                  <div className="flex items-start justify-between gap-2"><h3 className="font-medium">{e.title}</h3><Chip tone={eventTone[shown(e)]}>{shown(e).replace("_", " ")}</Chip></div>
                  <p className="mt-1 text-sm text-muted">{e.venue}</p>
                  <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted"><Chip tone={e.mode === "walkin" ? "info" : "muted"}>{e.mode === "walkin" ? "Walk-in" : "Invite-only"}</Chip><span>{fmtDate(e.date)}</span><span>{confirmed(e)} of {e.capacity} confirmed</span><span>{e.branch}</span><span>Owner {e.ownerName}</span></div>
                </Card>
              </Link>
            </BlurFade>
          ))}
        </div>
      )}
      <EventEditor open={edit} onClose={() => setEdit(false)} />
    </>
  );
}

export function EventDetail() {
  const { id } = useParams();
  const { state, session, act } = useApp();
  const nav = useNavigate();
  const p = session.person;
  const e = state.events.find((x) => x.id === id);
  const [tab, setTab] = useState("people");
  const [cancel, setCancel] = useState(false);
  const [pick, setPick] = useState(false);
  const [sel, setSel] = useState([]);
  const [bulk, setBulk] = useState(false);
  const [propose, setPropose] = useState(null);
  if (!e) return <Empty title="Event not found" />;
  const own = canAny(session, ["org.events.event.publish", "org.events.invitees.edit", "org.events.draft.edit"]) || e.ownerId === p.id;
  const isOwner = !!session.workspace?.owner;
  const canPublishEvent = (e.status === "draft" || (e.status === "pending_approval" && isOwner)) && (canAny(session, ["org.events.event.publish"]) || (canAny(session, ["org.events.draft.edit"]) && e.ownerId === p.id));
  const invites = state.invites.filter((i) => i.refId === e.id);
  const thread = (cid) => state.threads.find((t) => t.creatorId === cid && t.source?.refId === e.id);
  const candidates = CREATORS.filter((c) => !invites.some((i) => i.creatorId === c.id && ["invited", "accepted"].includes(i.status)));

  return (
    <>
      <PageHeader
        back={<Link to="/brand/events" className="mb-2 inline-flex items-center gap-1 text-xs text-muted hover:text-ink"><ArrowLeft size={12} />Events</Link>}
        title={e.title} sub={`${e.venue} · ${fmtDate(e.date)} · ${e.mode === "walkin" ? "Walk-in" : "Invite-only"} · ${confirmed(e)} of ${e.capacity} confirmed`}
        actions={<>
          <Chip tone={eventTone[shown(e)]}>{shown(e).replace("_", " ")}</Chip>
          <EventToolbar event={e} />
          {canPublishEvent && own && <Button onClick={() => act("EVENT_PUBLISH", { eventId: e.id })}>{canAny(session, ["org.events.event.publish"]) ? "Publish" : "Request approval to publish"}</Button>}
          {e.mode === "invite" && ["published", "full"].includes(e.status) && brandMay(p, "claimInvite") && own && <Button variant="secondary" onClick={() => setPick(true)}>Invite creators</Button>}
          {["published", "full"].includes(e.status) && canAny(session, ["org.events.event.cancel"]) && <Button variant="danger" onClick={() => setCancel(true)}>Cancel event</Button>}
        </>}
      />
      {e.status === "pending_approval" && <p className="mb-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-warn">Waiting for a Branch Manager or above to publish. Find it in Approvals.</p>}
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "people", label: "Attendees & invitees", count: e.attendees.length + invites.length }, { key: "overview", label: "Overview" }]} />
      {tab === "overview" ? (
        <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
          <Card className="p-5 text-sm">{e.description}</Card>
          <Card className="divide-y divide-line px-5 py-2"><Row label="Capacity">{e.capacity}</Row><Row label="Walk-in approval">{e.mode === "walkin" ? (e.approval ? "Host approves" : "Instant until full") : "n/a"}</Row><Row label="Paid participation">{e.paid ? "Deal attached" : "Attendance record only"}</Row></Card>
          <EventPanels eventId={e.id} />
        </div>
      ) : (e.attendees.length + invites.length) === 0 ? <Empty title="Nobody yet" text={e.mode === "walkin" ? "Walk-in creators appear here once the event is published." : "Invite creators. The outreach check runs on each one."} /> : (
        <Card className="divide-y divide-line">
          {e.attendees.map((a) => {
            const t = thread(a.creatorId);
            return (
              <div key={a.creatorId} className="flex flex-wrap items-center gap-3 px-5 py-4">
                <div className="flex-1"><p className="text-sm font-medium">{creatorById(a.creatorId).name}</p><p className="text-xs text-muted">{a.via === "walkin" ? "Walk-in" : "Accepted invite"}</p></div>
                <StatusChip status={a.status} />
                {a.status === "pending" && e.canDecideWalkins && <><Button size="sm" onClick={() => act("EVENT_DECIDE", { eventId: e.id, creatorId: a.creatorId, approve: true })}>Approve</Button><Button size="sm" variant="secondary" onClick={() => act("EVENT_DECIDE", { eventId: e.id, creatorId: a.creatorId, approve: false })}>Reject</Button></>}
                {a.status === "confirmed" && t && <><Button size="sm" variant="secondary" onClick={() => nav(`/brand/inbox/${t.id}`)}>Open chat</Button>{e.paid && authorize(state, session, { type: "DEAL_CREATE", threadId: t.id }).ok && <Button size="sm" onClick={() => setPropose(t)}>Open deal room</Button>}</>}
              </div>
            );
          })}
          {invites.filter((i) => i.status !== "accepted").map((i) => (
            <div key={i.id} className="flex items-center gap-3 px-5 py-4">
              <div className="flex-1"><p className="text-sm font-medium">{creatorById(i.creatorId).name}</p><p className="text-xs text-muted">Invited by {i.fromName}, {i.branch}</p></div>
              <StatusChip status={i.status} />
              {i.status === "invited" && own && <Button size="sm" variant="secondary" onClick={() => act("INVITE_WITHDRAW", { inviteId: i.id })}>Withdraw</Button>}
            </div>
          ))}
        </Card>
      )}
      <Confirm open={cancel} onClose={() => setCancel(false)} danger title="Cancel this event?" text="Attendees are notified and pending invites expire." cta="Cancel event" onConfirm={() => act("EVENT_CANCEL", { eventId: e.id })} />
      <Modal open={pick} onClose={() => setPick(false)} wide title="Choose invitees" footer={<><Button variant="secondary" onClick={() => setPick(false)}>Cancel</Button><Button disabled={!sel.length} onClick={() => { setPick(false); setBulk(true); }}>Check {sel.length} creators</Button></>}>
        <ul className="divide-y divide-line">
          {candidates.map((c) => <li key={c.id} className="flex items-center gap-3 py-2.5 text-sm"><input type="checkbox" className="accent-ink" checked={sel.includes(c.id)} onChange={() => setSel((x) => (x.includes(c.id) ? x.filter((i) => i !== c.id) : [...x, c.id]))} /><span className="flex-1 font-medium">{c.name}</span><OutreachChip chip={outreachChip(state, c.id, p)} /></li>)}
        </ul>
      </Modal>
      <BulkInviteModal creatorIds={bulk ? sel : []} presetEventId={e.id} onClose={() => { setBulk(false); setSel([]); }} />
      <ProposeContract thread={propose} onClose={() => setPropose(null)} />
    </>
  );
}
