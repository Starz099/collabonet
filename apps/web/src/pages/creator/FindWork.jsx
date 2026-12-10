import { useState } from "react";
import { MapPin } from "lucide-react";
import { useApp } from "../../store.jsx";
import { creatorById, fmtDate, inr } from "../../lib/data.js";
import { authorize } from "../../lib/perms.js";
import { Button, Card, Chip, Empty, Field, Input, Modal, PageHeader, Tabs, Textarea } from "../../components/ui.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";
import { confirmed } from "../brand/Events.jsx";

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
  const att = (e) => e.attendees.find((a) => a.creatorId === me && a.status !== "rejected");
  const profile = state.creatorSettings.profile;
  return (
    <>
      <PageHeader title="Find Work" sub="Open briefs and walk-in events. Chat opens only after the brand accepts you, or your spot is confirmed." />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "briefs", label: "Briefs", count: briefs.length }, { key: "events", label: "Walk-in events", count: events.length }]} />
      {tab === "briefs" ? (briefs.length === 0 ? <Empty title="No open briefs" /> : (
        <div className="grid gap-4 md:grid-cols-2">
          {briefs.map((b, i) => {
            const a = app(b.id);
            const ok = can("APPLY", { briefId: b.id });
            return (
              <BlurFade key={b.id} delay={i * 0.04}>
                <Card className="lift flex h-full flex-col p-5">
                  <div className="flex items-start justify-between gap-2"><h3 className="font-medium">{b.title}</h3><Chip>{b.genre}</Chip></div>
                  <p className="mt-1 text-sm text-muted">{b.description}</p>
                  <p className="mt-3 text-xs text-muted">{b.deliverables} · {b.platforms.join(", ")} · due {fmtDate(b.deadline)}</p>
                  <p className="mt-1 text-xs text-muted">Lumen Beverages, {b.branch} · budget {inr(b.budget)}</p>
                  <div className="mt-auto pt-4">{a ? <Chip tone={a.status === "accepted" ? "ok" : "info"}>{a.status === "accepted" ? "Accepted" : "Applied"}</Chip> : <Button size="sm" disabled={!ok.ok} title={ok.ok ? "" : ok.reason} onClick={() => { setApply(b); setPitch(""); setRate(profile.rates.Reel || profile.rates.Video || 30000); }}>Apply</Button>}</div>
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
            return (
              <BlurFade key={e.id} delay={i * 0.04}>
                <Card className="lift flex h-full flex-col p-5">
                  <div className="flex items-start justify-between gap-2"><h3 className="font-medium">{e.title}</h3><Chip tone={e.status === "full" ? "bad" : "ok"}>{e.status === "full" ? "Full" : "Open"}</Chip></div>
                  <p className="mt-1 text-sm text-muted">{e.description}</p>
                  <p className="mt-3 flex items-center gap-1 text-xs text-muted"><MapPin size={12} />{e.venue} · {fmtDate(e.date)} · {confirmed(e)}/{e.capacity}</p>
                  <p className="mt-1 text-xs text-muted">{e.approval ? "Host approves each request" : "Instant until full"}{e.paid ? " · paid participation" : ""}</p>
                  <div className="mt-auto pt-4">{a ? <Chip tone={a.status === "confirmed" ? "ok" : "warn"}>{a.status === "confirmed" ? "Spot confirmed" : "Waiting for host"}</Chip> : <Button size="sm" disabled={!ok.ok || e.status === "full"} title={ok.ok ? "" : ok.reason} onClick={() => act("EVENT_JOIN", { eventId: e.id, creatorId: me, label: `Join ${e.title}` })}>Join</Button>}</div>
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
