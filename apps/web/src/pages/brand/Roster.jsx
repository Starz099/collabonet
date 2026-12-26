import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useApp } from "../../store.jsx";
import { outreachChip } from "../../lib/outreach.js";
import { canAny } from "../../lib/perms.js";
import { Button, Modal, PageHeader } from "../../components/ui.jsx";
import { BlockedActions } from "../../components/InviteFlow.jsx";
import RosterTable from "../../features/roster-live/RosterTable.jsx";

// The roster comes from the database (owner, tags, notes, relationship state). Outreach conflicts still go through BlockedActions.
export default function Roster() {
  const { state, session } = useApp();
  const p = session.person;
  const nav = useNavigate();
  const [target, setTarget] = useState(null);
  return (
    <>
      <PageHeader title="Roster" sub="Creators you have worked with, each with its relationship owner. Across branches you see the owner and branch only, never rates or terms." />
      <RosterTable key={session.orgId} orgId={session.orgId} renderExtra={(r) => {
        const chip = outreachChip(state, r.creator_id, p);
        return <>
          {r.thread_id && !r.ended_at && canAny(session, ["org.inbox.messages.send_text"]) && <Button size="sm" variant="secondary" onClick={() => nav(`/brand/inbox/${r.thread_id}`)}>Chat</Button>}
          {!r.ended_at && !chip.mine && ["contacted", "engaged", "unassigned"].includes(chip.kind) && canAny(session, ["org.outreach.claim.take", "org.outreach.handoff.request", "org.outreach.owner.reassign"]) && (
            <Button size="sm" variant="ghost" onClick={() => setTarget(r.creator_id)}>{canAny(session, ["org.outreach.owner.reassign"]) ? "Reassign or ask" : "Ask or request"}</Button>)}
        </>;
      }} />
      <Modal open={!!target} onClose={() => setTarget(null)} title="Relationship owner"><BlockedActions creatorId={target} onDone={() => setTarget(null)} /></Modal>
    </>
  );
}
