import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useApp } from "../../store.jsx";
import { fmtDate, inr } from "../../lib/data.js";
import { CREATOR, authorize, can as hasKey } from "../../lib/perms.js";
import { Button, Card, Chip, Empty, Modal, PageHeader, Tabs } from "../../components/ui.jsx";
import { StatusChip } from "../../components/bits.jsx";

// Invites received and applications sent, in one place. Invite-only events appear only here.
export default function Invites() {
  const { state, session, act } = useApp();
  const nav = useNavigate();
  const me = session.creatorId;
  const [tab, setTab] = useState("invites");
  const [decline, setDecline] = useState(null);
  const [notInterested, setNotInterested] = useState(false);
  const invites = state.invites.filter((i) => i.creatorId === me);
  const apps = state.applications.filter((a) => a.creatorId === me);
  const walkins = state.events.flatMap((e) => e.attendees.filter((a) => a.creatorId === me && a.via === "walkin").map((a) => ({ e, a })));
  const can = (i) => authorize(state, session, { type: "INVITE_RESPOND", inviteId: i.id });
  // Accept and decline are separate permissions: a manager may hold one without the other.
  const canAccept = hasKey(session, CREATOR.inviteAccept), canDecline = hasKey(session, CREATOR.inviteDecline);
  const src = (i) => (i.kind === "event" ? state.events.find((e) => e.id === i.refId) : state.briefs.find((b) => b.id === i.refId));
  return (
    <>
      <PageHeader title="Invites & Applications" sub="Invites from brands (briefs, events) and the applications you sent. Each brand speaks to you with one named contact." />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "invites", label: "Invites received", count: invites.filter((i) => i.status === "invited").length }, { key: "apps", label: "Applications sent", count: apps.length + walkins.length }]} />
      {tab === "invites" ? (invites.length === 0 ? <Empty title="No invites yet" text="Invites from brands show up here." /> : (
        <Card className="divide-y divide-line">
          {invites.map((i) => {
            const s = src(i);
            const r = can(i);
            return (
              <div key={i.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-2 text-sm font-medium">{s?.title || i.title}<Chip>{i.kind === "event" ? "Event, invite-only" : "Brief"}</Chip><StatusChip status={i.status} /></p>
                  <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted">{[i.orgName, i.fromName && `contact ${i.fromName}`, s?.branch, s && i.kind === "event" && s.date ? fmtDate(s.date) : null, s && i.kind === "event" && s.venue, s && i.kind !== "event" && s.budget ? `${inr(s.budget)} budget` : null, s && i.kind !== "event" && s.budget ? `due ${fmtDate(s.deadline)}` : null, `reply by ${fmtDate(i.expires)}`].filter(Boolean).map((x, n) => <span key={n} className="whitespace-nowrap after:ml-2 after:content-['·'] last:after:content-none">{x}</span>)}</p>
                  {i.message && <p className="mt-1 text-sm text-muted">"{i.message}"</p>}
                </div>
                {i.status === "invited" && <><Button size="sm" disabled={!r.ok || !canAccept} title={r.ok && canAccept ? "" : (r.reason || "Your manager scope does not include accepting.")} onClick={() => act("INVITE_RESPOND", { inviteId: i.id, accept: true, label: `Accept invite to ${s?.title}` })}>Accept</Button><Button size="sm" variant="secondary" disabled={!r.ok || !canDecline} title={r.ok && canDecline ? "" : (r.reason || "Your manager scope does not include declining.")} onClick={() => setDecline(i)}>Decline</Button></>}
                {i.status === "accepted" && i.threadId && <Button size="sm" variant="secondary" onClick={() => nav(`/creator/inbox/${i.threadId}`)}>Open chat</Button>}
              </div>
            );
          })}
        </Card>
      )) : (apps.length + walkins.length === 0 ? <Empty title="No applications" text="Apply to briefs in Find Work." /> : (
        <Card className="divide-y divide-line">
          {apps.map((a) => {
            const b = state.briefs.find((x) => x.id === a.briefId);
            const r = authorize(state, session, { type: "APPLICATION_WITHDRAW" });
            return (
              <div key={a.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
                <div className="min-w-0 flex-1"><p className="flex items-center gap-2 text-sm font-medium">{b?.title || a.briefTitle}<StatusChip status={a.status} /></p><p className="mt-0.5 line-clamp-1 text-xs text-muted">{a.orgName} · {a.pitch}{a.rate ? ` · ${inr(a.rate)}` : ""}{a.by !== "creator" ? ` · sent by ${a.by}` : ""}</p></div>
                {a.status === "applied" && <Button size="sm" variant="secondary" disabled={!r.ok} title={r.ok ? "" : r.reason} onClick={() => act("APPLICATION_WITHDRAW", { applicationId: a.id })}>Withdraw</Button>}
                {a.status === "accepted" && a.threadId && <Button size="sm" variant="secondary" onClick={() => nav(`/creator/inbox/${a.threadId}`)}>Open chat</Button>}
              </div>
            );
          })}
          {walkins.map(({ e, a }) => <div key={e.id} className="flex items-center gap-4 px-5 py-4"><div className="flex-1"><p className="text-sm font-medium">{e.title}</p><p className="text-xs text-muted">{e.orgName ? `${e.orgName} · ` : ""}Walk-in · {fmtDate(e.date)}</p></div><StatusChip status={a.status} /></div>)}
        </Card>
      ))}
      <Modal open={!!decline} onClose={() => setDecline(null)} title="Decline this invite?"
        footer={<><Button variant="secondary" onClick={() => setDecline(null)}>Cancel</Button><Button variant="danger" onClick={async () => { if (await act("INVITE_RESPOND", { inviteId: decline.id, accept: false, notInterested, label: "Decline an invite" })) { setDecline(null); setNotInterested(false); } }}>Decline</Button></>}>
        <p className="text-sm text-muted">The slot is released and the brand is told. The brand waits {decline?.cooldownDays ?? "a set number of"} days before inviting you to the same {decline?.kind === "event" ? "event" : "brief"} again. You can still apply on your own.</p>
        <label className="mt-4 flex items-start gap-2 text-sm"><input type="checkbox" checked={notInterested} onChange={(e) => setNotInterested(e.target.checked)} className="mt-0.5 size-4 accent-ink" /><span><b>Not interested in this brand.</b> <span className="text-muted">The cooldown then applies to every brief and event from this brand.</span></span></label>
      </Modal>
    </>
  );
}
