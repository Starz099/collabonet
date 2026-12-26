import { useState } from "react";
import { Link } from "react-router-dom";
import { Bookmark, MapPin } from "lucide-react";
import { useApp } from "../../store.jsx";
import { creatorById, fmtDate, inr } from "../../lib/data.js";
import { authorize } from "../../lib/perms.js";
import { useCreatorExtras } from "../../features/creator-profile/api.js";
import { Button, Card, Chip, Empty, Field, Input, Modal, PageHeader, Tabs, Textarea } from "../../components/ui.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";
import { confirmed } from "../brand/Events.jsx";

// First reel rate on the Media Kit (labels carry the platform when several exist), then a video rate.
const prefillRate = (rates) => Object.entries(rates).find(([k, v]) => /reel/i.test(k) && v)?.[1] || Object.entries(rates).find(([k, v]) => /video/i.test(k) && v)?.[1] || 30000;

// Open briefs and open (walk-in) events. Invite-only events never appear here.
export default function FindWork() {
  const { state, session, act } = useApp();
  const me = session.creatorId;
  const [tab, setTab] = useState("briefs");
  const [apply, setApply] = useState(null);
  const [pitch, setPitch] = useState("");
  const [rate, setRate] = useState(0);
  const briefs = state.briefs.filter((b) => b.status === "open");
  const events = state.events.filter((e) => e.mode === "walkin" && ["published", "full"].includes(e.status));
  const can = (type, extra) => authorize(state, session, { type, ...extra });
  const app = (bid) => state.applications.find((a) => a.briefId === bid && a.creatorId === me && ["applied", "accepted"].includes(a.status));
  // The API refuses an application while an invitation to the same brief is open or accepted: answer it in Invites instead.
  const invited = (bid) => state.invites.find((i) => i.refId === bid && i.creatorId === me && ["invited", "held", "accepted"].includes(i.status));
  const att = (e) => e.attendees.find((a) => a.creatorId === me && !["rejected", "cancelled"].includes(a.status));
  const profile = state.creatorSettings.profile;
  const extras = useCreatorExtras(me, state.creatorSettings);
  const saved = (id) => extras.savedBriefIds.includes(id);
  return (
    <>
      <PageHeader title="Find Work" sub="Open briefs and walk-in events. Chat opens only after the brand accepts you, or your spot is confirmed." />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "briefs", label: "Briefs", count: briefs.length }, { key: "events", label: "Walk-in events", count: events.length }]} />
      {tab === "briefs" ? (briefs.length === 0 ? <Empty title="No open briefs" /> : (
        <div className="grid gap-4 md:grid-cols-2">
          {briefs.map((b, i) => {
            const a = app(b.id);
            const ok = can("APPLY", { briefId: b.id });
            const save = can("FINDWORK_BRIEF_SAVE");
            const isSaved = saved(b.id);
            return (
              <BlurFade key={b.id} delay={i * 0.04}>
                <Card className="lift flex h-full flex-col p-5">
                  <div className="flex items-start justify-between gap-2"><h3 className="font-medium">{b.title}</h3><Chip>{b.genre}</Chip></div>
                  <p className="mt-1 text-sm text-muted">{b.description}</p>
                  <p className="mt-3 text-xs text-muted">{b.deliverables} · {b.platforms.join(", ")} · due {fmtDate(b.deadline)}</p>
                  <p className="mt-1 text-xs text-muted">{b.orgName}, {b.branch} · budget {inr(b.budget)}</p>
                  <div className="mt-auto flex items-center gap-2 pt-4">{a ? <Chip tone={a.status === "accepted" ? "ok" : "info"}>{a.status === "accepted" ? "Accepted" : "Applied"}</Chip> : invited(b.id) ? <Link to="/creator/invites" className="draw text-sm"><Chip tone="info">{invited(b.id).status === "accepted" ? "Invite accepted" : "You are invited"}</Chip> Open invites</Link> : <Button size="sm" disabled={!ok.ok} title={ok.ok ? "" : ok.reason} onClick={() => { setApply(b); setPitch(""); setRate(prefillRate(profile.rates)); }}>Apply</Button>}
                    <Button size="sm" variant="secondary" disabled={!save.ok} title={save.ok ? (isSaved ? "Remove from saved" : "Save for later") : save.reason} onClick={() => act("FINDWORK_BRIEF_SAVE", { briefId: b.id, saved: !isSaved })}><Bookmark size={13} className={isSaved ? "fill-current" : ""} />{isSaved ? "Saved" : "Save"}</Button></div>
                </Card>
              </BlurFade>
            );
          })}
        </div>
      )) : (events.length === 0 ? <Empty title="No walk-in events" /> : (
        <div className="grid gap-4 md:grid-cols-2">
          {events.map((e, i) => {
            const a = att(e);
            const ok = can("EVENT_JOIN", { eventId: e.id });
            const leave = can("EVENT_LEAVE", { eventId: e.id });
            return (
              <BlurFade key={e.id} delay={i * 0.04}>
                <Card className="lift flex h-full flex-col p-5">
                  <div className="flex items-start justify-between gap-2"><h3 className="font-medium">{e.title}</h3><Chip tone={e.status === "full" ? "bad" : "ok"}>{e.status === "full" ? "Full" : "Open"}</Chip></div>
                  <p className="mt-1 text-sm text-muted">{e.description}</p>
                  <p className="mt-3 flex items-center gap-1 text-xs text-muted"><MapPin size={12} />{e.venue} · {fmtDate(e.date)} · {confirmed(e)}/{e.capacity}</p>
                  <p className="mt-1 text-xs text-muted">{e.approval ? "Host approves each request" : "Instant until full"}{e.paid ? " · paid participation" : ""}</p>
                  <div className="mt-auto flex items-center gap-2 pt-4">{a ? <><Chip tone={a.status === "confirmed" ? "ok" : "warn"}>{a.status === "confirmed" ? "Spot confirmed" : "Waiting for host"}</Chip><Button size="sm" variant="secondary" disabled={!leave.ok} title={leave.ok ? "" : leave.reason} onClick={() => act("EVENT_LEAVE", { eventId: e.id })}>Leave event</Button></> : <Button size="sm" disabled={!ok.ok || e.status === "full"} title={ok.ok ? "" : ok.reason} onClick={() => act("EVENT_JOIN", { eventId: e.id, creatorId: me, label: `Join ${e.title}` })}>Join</Button>}</div>
                </Card>
              </BlurFade>
            );
          })}
        </div>
      ))}
      <Modal open={!!apply} onClose={() => setApply(null)} title={`Apply: ${apply?.title}`} footer={<><Button variant="secondary" onClick={() => setApply(null)}>Cancel</Button><Button disabled={!pitch.trim()} onClick={() => { if (act("APPLY", { briefId: apply.id, creatorId: me, pitch, rate: Number(rate), label: `Apply to ${apply.title}` })) setApply(null); }}>Send application</Button></>}>
        <div className="space-y-3">
          <Field label="Short pitch"><Textarea value={pitch} onChange={(e) => setPitch(e.target.value)} placeholder={`Why ${creatorById(me).name.split(" ")[0]} fits this brief`} /></Field>
          <Field label="Your rate (₹)" hint="Prefilled from your Media Kit."><Input type="number" value={rate} onChange={(e) => setRate(e.target.value)} /></Field>
          <p className="text-xs text-muted">One application per brief. Chat opens only if the brand accepts.</p>
        </div>
      </Modal>
    </>
  );
}
