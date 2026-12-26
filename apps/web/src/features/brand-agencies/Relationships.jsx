import { useState } from "react";
import { Link } from "react-router-dom";
import { MessageSquare } from "lucide-react";
import { useApp } from "../../store.jsx";
import { Button, Card, Chip, Modal, Select } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { ActionError, Resource, useAction } from "../agency/StateViews.jsx";
import { fmtDay } from "../agency/model.js";
import { brandAgencyApi } from "./api.js";
import { LINK_TONE, PERM, linkLabel, threadPath } from "./model.js";
import { ReasonDialog } from "./shared.jsx";

function OwnerDialog({ orgId, link, members, onClose, onDone }) {
  const [member, setMember] = useState(link.brand_owner_member_id || members[0]?.id || "");
  const act = useAction();
  return (
    <Modal open onClose={onClose} title={`Brand contact for ${link.agency_name}`}
      footer={<><Button variant="secondary" className="min-h-10" onClick={onClose}>Cancel</Button>
        <Button className="min-h-10" disabled={!member || act.busy} onClick={async () => { if (await act.run(async () => { await brandAgencyApi.setOwner(orgId, link.id, member); await onDone(); })) onClose(); }}>Change contact</Button></>}>
      <label className="block text-sm">Who talks to this agency
        <Select className="mt-1 min-h-10" value={member} onChange={(e) => setMember(e.target.value)}>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</Select></label>
      <div className="mt-2"><ActionError error={act.error} /></div>
    </Modal>
  );
}

function LinkRow({ orgId, link, can, members, onDone }) {
  const [mode, setMode] = useState(null);
  const open = link.status === "linked" || link.status === "requested";
  return (
    <li className="space-y-2 px-4 py-3" data-testid="link-row">
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1"><p className="font-medium">{link.agency_name}</p>
          <p className="text-xs text-muted">{[link.brand_owner_name && `Your contact ${link.brand_owner_name}`, link.ended_at && `Ended ${fmtDay(link.ended_at)}${link.ended_by ? ` by ${link.ended_by}` : ""}`].filter(Boolean).join(" · ") || fmtDay(link.created_at)}</p></div>
        <Chip tone={LINK_TONE[link.status] || "muted"}>{linkLabel(link.status)}</Chip>
      </div>
      {link.status === "blocked" && <p className="text-xs text-muted">This agency is blocked. It cannot approach you or see your briefs.</p>}
      <div className="flex flex-wrap gap-2">
        {link.thread_id && <Link className="inline-flex min-h-10 items-center gap-1 px-2 text-sm text-accent" to={threadPath(link.thread_id)}><MessageSquare size={13} />Thread</Link>}
        {link.status === "linked" && can(PERM.leadChange) && <Button variant="secondary" className="min-h-10" onClick={() => setMode("owner")}>Change contact</Button>}
        {open && can(PERM.linkEnd) && <>
          <Button variant="secondary" className="min-h-10" onClick={() => setMode("end")}>End relationship</Button>
          <Button variant="danger" className="min-h-10" onClick={() => setMode("block")}>Block agency</Button>
        </>}
      </div>
      {mode === "owner" && <OwnerDialog orgId={orgId} link={link} members={members} onClose={() => setMode(null)} onDone={onDone} />}
      <ReasonDialog open={mode === "end" || mode === "block"} onClose={() => setMode(null)} danger cta={mode === "block" ? "Block agency" : "End relationship"}
        title={`${mode === "block" ? "Block" : "End the relationship with"} ${link.agency_name}`}
        text="Open campaigns with this agency end. Deals already signed continue between you and the creator. You confirm this with a fresh verification."
        onSubmit={async (reason) => { await brandAgencyApi.endLink(orgId, link.id, { block: mode === "block", reason }); await onDone(); }} />
    </li>
  );
}

export default function Relationships({ orgId, can, onChanged }) {
  const { state } = useApp();
  const members = (state.members || []).filter((m) => m.status !== "removed");
  const res = useResource(() => brandAgencyApi.links(orgId), [orgId]);
  const done = async () => { await res.retry(); await onChanged?.(); };
  return (
    <section className="space-y-3">
      <h2 className="font-semibold">Relationships</h2>
      <Resource res={res} what="agency relationships" isEmpty={(d) => !d.links.length} empty={{ title: "No relationships yet", text: "Agencies you talk to or work with are listed here." }}>
        {(d) => <Card><ul className="divide-y divide-line">{d.links.map((l) => <LinkRow key={l.id} orgId={orgId} link={l} can={can} members={members} onDone={done} />)}</ul></Card>}
      </Resource>
    </section>
  );
}
