import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useApp } from "../../store.jsx";
import { CREATORS, fmtDate } from "../../lib/data.js";
import { outreachChip } from "../../lib/outreach.js";
import { inBranch } from "../../lib/scope.js";
import { canAny } from "../../lib/perms.js";
import { Avatar, Button, Card, Empty, Modal, PageHeader } from "../../components/ui.jsx";
import { BlockedActions, OutreachChip } from "../../components/InviteFlow.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";

export default function Roster() {
  const { state, session } = useApp();
  const p = session.person;
  const nav = useNavigate();
  const [target, setTarget] = useState(null);
  const rows = CREATORS.map((c) => ({ c, chip: outreachChip(state, c.id, p), claim: state.claims[c.id] }))
    .filter(({ c, claim }) => (["engaged"].includes(claim.status) || claim.lastOwner || state.deals.some((d) => d.creatorId === c.id)) && (!claim.branch && !claim.lastBranch ? true : inBranch(session, claim.branch || claim.lastBranch) || p.scope === "org"));
  return (
    <>
      <PageHeader title="Roster" sub="Creators you have worked with, each with its relationship owner. Across branches you see the owner and branch only, never rates or terms." />
      {rows.length === 0 ? <Empty title="No creators yet" text="Accepted creators appear here." /> : (
        <Card className="divide-y divide-line">
          {rows.map(({ c, chip, claim }, i) => {
            const th = state.threads.find((t) => t.creatorId === c.id && !t.kind);
            const deals = state.deals.filter((d) => d.creatorId === c.id).length;
            return (
              <BlurFade key={c.id} delay={i * 0.03}>
                <div className="flex flex-wrap items-center gap-4 px-5 py-4">
                  <Avatar name={c.name} />
                  <div className="min-w-0 flex-1"><p className="text-sm font-medium">{c.name}</p><p className="text-xs text-muted">{c.handle} · {deals} deal{deals === 1 ? "" : "s"}{claim.watchers?.length ? ` · watching: ${claim.watchers.join(", ")}` : ""}</p></div>
                  <OutreachChip chip={chip} />
                  {claim.lastOwner && chip.kind === "past" && <span className="text-xs text-muted">Preferred contact for 90 days: {claim.lastOwner}</span>}
                  {chip.kind === "cooldown" && <span className="text-xs text-muted">until {fmtDate(claim.cooldownUntil)}</span>}
                  {th && canAny(session, ["org.inbox.messages.send_text"]) && <Button size="sm" variant="secondary" onClick={() => nav(`/brand/inbox/${th.id}`)}>Chat</Button>}
                  {(!chip.mine && ["contacted", "engaged", "unassigned"].includes(chip.kind) && canAny(session, ["org.outreach.claim.take", "org.outreach.handoff.request", "org.outreach.owner.reassign"])) && <Button size="sm" variant="ghost" onClick={() => setTarget(c.id)}>{canAny(session, ["org.outreach.owner.reassign"]) ? "Reassign or ask" : "Ask or request"}</Button>}
                </div>
              </BlurFade>
            );
          })}
        </Card>
      )}
      <Modal open={!!target} onClose={() => setTarget(null)} title="Relationship owner"><BlockedActions creatorId={target} onDone={() => setTarget(null)} /></Modal>
    </>
  );
}
