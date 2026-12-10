import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Download, Send } from "lucide-react";
import { useApp } from "../../store.jsx";
import { creatorById, fmtDate } from "../../lib/data.js";
import { authorize, brandMay, creatorCan } from "../../lib/perms.js";
import { exportChat } from "../../lib/export.js";
import { Avatar, Button, Card, Chip, Empty, PageHeader, Tabs, Textarea } from "../../components/ui.jsx";
import { ProposeContract } from "../../components/TermsForm.jsx";
import { cn } from "../../lib/cn.js";

export function visibleThreads(state, session) {
  if (session.persona === "creator") return state.threads.filter((t) => t.creatorId === session.creatorId);
  const p = session.person;
  return state.threads.filter((t) => {
    if (t.kind) return false;
    if (["owner", "brand_manager", "viewer"].includes(p.role)) return true;
    if (p.role === "branch_manager") return t.branch === p.branch;
    return t.contactId === p.id || t.participants.some((x) => x.name === p.name);
  });
}

export default function Inbox() {
  const { state, session, act } = useApp();
  const { threadId } = useParams();
  const nav = useNavigate();
  const base = session.persona === "brand" ? "/brand" : "/creator";
  const threads = useMemo(() => visibleThreads(state, session), [state, session]);
  const t = threads.find((x) => x.id === threadId) || (threadId ? null : threads[0]);
  const [tab, setTab] = useState("chat");
  const [text, setText] = useState("");
  const [propose, setPropose] = useState(null);
  const end = useRef(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [t?.messages.length, tab, t?.id]);
  const isBrand = session.persona === "brand";
  const p = session.person;
  const canChat = isBrand ? brandMay(p, "chat") && p.role !== "viewer" : creatorCan(state, session, "chat") === "y";
  const deal = t && state.deals.find((d) => d.creatorId === t.creatorId && d.source.refId === t.source?.refId && d.status !== "closed");
  const nameOf = (x) => (x.kind === "collab" ? creatorById(x.withId === session.creatorId ? x.creatorId : x.withId).name : isBrand ? creatorById(x.creatorId).name : "Lumen Beverages");
  const notes = t ? (isBrand ? t.notesBrand : t.notesCreator) : [];

  return (
    <>
      <PageHeader title="Inbox" sub="Chat opens only after an invite, application or walk-in spot is accepted. One thread per relationship, with labeled participants." />
      {threads.length === 0 ? <Empty title="No conversations yet" text="A thread appears here as soon as the other side accepts." /> : (
        <div className="grid h-[calc(100vh-14rem)] min-h-[28rem] gap-4 lg:grid-cols-[18rem_1fr]">
          <Card className="overflow-y-auto">
            {threads.map((x) => {
              const last = x.messages[x.messages.length - 1];
              return (
                <Link key={x.id} to={`${base}/inbox/${x.id}`} className={cn("block border-b border-line px-4 py-3 last:border-0 hover:bg-soft", t?.id === x.id && "bg-soft")}>
                  <div className="flex items-center gap-2"><Avatar name={nameOf(x)} size={26} /><p className="truncate text-sm font-medium">{nameOf(x)}</p></div>
                  <p className="mt-1 truncate text-xs text-muted">{x.source?.title}</p>
                  <p className="truncate text-xs text-faint">{last?.text}</p>
                </Link>
              );
            })}
          </Card>
          {!t ? <Empty title="Thread not found" /> : (
            <Card className="flex min-h-0 flex-col">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-3">
                <div>
                  <p className="font-medium">{nameOf(t)}</p>
                  <p className="text-xs text-muted">From {t.source?.kind}: {t.source?.title}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">{t.participants.map((x) => <Chip key={x.name} tone={x.label.includes("watching") ? "muted" : "accent"}>{x.name} · {x.label}</Chip>)}{!isBrand && session.isManager && <Chip tone="warn">You: Manager</Chip>}</div>
                </div>
                <div className="flex gap-2">
                  {isBrand && !t.kind && (deal ? <Button size="sm" variant="secondary" onClick={() => nav(`/brand/deals/${deal.id}`)}>Open deal</Button> : authorize(state, session, { type: "DEAL_CREATE", threadId: t.id }).ok && <Button size="sm" onClick={() => setPropose(t)}>Propose contract</Button>)}
                  {!isBrand && deal && <Button size="sm" variant="secondary" onClick={() => nav(`/creator/deals/${deal.id}`)}>Open deal</Button>}
                  {isBrand && <Button size="sm" variant="ghost" disabled={p.role !== "owner"} title={p.role === "owner" ? "Export as PDF" : "Only Owners can export chats"} onClick={() => exportChat(t, nameOf(t))}><Download size={14} />Export</Button>}
                </div>
              </div>
              <Tabs className="mb-0 px-3" value={tab} onChange={setTab} tabs={[{ key: "chat", label: "Messages" }, { key: "notes", label: isBrand ? "Internal notes" : "Private notes", count: notes.length }]} />
              <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-5 py-4">
                {tab === "chat" ? t.messages.map((m) => (
                  m.from === "system" ? <p key={m.id} className="text-center text-xs text-faint">{m.text}</p> : (
                    <div key={m.id} className={cn("flex", m.from === session.persona ? "justify-end" : "justify-start")}>
                      <div className={cn("max-w-[75%] rounded-2xl px-3.5 py-2 text-sm", m.from === session.persona ? "bg-ink text-white" : "bg-soft")}>
                        <p className={cn("mb-0.5 text-[11px]", m.from === session.persona ? "text-white/60" : "text-muted")}>{m.by} · {m.label} · {fmtDate(m.t)}</p>
                        {m.text}
                      </div>
                    </div>
                  )
                )) : (
                  <>
                    <p className="rounded-lg bg-soft px-3 py-2 text-xs text-muted">{isBrand ? "Brand-internal notes. The creator never sees these." : "Private to the creator side. The brand never sees these."}</p>
                    {notes.map((n) => <div key={n.id} className="rounded-lg border border-line px-3 py-2 text-sm"><p className="text-[11px] text-muted">{n.by} · {fmtDate(n.t)}</p>{n.text}</div>)}
                  </>
                )}
                <div ref={end} />
              </div>
              {!isBrand && !session.isManager && tab === "chat" && (
                <div className="flex items-center gap-2 border-t border-line px-5 py-2 text-xs text-muted">Who answers the brand:
                  {["manager_first", "either"].map((v) => <button key={v} onClick={() => act("ROUTING", { value: v })} className={cn("rounded-full border px-2 py-0.5", state.creatorSettings.routing === v ? "border-ink text-ink" : "border-line")}>{v === "either" ? "Either of us" : "Manager first"}</button>)}
                </div>
              )}
              <form className="flex items-end gap-2 border-t border-line p-3" onSubmit={(e) => {
                e.preventDefault();
                if (!text.trim()) return;
                if (act(tab === "chat" ? "MESSAGE" : "NOTE", { threadId: t.id, text, side: isBrand ? "brand" : "creator" })) setText("");
              }}>
                <Textarea className="min-h-10 flex-1 resize-none" rows={1} value={text} disabled={!canChat} onChange={(e) => setText(e.target.value)} placeholder={canChat ? (tab === "chat" ? "Write a message" : "Add a private note") : "You have read-only access to this thread"} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form.requestSubmit(); } }} />
                <Button disabled={!canChat || !text.trim()}><Send size={14} /></Button>
              </form>
            </Card>
          )}
        </div>
      )}
      <ProposeContract thread={propose} onClose={() => setPropose(null)} />
    </>
  );
}
