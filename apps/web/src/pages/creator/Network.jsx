import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { BadgeCheck } from "lucide-react";
import { useApp } from "../../store.jsx";
import { CREATORS, creatorById } from "../../lib/data.js";
import { authorize } from "../../lib/perms.js";
import { Avatar, Button, Card, Chip, Empty, Field, Modal, PageHeader, Tabs, Textarea } from "../../components/ui.jsx";
import { StatusChip } from "../../components/bits.jsx";

// Creator to creator: Discover, Connections, Requests, Collaborations.
export default function Network() {
  const { state, session, act } = useApp();
  const nav = useNavigate();
  const me = session.creatorId;
  const [tab, setTab] = useState("discover");
  const [to, setTo] = useState(null);
  const [text, setText] = useState("");
  const c = state.collab;
  const send = authorize(state, session, { type: "COLLAB_REQUEST" });
  const incoming = c.requests.filter((r) => r.toId === me);
  const outgoing = c.requests.filter((r) => r.fromId === me);
  const rel = (id) => (c.connections.includes(id) ? "Connected" : outgoing.find((r) => r.toId === id && r.status === "pending") ? "Requested" : incoming.find((r) => r.fromId === id && r.status === "pending") ? "Wants to connect" : null);
  return (
    <>
      <PageHeader title="Network" sub="Meet other creators and collaborate. Chat opens only after the other creator accepts your request." />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "discover", label: "Discover" }, { key: "connections", label: "Connections", count: c.connections.length }, { key: "requests", label: "Requests", count: incoming.filter((r) => r.status === "pending").length }, { key: "collabs", label: "Collaborations", count: c.collabs.length }]} />
      {tab === "discover" && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {CREATORS.filter((x) => x.id !== me).map((x) => (
            <Card key={x.id} className="lift p-5">
              <div className="flex items-center gap-3"><Avatar name={x.name} /><div className="min-w-0"><p className="flex items-center gap-1 text-sm font-medium">{x.name}{x.verified && <BadgeCheck size={13} className="text-accent" />}</p><p className="text-xs text-muted">{x.city} · {x.genres.join(", ")}</p></div></div>
              <div className="mt-4">{rel(x.id) ? <Chip tone={rel(x.id) === "Connected" ? "ok" : "info"}>{rel(x.id)}</Chip> : <Button size="sm" disabled={!send.ok} title={send.ok ? "" : send.reason} onClick={() => { setTo(x); setText(""); }}>Send collaboration request</Button>}</div>
            </Card>
          ))}
        </div>
      )}
      {tab === "connections" && (c.connections.length === 0 ? <Empty title="No connections yet" /> : <Card className="divide-y divide-line">{c.connections.map((id) => <div key={id} className="flex items-center gap-3 px-5 py-3.5 text-sm"><Avatar name={creatorById(id).name} size={28} /><span className="flex-1 font-medium">{creatorById(id).name}</span><Chip tone="ok">Connected</Chip></div>)}</Card>)}
      {tab === "requests" && (c.requests.length === 0 ? <Empty title="No requests" /> : (
        <Card className="divide-y divide-line">
          {c.requests.map((r) => {
            const inc = r.toId === me;
            const dec = authorize(state, session, { type: "COLLAB_DECIDE" });
            return (
              <div key={r.id} className="flex flex-wrap items-center gap-3 px-5 py-4">
                <div className="min-w-0 flex-1"><p className="text-sm font-medium">{inc ? `From ${creatorById(r.fromId).name}` : `To ${creatorById(r.toId).name}`}</p><p className="text-sm text-muted">{r.text}</p></div>
                <StatusChip status={r.status} />
                {inc && r.status === "pending" && <><Button size="sm" disabled={!dec.ok} title={dec.ok ? "" : dec.reason} onClick={() => act("COLLAB_DECIDE", { requestId: r.id, accept: true })}>Accept</Button><Button size="sm" variant="secondary" disabled={!dec.ok} onClick={() => act("COLLAB_DECIDE", { requestId: r.id, accept: false })}>Decline</Button></>}
              </div>
            );
          })}
        </Card>
      ))}
      {tab === "collabs" && (c.collabs.length === 0 ? <Empty title="No collaborations yet" text="Accepted requests become collaborations with their own chat." /> : (
        <Card className="divide-y divide-line">{c.collabs.map((x) => <div key={x.id} className="flex items-center gap-3 px-5 py-3.5 text-sm"><div className="flex-1"><p className="font-medium">With {creatorById(x.withId).name}</p><p className="text-muted">{x.title}</p></div>{x.threadId && <Button size="sm" variant="secondary" onClick={() => nav(`/creator/inbox/${x.threadId}`)}>Open chat</Button>}</div>)}</Card>
      ))}
      <Modal open={!!to} onClose={() => setTo(null)} title={`Collaborate with ${to?.name}`} footer={<><Button variant="secondary" onClick={() => setTo(null)}>Cancel</Button><Button disabled={!text.trim()} onClick={() => { if (act("COLLAB_REQUEST", { fromId: me, toId: to.id, text })) setTo(null); }}>Send request</Button></>}>
        <Field label="What would you like to do together?"><Textarea value={text} onChange={(e) => setText(e.target.value)} /></Field>
      </Modal>
    </>
  );
}
