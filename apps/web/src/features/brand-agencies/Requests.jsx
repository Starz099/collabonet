import { useState } from "react";
import { useApp } from "../../store.jsx";
import { Button, Card, Chip, Select, Toggle } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { ActionError, Resource, useAction } from "../agency/StateViews.jsx";
import { fmtDay } from "../agency/model.js";
import { brandAgencyApi } from "./api.js";
import { PERM } from "./model.js";

function ApproachSwitch({ orgId }) {
  const res = useResource(() => brandAgencyApi.settings(orgId), [orgId]);
  const act = useAction();
  const d = res.data;
  if (res.error || !d) return res.loading ? null : <p role="alert" className="type-body-md text-bad">Could not load the approach setting. <button className="min-h-10 text-on-surface underline underline-offset-2" onClick={res.retry}>Retry</button></p>;
  return (
    <Card className="flex flex-wrap items-center justify-between gap-gutter-md p-gutter-xl">
      <div className="min-w-0 flex-1"><p className="type-title-lg text-on-surface">Accept agency approaches</p>
        <p className="type-body-sm mt-0.5 text-on-surface-variant">{d.can_edit ? "Verified agencies can send you an approach. Nothing starts until you accept." : "Your role cannot change this. Ask an administrator."}</p></div>
      <span className="grid min-h-10 min-w-10 place-items-center"><Toggle checked={!!d.accepts_agency_approaches} disabled={!d.can_edit || act.busy}
        onChange={(v) => act.run(async () => { await brandAgencyApi.setSettings(orgId, v); await res.retry(); })} /></span>
      <div className="w-full"><ActionError error={act.error} /></div>
    </Card>
  );
}

function RequestCard({ orgId, r, members, onDone }) {
  const [owner, setOwner] = useState("");
  const act = useAction();
  const decide = (decision) => act.run(async () => { await brandAgencyApi.decideRequest(orgId, r.id, { decision, ...(decision === "accept" && owner ? { owner_member_id: owner } : {}) }); await onDone(); });
  return (
    <Card className="space-y-gutter-md p-gutter-xl" data-testid="request-card">
      <div className="flex flex-wrap items-center gap-2"><p className="type-title-lg text-on-surface">{r.agency_name}</p><Chip tone="warn">Approach</Chip><span className="type-body-sm text-on-surface-variant">{fmtDay(r.created_at)}</span></div>
      <p className="type-body-md whitespace-pre-line text-on-surface">{r.approach_message}</p>
      {r.agency_lead_name && <p className="type-body-sm text-on-surface-variant">Agency lead: {r.agency_lead_name}</p>}
      <label className="type-label-md block text-on-surface-variant">Your contact for this agency
        <Select className="mt-1 min-h-10" value={owner} onChange={(e) => setOwner(e.target.value)}><option value="">Me</option>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</Select></label>
      <div className="sticky bottom-0 -mx-5 -mb-5 flex flex-wrap gap-gutter-sm border-t border-card-border bg-surface-container-lowest px-5 py-3 sm:static sm:m-0 sm:border-0 sm:p-0">
        <Button className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={() => decide("accept")}>Accept</Button>
        <Button variant="secondary" className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={() => decide("decline")}>Decline</Button>
        <Button variant="danger" className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={() => decide("block")}>Block</Button>
      </div>
      <ActionError error={act.error} />
    </Card>
  );
}

export default function Requests({ orgId, can }) {
  const { state } = useApp();
  const members = (state.members || []).filter((m) => m.status !== "removed");
  const res = useResource(() => brandAgencyApi.requests(orgId), [orgId]);
  return (
    <div className="space-y-gutter-lg">
      {can(PERM.directory) && <ApproachSwitch orgId={orgId} />}
      <Resource res={res} what="agency requests" isEmpty={(d) => !d.requests.length} empty={{ title: "No approaches waiting", text: "When an agency approaches you, it shows up here." }}>
        {(d) => <div className="space-y-gutter-md">{d.requests.map((r) => <RequestCard key={r.id} orgId={orgId} r={r} members={members} onDone={res.retry} />)}</div>}
      </Resource>
    </div>
  );
}
