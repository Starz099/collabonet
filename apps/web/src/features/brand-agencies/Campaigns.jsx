import { useState } from "react";
import { Link } from "react-router-dom";
import { MessageSquare } from "lucide-react";
import { Button, Card, Chip } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { Resource } from "../agency/StateViews.jsx";
import { brandAgencyApi } from "./api.js";
import { PERM, threadPath } from "./model.js";
import { FeeBlock, ReasonDialog, THREAD_LINK } from "./shared.jsx";
import { FeeChangeCard } from "./Pitches.jsx";
import Relationships from "./Relationships.jsx";

function CampaignCard({ orgId, p, can, onDone }) {
  const [ending, setEnding] = useState(false);
  return (
    <Card className="space-y-gutter-md p-gutter-xl" data-testid="campaign-card">
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1"><p className="type-title-lg text-on-surface">{p.brief_title}</p><p className="type-body-sm text-on-surface-variant">{p.agency_name}</p></div>
        <Chip tone="ok">Active</Chip>
      </div>
      <p className="type-body-md text-on-surface-variant">{p.approved_count} approved, {p.open_count} waiting on creators or you, of {p.required_creator_count} needed.</p>
      <FeeBlock row={p} />
      <FeeChangeCard orgId={orgId} pitch={p} onDone={onDone} canDecide={can(PERM.pitchDecide)} />
      <div className="flex flex-wrap items-center gap-2">
        {p.thread_id && <Link className={THREAD_LINK} to={threadPath(p.thread_id)}><MessageSquare size={16} />Open the thread with {p.agency_name}</Link>}
        {can(PERM.mandateEnd) && <Button variant="danger" className="min-h-10" onClick={() => setEnding(true)}>End campaign</Button>}
      </div>
      <ReasonDialog open={ending} onClose={() => setEnding(false)} title={`End the campaign with ${p.agency_name}`} cta="End campaign" danger
        text="Creators who are not yet approved are told it ended. Deals already created continue between you and the creator, and the agency keeps a read-only record."
        onSubmit={async (reason) => { await brandAgencyApi.endMandate(p.id, reason); await onDone(); }} />
    </Card>
  );
}

export default function Campaigns({ orgId, can }) {
  const res = useResource(() => brandAgencyApi.pitches(orgId, "active"), [orgId]);
  return (
    <div className="space-y-gutter-xl">
      <section className="space-y-gutter-md">
        <h2 className="type-title-lg text-on-surface">Live campaigns</h2>
        <Resource res={res} what="campaigns" isEmpty={(d) => !d.pitches.length} empty={{ title: "No live campaigns", text: "Award an agency pitch to start a campaign." }}>
          {(d) => <div className="space-y-gutter-md">{d.pitches.map((p) => <CampaignCard key={p.id} orgId={orgId} p={p} can={can} onDone={res.retry} />)}</div>}
        </Resource>
      </section>
      <Relationships orgId={orgId} can={can} onChanged={res.retry} />
    </div>
  );
}
