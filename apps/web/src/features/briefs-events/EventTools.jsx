import { useState } from "react";
import { Pencil } from "lucide-react";
import { useApp } from "../../store.jsx";
import { CREATORS } from "../../lib/data.js";
import { Button, Chip, Field, Input, Modal, Select, Textarea } from "../../components/ui.jsx";
import { api, orgPath } from "../company-side/api.js";
import { useResource } from "../team/common.jsx";
import { isPastMoment, nowLocal } from "../../lib/dates.js";
import { EventExtraFields, eventExtrasBody, eventExtrasOf } from "./FindWorkFields.jsx";

const local = (iso) => (iso ? new Date(new Date(iso) - new Date(iso).getTimezoneOffset() * 60000).toISOString().slice(0, 16) : "");
const when = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "");

function useEvent(eventId) {
  const { session } = useApp();
  const base = orgPath(session.orgId);
  const detail = useResource(() => api(`${base}/events/${eventId}`), [eventId, session.orgId]);
  return { base, detail, ...detail };
}

// Edit details and capacity. A published event keeps its time; capacity cannot drop below confirmed guests.
export function EventToolbar({ event }) {
  const { reload } = useApp();
  const { base, detail, data } = useEvent(event.id);
  const [open, setOpen] = useState(false);
  if (!data?.can?.edit || ["cancelled", "ended", "reviewed", "live", "pending_approval"].includes(data.status)) return null;
  return (
    <>
      <Button variant="secondary" onClick={() => setOpen(true)}><Pencil size={14} />Edit event</Button>
      {open && <EventEditor data={data} base={base} onClose={() => setOpen(false)} onSaved={async () => { setOpen(false); detail.retry(); await reload(); }} />}
    </>
  );
}

function EventEditor({ data, base, onClose, onSaved }) {
  const locked = data.status !== "draft";
  const [f, setF] = useState({ title: data.title, description: data.description || "", venue_name: data.venue_name || "", city: data.city || "", starts_at: local(data.starts_at), ends_at: local(data.ends_at), capacity: data.capacity, requires_approval: data.requires_approval });
  const [error, setError] = useState("");
  const [extra, setExtra] = useState(eventExtrasOf(data));
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const save = async () => {
    setError("");
    if (!locked && (isPastMoment(f.starts_at) || isPastMoment(f.ends_at))) { setError("The event cannot start or end in the past."); return; }
    const body = { description: f.description.trim() || null, venue_name: f.venue_name.trim() || null, city: f.city.trim() || null, capacity: Number(f.capacity), ...eventExtrasBody(extra, { locked }) };
    if (!locked) Object.assign(body, { title: f.title, starts_at: new Date(f.starts_at).toISOString(), ends_at: new Date(f.ends_at).toISOString(), requires_approval: data.mode === "walk_in" ? f.requires_approval : false });
    else if (f.title !== data.title) body.title = f.title;
    try { await api(`${base}/events/${data.id}`, "PATCH", body); await onSaved(); } catch (e) { setError(e.message); }
  };
  return (
    <Modal open onClose={onClose} wide title="Edit event" footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!f.title.trim() || Number(f.capacity) < 1} onClick={save}>Save</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Title" className="sm:col-span-2"><Input value={f.title} onChange={(e) => set("title", e.target.value)} /></Field>
        <Field label="Starts" hint={locked ? "Fixed once published." : undefined}><Input type="datetime-local" min={nowLocal()} disabled={locked} value={f.starts_at} onChange={(e) => set("starts_at", e.target.value)} /></Field>
        <Field label="Ends"><Input type="datetime-local" min={f.starts_at || nowLocal()} disabled={locked} value={f.ends_at} onChange={(e) => set("ends_at", e.target.value)} /></Field>
        <Field label="Venue"><Input value={f.venue_name} onChange={(e) => set("venue_name", e.target.value)} /></Field>
        <Field label="City"><Input value={f.city} onChange={(e) => set("city", e.target.value)} /></Field>
        <Field label="Capacity" hint={`${data.confirmed_count} confirmed so far.`}><Input type="number" min={Math.max(1, data.confirmed_count)} value={f.capacity} onChange={(e) => set("capacity", e.target.value)} /></Field>
        {data.mode === "walk_in" && <label className="flex items-center gap-2 pt-6 text-sm"><input type="checkbox" disabled={locked} className="accent-ink" checked={f.requires_approval} onChange={(e) => set("requires_approval", e.target.checked)} />Host approves each walk-in</label>}
        <Field label="Description" className="sm:col-span-2"><Textarea value={f.description} onChange={(e) => set("description", e.target.value)} /></Field>
        <EventExtraFields value={extra} onChange={setExtra} locked={locked} />
      </div>
      {error && <p role="alert" className="mt-3 text-sm text-bad">{error}</p>}
    </Modal>
  );
}

// Invite list, attendance and the paid deal, each shown only when the member holds its sub-permission.
export function EventPanels({ eventId }) {
  const { base, detail, data } = useEvent(eventId);
  const [error, setError] = useState("");
  if (!data) return null;
  const act = (job) => async () => { setError(""); try { await job(); detail.retry(); } catch (e) { setError(e.message); } };
  const started = new Date(data.starts_at) <= new Date();
  const guests = data.registrations.filter((r) => ["confirmed", "attended", "no_show"].includes(r.status));
  return (
    <div className="space-y-5 lg:col-span-2">
      {error && <p role="alert" className="text-sm text-bad">{error}</p>}
      {data.can.invite && <InviteList base={base} data={data} act={act} />}
      {data.can.attendance && (
        <section className="rounded-xl border border-line p-5">
          <p className="text-sm font-medium">Attendance</p>
          {!started && <p className="mt-1 text-xs text-muted">Opens when the event starts ({when(data.starts_at)}).</p>}
          {guests.length === 0 ? <p className="mt-2 text-sm text-muted">No confirmed guests yet.</p> : (
            <ul className="mt-2 divide-y divide-line text-sm">{guests.map((r) => (
              <li key={r.id} className="flex items-center gap-3 py-2"><span className="flex-1">{r.creator_name}</span>
                <Chip tone={r.status === "attended" ? "ok" : r.status === "no_show" ? "bad" : "muted"}>{r.status.replace("_", " ")}</Chip>
                <Button size="sm" variant="secondary" disabled={!started || r.status === "attended"} onClick={act(() => api(`${base}/events/${eventId}/registrations/${r.id}/attendance`, "POST", { status: "attended" }))}>Attended</Button>
                <Button size="sm" variant="ghost" disabled={!started || r.status === "no_show"} onClick={act(() => api(`${base}/events/${eventId}/registrations/${r.id}/attendance`, "POST", { status: "no_show" }))}>No-show</Button>
              </li>))}</ul>)}
        </section>
      )}
      {data.is_paid && (data.can.attach_deal || data.deals.length > 0) && <PaidDeals base={base} data={data} act={act} />}
    </div>
  );
}

function InviteList({ base, data, act }) {
  const [creator, setCreator] = useState("");
  const live = data.invitees.filter((i) => !["withdrawn", "declined", "expired"].includes(i.status));
  const options = CREATORS.filter((c) => !live.some((i) => i.creator_id === c.id));
  const canInvite = ["published", "full"].includes(data.status);
  return (
    <section className="rounded-xl border border-line p-5">
      <p className="text-sm font-medium">Invite list</p>
      {live.length === 0 ? <p className="mt-2 text-sm text-muted">Nobody invited yet.</p> : (
        <ul className="mt-2 divide-y divide-line text-sm">{live.map((i) => (
          <li key={i.id} className="flex items-center gap-3 py-2"><span className="flex-1">{i.creator_name} <span className="text-xs text-faint">@{i.handle}</span></span><Chip tone="muted">{i.status}</Chip>
            {["invited", "held"].includes(i.status) && <Button size="sm" variant="ghost" onClick={act(() => api(`${base}/events/${data.id}/invitees/${i.id}`, "DELETE"))}>Remove</Button>}</li>))}</ul>)}
      <div className="mt-3 flex gap-2">
        <Select className="flex-1" value={creator} disabled={!canInvite} onChange={(e) => setCreator(e.target.value)} aria-label="Creator to invite"><option value="">{canInvite ? "Choose a creator" : "Publish the event to invite"}</option>{options.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>
        <Button disabled={!creator} onClick={act(async () => { await api(`${base}/events/${data.id}/invitees`, "POST", { creator_id: creator }); setCreator(""); })}>Invite</Button>
      </div>
      <p className="mt-1 text-[11px] text-faint">Inviting claims the creator for you. A colleague who already owns the relationship blocks the invite.</p>
    </section>
  );
}

function PaidDeals({ base, data, act }) {
  const candidates = useResource(() => (data.can.attach_deal ? api(`${base}/events/${data.id}/deal-candidates`) : Promise.resolve({ deals: [] })), [data.id, data.deals.length]);
  const [deal, setDeal] = useState("");
  return (
    <section className="rounded-xl border border-line p-5">
      <p className="text-sm font-medium">Paid participation</p>
      {data.deals.length === 0 ? <p className="mt-2 text-sm text-muted">No deal attached yet.</p> : (
        <ul className="mt-2 divide-y divide-line text-sm">{data.deals.map((d) => (
          <li key={d.id} className="flex items-center gap-3 py-2"><span className="flex-1">{d.title} <span className="text-xs text-faint">{d.deal_number} for {d.creator_name}</span></span><Chip tone="muted">{d.status.replace("_", " ")}</Chip>
            {data.can.attach_deal && <Button size="sm" variant="ghost" onClick={act(() => api(`${base}/events/${data.id}/deals/${d.id}`, "DELETE"))}>Detach</Button>}</li>))}</ul>)}
      {data.can.attach_deal && (
        <div className="mt-3 flex gap-2">
          <Select className="flex-1" value={deal} onChange={(e) => setDeal(e.target.value)} aria-label="Deal to attach"><option value="">Choose a deal of a confirmed guest</option>{(candidates.data?.deals || []).map((d) => <option key={d.id} value={d.id}>{d.title} ({d.creator_name})</option>)}</Select>
          <Button disabled={!deal} onClick={act(async () => { await api(`${base}/events/${data.id}/deals`, "POST", { deal_id: deal }); setDeal(""); })}>Attach deal</Button>
        </div>)}
    </section>
  );
}
