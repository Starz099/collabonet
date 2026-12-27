import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useParams, useLocation } from "react-router-dom";
import {
  Archive, ArrowLeft, BellOff, Check, CheckCheck, ChevronDown, ChevronUp, CircleCheck, Copy, Download, FileText, Handshake, Image as ImageIcon, Link2, Mic, MoreVertical, Paperclip, Pin, PinOff,
  Play, Search, Send, Smile, Star, ThumbsUp, X,
} from "lucide-react";
import { useInbox, useThread, adaptMessage, pathFor, uploadFile, attachmentStatus, attachmentURL, mediaKind } from "../../features/messaging/useMessaging.js";
import { PrivilegedOpen, ThreadBanner, ThreadDialogs, ThreadMenu, useThreadCaps } from "../../features/inbox-live/ThreadTools.jsx";
import { api } from "../../features/messaging/api.js";
import MessagingShell from "../../features/messaging/MessagingShell.jsx";
import { EmojiPicker } from "../../components/inbox/EmojiPicker.jsx";
import { Recorder, VoicePlayer } from "../../components/inbox/Voice.jsx";
import { AnimatedListItem } from "../../components/magicui/animated-list.jsx";
import { PulsatingButton } from "../../components/magicui/pulsating-button.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";
import { cn } from "../../lib/cn.js";
import { Avatar, Button, Chip } from "../../components/ui.jsx";

import {useAuth} from "../../features/account/AuthContext.jsx";
import {inboxSides,agencyInboxAllowed,threadsFor} from "../../features/account/access.js";
import { PATTERN } from "../../components/chatPattern.js";

const MAX_BYTES = 100 * 1024 * 1024;
const isUuid = s => /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(s || "");
// ---------- helpers ----------
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const URL_RE = /(https?:\/\/[^\s]+)/g;
const dayKey = (m) => (m.t.length > 10 ? new Date(m.t).toLocaleDateString("en-CA") : m.t);
const timeOf = (m) => (m.t.length > 10 ? new Date(m.t).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }).toUpperCase() : "");
const dayLabel = (key) => {
  const today = new Date().toLocaleDateString("en-CA");
  const y = new Date(Date.now() - 864e5).toLocaleDateString("en-CA");
  if (key === today) return "Today";
  if (key === y) return "Yesterday";
  return new Date(key + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });
};
const kb = (n) => (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const preview = (m) => (!m ? "" : m.kind === "voice" ? "🎤 Voice message" : m.kind === "image" ? `📷 ${m.text || "Photo"}` : m.kind === "video" ? `🎥 ${m.text || "Video"}` : m.kind === "file" ? `📄 ${m.media?.name}` : m.text||"");

function Rich({ text, q }) {
  const parts = text.split(URL_RE);
  return parts.map((p, i) => {
    if (/^https?:\/\//.test(p)) return <a key={i} href={p} target="_blank" rel="noreferrer" className="break-all text-info underline">{p}</a>;
    if (!q) return <Fragment key={i}>{p}</Fragment>;
    return <Fragment key={i}>{p.split(new RegExp(`(${esc(q)})`, "ig")).map((x, k) => (x.toLowerCase() === q.toLowerCase() ? <mark key={k} className="rounded bg-accent-lime px-0.5 text-on-accent-lime">{x}</mark> : x))}</Fragment>;
  });
}

// Line-art chat background. It is only a mask, so the colour comes from a theme token.
const ORIGIN_LABEL = { invitation: "Invitation", application: "Application", event_registration: "Event registration", collab_request: "Collab request", agency_link: "Agency link", campaign_approval: "Campaign approval" };
const originLabel = (v) => (v ? ORIGIN_LABEL[v] || v.replaceAll("_", " ") : "");
const listTime = (t) => {
  if (t.length <= 10) return new Date(t + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
  const key = dayKey({ t }), label = dayLabel(key);
  if (label === "Today") return timeOf({ t });
  return label === "Yesterday" ? label : new Date(t).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
};
const searchCls = "type-body-md w-full rounded-full border border-card-border bg-surface-container-low py-2 pl-9 pr-gutter-md text-on-surface outline-none placeholder:text-on-surface-variant focus:border-primary";
const fieldCls = "type-body-md mt-1 block w-full rounded-full border border-card-border bg-surface-container-lowest px-gutter-md py-1.5 text-on-surface outline-none focus:border-primary";
const panelItem = "hover:bg-surface-container-low";

const kindOf = mediaKind;

// ---------- main ----------
export default function Inbox({side,workspaceId}){
  const auth=useAuth(),loc=useLocation();
  if(auth.status==="loading")return <p className="type-body-md p-8 text-center text-on-surface-variant">Checking account…</p>;
  if(auth.status!=="ready")return <Navigate replace to={"/start?next="+encodeURIComponent(loc.pathname)}/>;
  const sides=inboxSides(auth.account);
  const agencyOk=side==="agency"&&agencyInboxAllowed(auth.account,workspaceId);
  if(!agencyOk&&(!sides.length||(side&&!sides.includes(side))))return <div className="p-8"><h1 className="type-headline-lg text-on-surface">Inbox access denied</h1><p className="type-body-md mt-2 text-on-surface-variant">Your assigned roles do not allow this inbox.</p><Link to="/workspace" className="type-label-lg text-on-surface underline">Back to your workspaces</Link>{sides.map(s=><Link key={s} to={"/"+s+"/inbox"} className="type-label-lg ml-3 text-on-surface underline">Open {s} inbox</Link>)}</div>;
  return <ConnectedInbox key={auth.account.id} side={side} workspaceId={workspaceId}/>;
}
function ConnectedInbox({side:requestedSide,workspaceId}) {
  const inbox=useInbox();
  const {threadId}=useParams(), nav=useNavigate();
  const {data,error,loading,online,refresh}=inbox;
  if(loading)return <p className="type-body-md p-8 text-center text-on-surface-variant">Connecting to messaging…</p>;
  if(!data)return <div className="mx-auto max-w-lg p-8"><h1 className="type-headline-lg text-on-surface">Unable to load inbox</h1><p role="alert" className="type-body-md my-3 text-on-surface-variant">{error}</p><Button onClick={refresh}>Retry inbox</Button><Link to="/workspace" className="type-label-lg ml-4 text-on-surface underline">Back to workspaces</Link></div>;
  const sides=data.user.inbox_sides||[];
  const selectedSide=threadId&&data.conversations.find(t=>t.id===threadId)?.side;
  const side=requestedSide||selectedSide||sides[0];
  if (!side || (!sides.includes(side)&&requestedSide!=="agency")) return <div className="type-body-md p-8 text-on-surface"><p role="alert">This account does not have access to the requested inbox.</p>{sides.map(s=><Link key={s} to={"/"+s+"/inbox"} className="mr-4 underline">Open {s} inbox</Link>)}<Link to="/workspace" className="underline">Back to workspaces</Link></div>;
  if (!requestedSide) return <Navigate replace to={"/"+side+"/inbox"+(threadId?"/"+threadId:"")}/>;
  return <MessagingShell account={data.user} side={side} online={online}><InboxView key={data.user.id+":"+side} inbox={inbox} side={side} workspaceId={workspaceId}/></MessagingShell>;
}

function InboxView({inbox,side,workspaceId}) {
  const {data,refresh,revision}=inbox;
  const {threadId}=useParams(),nav=useNavigate();
  const base="/"+side;
  const threads=threadsFor(data.conversations,side,workspaceId);
  const [q,setQ]=useState(""),[filter,setFilter]=useState("all"),[error,setError]=useState(""),[openForm,setOpenForm]=useState(false),[originType,setOriginType]=useState("invitation"),[originId,setOriginId]=useState("");
  const [searchHits,setSearchHits]=useState({});
  const ql=q.trim().toLowerCase();
  useEffect(()=>{setSearchHits({});if(!ql)return;let dead=false;const controller=new AbortController();const timer=setTimeout(async()=>{
    const hits={};for(const th of threads){try{const d=await api(pathFor(th.id)+"/messages?limit=1&q="+encodeURIComponent(q.trim()),"GET",undefined,controller.signal);if(d.messages.length)hits[th.id]=adaptMessage(d.messages[0]);}catch(e){if(!dead&&e.name!=="AbortError")setError(e.message);}}
    if(!dead)setSearchHits(hits);
  },350);return()=>{dead=true;controller.abort();clearTimeout(timer);};},[q,threads.map(t=>t.id).join(","),revision]);
  const t=threads.find(x=>x.id===threadId)||(!threadId&&!window.matchMedia("(max-width: 767px)").matches&&threads.find(x=>!x.archived));
  const nameOf=x=>x.name||"Conversation";
  const unread=x=>x.unread||0;
  const list=threads.filter(x=>(filter==="archived"?x.archived:!x.archived)&&(filter!=="unread"||unread(x))&&(filter!=="fav"||x.pinned)&&(!ql||nameOf(x).toLowerCase().includes(ql)||x.preview?.toLowerCase().includes(ql)||searchHits[x.id]));
  const preference=async(id,v)=>{try{await api(pathFor(id)+"/preferences","PATCH",v);refresh();}catch(e){setError(e.message);}};
  const openThread=async e=>{e.preventDefault();if(!isUuid(originId.trim())){setError("Enter a valid accepted collaboration UUID.");return;}try{const d=await api("/conversations","POST",{origin_type:originType,origin_id:originId.trim()});await refresh();nav(base+"/inbox/"+d.id);setOpenForm(false);setError("");}catch(e){setError(e.message);}};
  return (
    <div className="flex h-full min-h-0 w-full gap-gutter-lg text-on-surface" data-testid="inbox">
      {/* chat list */}
      <aside aria-label="Chats" className={cn("flex w-1/3 min-w-60 max-w-[340px] shrink-0 flex-col overflow-hidden rounded-xl border border-card-border bg-surface-container-lowest max-md:w-full max-md:max-w-none",threadId&&t&&"max-md:hidden")}>
        <div className="flex flex-col gap-gutter-md border-b border-card-border p-gutter-lg pb-gutter-md">
          <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
            <h1 className="type-title-lg">Chats</h1>
            <Chip className="border-transparent bg-periwinkle-container tabular-nums text-on-periwinkle-container">{list.length} {list.length===1?"thread":"threads"}</Chip>
          </div>
          {side!=="agency"&&<div className="flex flex-wrap items-center gap-gutter-xs empty:hidden">
            {side==="brand"&&<PrivilegedOpen/>}
            <button onClick={()=>setOpenForm(v=>!v)} className="type-label-sm rounded-full border border-card-border bg-surface-container-lowest px-2.5 py-1 hover:bg-surface-container-low">Open chat</button>
          </div>}
          {openForm&&<form onSubmit={openThread} className="space-y-2 rounded-lg border border-card-border bg-surface-container-low p-gutter-md"><label className="type-label-sm block text-on-surface-variant">Accepted collaboration<select className={fieldCls} value={originType} onChange={e=>setOriginType(e.target.value)}>{["invitation","application","event_registration","collab_request"].map(v=><option key={v} value={v}>{v.replaceAll("_"," ")}</option>)}</select></label><input aria-label="Accepted collaboration ID" placeholder="Collaboration UUID" required className={fieldCls} value={originId} onChange={e=>setOriginId(e.target.value)}/><Button size="sm" type="submit">Open accepted chat</Button></form>}
          {error&&<p role="alert" className="type-body-sm text-bad">{error}<button className="ml-2 underline" onClick={()=>setError("")}>Dismiss</button></p>}
          <div className="relative"><Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-on-surface-variant" /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search conversations" className={searchCls} data-testid="chat-list-search" /></div>
          <div className="flex flex-wrap items-center gap-gutter-xs">
            {[["all", "All"], ["unread", `Unread ${threads.filter((x) => unread(x)).length || ""}`], ["fav", "Pinned"], ["archived","Archived"]].map(([k, l]) => <button key={k} aria-pressed={filter === k} onClick={() => setFilter(k)} className={cn("type-label-sm h-8 rounded-full border px-2.5 transition-colors duration-state-change", filter === k ? "border-primary bg-primary text-on-primary" : "border-card-border bg-surface-container-low text-on-surface-variant hover:text-on-surface")}>{l}</button>)}
          </div>
        </div>
        <div className="flex min-h-0 flex-1 flex-col gap-gutter-xs overflow-y-auto p-gutter-sm">
          {list.length === 0 && <p className="type-body-md p-6 text-center text-on-surface-variant">{threads.length?"No chats match.":"No conversations yet. Open an accepted collaboration."}</p>}
          {list.map((x) => {
            const hit = searchHits[x.id];
            const last = hit || (x.last_message_at?{t:x.last_message_at,text:x.preview,kind:"text",from:x.preview_mine?"mine":"other"}:null);
            const n = unread(x);
            const active = t?.id === x.id;
            return (
              <Link key={x.id} to={`${base}/inbox/${x.id}`} aria-current={active ? "true" : undefined} className={cn("flex shrink-0 items-start gap-gutter-md rounded-lg border p-gutter-md transition-colors duration-state-change", active ? "border-card-border bg-periwinkle-container/60" : "border-transparent hover:bg-surface-container-low")}>
                <Avatar name={nameOf(x)} size={40} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-gutter-xs"><p className={cn("type-title-md truncate", active && "text-on-periwinkle-container")}>{nameOf(x)}</p><span className={cn("type-body-sm shrink-0 tabular-nums", n ? "font-semibold text-on-surface" : "text-on-surface-variant")}>{last && listTime(last.t)}</span></div>
                  <div className="mt-0.5 flex items-center justify-between gap-gutter-xs"><p className="type-body-sm truncate text-on-surface-variant">{last?.from === "mine" ? "You: " : ""}{preview(last)}</p>
                    <span className="flex shrink-0 items-center gap-gutter-xs">{x.pinned && <Star size={12} className="fill-on-surface-variant text-on-surface-variant" />}{n > 0 && <span className="type-label-sm grid min-w-5 place-items-center rounded-full bg-primary px-1.5 text-on-primary">{n}</span>}</span></div>
                  {x.origin_type && <span className={cn("type-label-sm mt-1.5 inline-block max-w-full truncate rounded-full border border-card-border px-2 py-0.5", active ? "bg-surface-container-lowest text-on-periwinkle-container" : "bg-surface-container-low text-on-surface-variant")}>{originLabel(x.origin_type)}</span>}
                </div>
              </Link>
            );
          })}
        </div>
      </aside>

      {/* conversation */}
      {!t ? <div className="type-body-md grid flex-1 place-items-center rounded-xl border border-card-border bg-surface-container-lowest text-on-surface-variant max-md:hidden">{threadId?"Conversation unavailable":"Select a conversation"}</div> : (
        <Conversation mobileSelected={!!threadId} key={t.id} t={t} nameOf={nameOf} fav={t.pinned} onFav={()=>preference(t.id,{pinned:!t.pinned})} onPref={v=>preference(t.id,v)} nav={nav} base={base} refreshList={refresh} account={data.user} />
      )}
    </div>
  );
}

// ---------- conversation ----------
function Conversation({ mobileSelected,t, nameOf, fav, onFav, onPref, nav, base, refreshList, account }) {
  const isBrand=t.side==="brand",canChat=t.can_write;
  const live=useThread(t.id,refreshList,mobileSelected);
  const {caps,reload:reloadCaps}=useThreadCaps(t.id,live.participants.length);
  const [tool,setTool]=useState(null);
  const [error,setError]=useState(""),[reply,setReply]=useState(null),[matches,setMatches]=useState([]);
  const [mode, setMode] = useState("chat"); // chat | notes
  const [panel, setPanel] = useState(null); // search | media | pinned
  const [menu, setMenu] = useState(false);
  const [sq, setSq] = useState("");
  const [idx, setIdx] = useState(0);
  const [pinIdx, setPinIdx] = useState(0);
  const [flash, setFlash] = useState(null);
  const [light, setLight] = useState(null);
  useEffect(()=>{if(live.error){setLight(null);setMatches([]);setReply(null);}},[live.error]);
  const [drag, setDrag] = useState(false);
  const endRef = useRef(null);
  const initial = useRef(0);
  const notes=live.notes, msgs=live.messages, pinned=live.pinned;
  useEffect(()=>{if(!live.loading&&initial.current===0)initial.current=msgs.length;},[live.loading,msgs.length]);
  useEffect(()=>{live.setNotesOpen(mode==="notes");},[mode]);
  useEffect(()=>{setMatches([]);const query=sq.trim();if(!query)return;let dead=false;const abort=new AbortController();const timer=setTimeout(async()=>{try{const d=await api(pathFor(t.id)+"/messages?limit=100&q="+encodeURIComponent(query),"GET",undefined,abort.signal);if(!dead)setMatches(d.messages.map(adaptMessage));}catch(e){if(!dead&&e.name!=="AbortError")setError(e.message);}},300);return()=>{dead=true;abort.abort();clearTimeout(timer);};},[sq,live.historyRevision,t.id]);
  const activeId = panel === "search" ? matches[idx]?.id : null;

  const goTo = async (id) => {
    const m=[...pinned,...matches].find(x=>x.id===id);if(m)await live.ensureMessage(m);
    setFlash(id);
    requestAnimationFrame(() => document.getElementById(`msg-${id}`)?.scrollIntoView({ block: "center", behavior: "smooth" }));
    setTimeout(() => setFlash((f) => (f === id ? null : f)), 1600);
  };
  useEffect(() => { if (activeId) goTo(activeId); }, [activeId, idx]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setIdx(0); }, [sq]);
  useEffect(() => { if (panel !== "search") endRef.current?.scrollIntoView({ block: "end" }); }, [msgs.length, mode, panel]);
  useEffect(() => { endRef.current?.scrollIntoView({ block: "end" }); }, []);

  const send=async payload=>{try{if(mode==="notes")await live.note(payload.text);else await live.send({client_id:payload.clientId,body:payload.text||"",file_ids:payload.fileId?[payload.fileId]:[],reply_to:reply?.id||null});setReply(null);return true;}catch(e){setError(e.message);return false;}};
  const toast=text=>setError(text);
  const action=async(url,method,body)=>{try{await live.action(url,method,body);}catch(e){toast(e.message);}};
  const pin=m=>action("/messages/"+m.id+"/pin","POST",{active:!m.pinned});
  const receipt=m=>{const reached=id=>{const r=msgs.find(x=>x.id===id);return id===m.id||!!r&&(r.t>m.t||r.t===m.t&&r.id>=m.id);};const others=live.participants.filter(p=>p.user_id!==account.id);return others.some(p=>reached(p.last_read_message_id))?"read":others.some(p=>reached(p.delivered_message_id))?"delivered":"sent";};
  const groups = [];
  msgs.forEach((m, i) => { const k = dayKey(m); const last = groups.at(-1); if (!last || last.key !== k) groups.push({ key: k, items: [] }); groups.at(-1).items.push({ m, i }); });

  const dropFile = async (e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files?.[0]; if (f && canChat && mode === "chat") window.dispatchEvent(new CustomEvent("inbox-file", { detail: f })); };

  const primary=caps?.participants?.find(p=>p.is_primary_contact)?.full_name;
  const context=[originLabel(t.origin_type),primary&&"Primary contact "+primary].filter(Boolean);
  const myName=account.full_name||account.name||"You";

  return (
    <section aria-label={"Conversation with "+nameOf(t)} className={cn("relative flex min-w-0 flex-1 gap-gutter-lg",!mobileSelected&&"max-md:hidden")} onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={dropFile}>
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden rounded-xl border border-card-border bg-surface-container-lowest">
        {/* header */}
        <header className="@container relative z-30 shrink-0 border-b border-card-border">
          <div className="flex items-center gap-gutter-sm px-gutter-lg py-gutter-md">
            <button aria-label="Back to chats" className="shrink-0 md:hidden" onClick={()=>nav(base+"/inbox")}><ArrowLeft size={18}/></button>
            <Avatar name={nameOf(t)} size={40} className="@max-[420px]:hidden" />
            <div className="min-w-0 flex-1 pl-gutter-xs">
              <div className="flex items-center gap-gutter-sm">
                <p className="type-title-lg truncate">{nameOf(t)}</p>
                <Chip className="shrink-0 border-transparent bg-accent-lime text-on-accent-lime @max-[420px]:hidden"><CircleCheck size={13}/>Accepted</Chip>
              </div>
              <p className="type-body-sm truncate text-on-surface-variant">{live.typing?"Typing…":"Accepted collaboration"}</p>
            </div>

            <button onClick={()=>setPanel(panel==="search"?null:"search")} className="type-body-sm hidden w-36 shrink-0 items-center gap-gutter-xs rounded-full border border-card-border bg-surface-container-low px-2.5 py-1.5 text-left text-on-surface-variant hover:text-on-surface @min-[560px]:flex"><Search size={15} className="shrink-0"/>Search messages</button>
            <div className="flex shrink-0 items-center gap-0.5 rounded-full border border-card-border bg-surface-container-low p-1">
              <span className="@min-[560px]:hidden"><IconBtn label="Search messages" active={panel==="search"} onClick={()=>setPanel(panel==="search"?null:"search")}><Search size={16}/></IconBtn></span>
              <IconBtn label={fav ? "Unpin conversation" : "Pin conversation"} onClick={onFav}><Star size={16} className={fav?"fill-primary text-primary":""}/></IconBtn>
              <span className="@max-[460px]:hidden"><IconBtn label={t.muted?"Unmute conversation":"Mute conversation"} active={t.muted} onClick={()=>onPref({muted:!t.muted})}><BellOff size={16}/></IconBtn></span>
              <span className="@max-[460px]:hidden"><IconBtn label={t.archived?"Unarchive conversation":"Archive conversation"} active={t.archived} onClick={()=>onPref({archived:!t.archived})}><Archive size={16}/></IconBtn></span>
              {t.thread_type==="brand_creator"&&t.can_notes&&<span className="@max-[460px]:hidden"><IconBtn label={mode==="notes"?"Back to messages":"Private notes"} active={mode==="notes"} onClick={()=>setMode(mode==="notes"?"chat":"notes")}><FileText size={16}/></IconBtn></span>}
              <div className="relative">
                <IconBtn label="Menu" onClick={() => setMenu((v) => !v)}><MoreVertical size={16} /></IconBtn>
                {menu && (
                  <div className="absolute right-0 top-9 z-30 w-56 overflow-hidden rounded-lg border border-card-border bg-surface-container-lowest py-1.5 shadow-card-hover" onMouseLeave={() => setMenu(false)}>
                    <MenuItem onClick={()=>{setPanel("media");setMenu(false);}}>Media, docs and links</MenuItem>
                    <MenuItem onClick={()=>{setPanel("pinned");setMenu(false);}}>Pinned messages {pinned.length?("("+pinned.length+")"):""}</MenuItem>
                    {t.thread_type==="brand_creator"&&t.can_notes&&<MenuItem onClick={()=>{setMode(mode==="notes"?"chat":"notes");setMenu(false);}}>{mode==="notes"?"Back to messages":isBrand?"Internal notes":"Private notes"}</MenuItem>}
                    <MenuItem onClick={()=>{onPref({muted:!t.muted});setMenu(false);}}>{t.muted?"Unmute":"Mute"} conversation</MenuItem>
                    <MenuItem onClick={()=>{onPref({archived:!t.archived});setMenu(false);}}>{t.archived?"Unarchive":"Archive"} conversation</MenuItem>
                    <ThreadMenu t={t} caps={caps} Item={MenuItem} close={()=>setMenu(false)} setTool={setTool}/>
                  </div>
                )}
              </div>
            </div>
          </div>
        </header>

        {/* collaboration context */}
        {context.length>0&&(
          <div className="flex shrink-0 items-center gap-gutter-sm border-b border-card-border bg-periwinkle-container/40 px-gutter-lg py-2 text-on-periwinkle-container">
            <Handshake size={16} className="shrink-0"/>
            <p className="type-body-sm truncate">{context.join(" · ")}</p>
          </div>
        )}

        {(error||live.error)&&<div role="alert" className="type-body-sm flex shrink-0 justify-between gap-gutter-md bg-unread-container px-gutter-lg py-2 text-bad">{error||live.error}<button className="shrink-0 underline" onClick={()=>{setError("");live.refresh();}}>Dismiss / retry</button></div>}
        {/* pinned banner */}
        {mode === "chat" && pinned.length > 0 && (
          <button onClick={() => { const i = pinIdx % pinned.length; goTo(pinned[i].id); setPinIdx(i + 1); }} className="flex shrink-0 items-center gap-gutter-md border-b border-card-border bg-surface-container-low px-gutter-lg py-2 text-left" data-testid="pinned-banner">
            <Pin size={14} className="shrink-0" />
            <div className="min-w-0 flex-1"><p className="type-label-sm">Pinned message {pinned.length > 1 ? `${(pinIdx % pinned.length) + 1} of ${pinned.length}` : ""}</p><p className="type-body-sm truncate text-on-surface-variant">{preview(pinned[pinIdx % pinned.length])}</p></div>
          </button>
        )}

        {/* messages */}
        <div className="relative min-h-0 flex-1 bg-surface-container-low">
          <div aria-hidden className="pointer-events-none absolute inset-0 bg-outline-variant opacity-70" style={{ maskImage: PATTERN, maskSize: "180px 180px" }} />
          <div className="relative flex h-full flex-col gap-gutter-lg overflow-y-auto p-gutter-xl max-sm:p-gutter-md" data-testid="messages">
            <ThreadBanner caps={caps}/>
            <ThreadDialogs t={t} caps={caps} reload={reloadCaps} tool={tool} onClose={()=>setTool(null)}/>
            {mode==="notes"&&<p className="type-label-sm mx-auto w-fit rounded-full border border-card-border bg-surface-container-lowest px-3 py-1 text-center text-on-surface-variant">{isBrand?"Brand-internal notes. The creator never sees these.":"Private to the creator side. The brand never sees these."}</p>}
            {mode==="chat"&&live.cursor&&<button className="type-label-sm mx-auto block shrink-0 rounded-full border border-card-border bg-surface-container-lowest px-3 py-1.5" onClick={live.older}>Load older messages</button>}
            {mode === "notes" ? (
              <>{notes.map((n) => <div key={n.id} className="ml-auto max-w-[82%] rounded-xl rounded-tr-none border border-card-border bg-periwinkle-container px-gutter-lg py-gutter-md text-on-periwinkle-container"><p className="type-label-sm">{n.by}</p><p className="type-body-md whitespace-pre-wrap">{n.text}</p></div>)}{notes.length === 0 && <p className="type-body-md text-center text-on-surface-variant">No notes yet.</p>}</>
            ) : groups.map((g) => (
              <div key={g.key} className="flex flex-col gap-gutter-lg">
                <div className="flex justify-center"><span className="type-label-sm rounded-full border border-card-border bg-surface-container-lowest px-3 py-1 text-on-surface-variant">{dayLabel(g.key)}</span></div>
                {g.items.map(({ m, i }) => (
                  <AnimatedListItem key={m.id} animate={i >= initial.current}>
                    {m.from === "system" ? <p className="type-label-sm mx-auto w-fit max-w-[80%] rounded-full border border-card-border bg-surface-container-lowest px-3 py-1 text-center text-on-surface-variant">{m.text}</p> : (
                      <Bubble m={m} mine={m.mine} myName={myName} q={panel === "search" ? sq.trim() : ""} active={activeId === m.id} flash={flash === m.id} canPin={canChat} onPin={()=>pin(m)} receipt={receipt(m)} replyText={msgs.find(x=>x.id===m.replyTo)?.text} onReply={()=>setReply(m)} onReact={()=>action("/messages/"+m.id+"/reactions","POST",{emoji:"👍",active:!m.reactions.some(x=>x.emoji==="👍"&&x.mine)})} onEdit={()=>{const body=window.prompt("Edit message",m.text);if(body?.trim())action("/messages/"+m.id,"PATCH",{body});}} onDelete={()=>{if(window.confirm("Delete message?"))action("/messages/"+m.id,"DELETE");}} onOpen={setLight} />
                    )}
                  </AnimatedListItem>
                ))}
              </div>
            ))}
            <div ref={endRef} />
          </div>
          {drag && <div className="type-title-lg absolute inset-0 z-20 grid place-items-center bg-surface-container-lowest/85">Drop a file to send</div>}
        </div>

        <Composer key={mode} caps={caps} t={t} canChat={mode==="notes"?!!t.can_notes_write:canChat} mode={mode} send={send} toast={toast} onType={live.type} reply={reply} clearReply={()=>setReply(null)} />
      </div>

      {/* side panels */}
      {panel && (
        <aside className="flex w-80 shrink-0 flex-col overflow-hidden rounded-xl border border-card-border bg-surface-container-lowest max-2xl:absolute max-2xl:inset-y-0 max-2xl:right-0 max-2xl:z-40 max-2xl:max-w-full max-2xl:shadow-card-hover" data-testid={`panel-${panel}`}>
          <div className="flex shrink-0 items-center gap-gutter-md border-b border-card-border px-gutter-lg py-gutter-lg"><button onClick={() => setPanel(null)} aria-label="Close panel" className="text-on-surface-variant hover:text-on-surface"><X size={18} /></button><p className="type-title-md">{panel === "search" ? "Search messages" : panel === "media" ? "Media, links and docs" : "Pinned messages"}</p></div>
          {panel === "search" && <SearchPanel sq={sq} setSq={setSq} matches={matches} idx={idx} setIdx={setIdx} />}
          {panel === "media" && <MediaPanel msgs={msgs} onGo={(id) => { goTo(id); }} onOpen={setLight} />}
          {panel === "pinned" && <PinnedPanel pinned={pinned} canPin={canChat} onGo={goTo} onUnpin={pin} />}
        </aside>
      )}

      {light && <Lightbox m={light} onClose={() => setLight(null)} />}
    </section>
  );
}

const IconBtn = ({ label, active, onClick, children, className }) => <button type="button" onClick={onClick} aria-label={label} title={label} className={cn("grid size-7 shrink-0 place-items-center rounded-full text-on-surface-variant transition-colors duration-state-change hover:bg-surface-container-lowest hover:text-on-surface", active && "bg-primary text-on-primary hover:bg-primary hover:text-on-primary", className)}>{children}</button>;
const MenuItem = ({ children, onClick, disabled }) => <button disabled={disabled} onClick={onClick} className="type-body-md block w-full px-gutter-lg py-2 text-left text-on-surface hover:bg-surface-container-low disabled:opacity-40">{children}</button>;

// ---------- bubble ----------
function SecureMedia({media,kind,id,mine,onOpen,thumb=false,light=false}) {
  const [url,setUrl]=useState(""),[error,setError]=useState(""),[retry,setRetry]=useState(0);
  useEffect(()=>{if(kind==="file")return;let dead=false;setError("");setUrl("");attachmentURL(media.id,true).then(v=>{if(!dead)setUrl(v);}).catch(e=>{if(!dead)setError(e.message);});return()=>{dead=true;};},[media.id,kind,retry]);
  const download=async()=>{try{const u=await attachmentURL(media.id);window.location.assign(u);}catch(e){setError(e.message);}};
  if(kind==="file")return <><button onClick={download} className="flex w-full items-center gap-gutter-md rounded-lg border border-card-border bg-surface-container-low p-2.5 text-left text-on-surface"><FileText size={24} className="shrink-0 text-on-surface-variant"/><span className="min-w-0 flex-1"><span className="type-body-md block truncate">{media.name}</span><span className="type-body-sm text-on-surface-variant">{kb(media.size)}</span></span><Download size={16}/></button>{error&&<p role="alert" className="type-body-sm text-bad">{error}</p>}</>;
  if(error)return <button onClick={()=>setRetry(x=>x+1)} className="type-body-sm underline">{error} · Retry preview</button>;
  if(!url)return <span className="type-body-sm text-on-surface-variant">Loading {media.name}…</span>;
  const failed=()=>setError("Preview unavailable");
  if(kind==="voice")return <VoicePlayer id={id+media.id} src={url} duration={media.duration} mine={mine} onError={failed}/>;
  if(kind==="image")return light?<img src={url} onError={failed} alt={media.name} className="max-h-full max-w-full object-contain"/>:<img onClick={onOpen} src={url} onError={failed} alt={media.name} className={thumb?"size-full object-cover":"max-h-64 max-w-full cursor-pointer rounded-lg object-cover"}/>;
  return <video onError={failed} src={url} controls={!thumb} autoPlay={light} className={light?"max-h-full max-w-full":thumb?"size-full object-cover":"max-h-64 max-w-full rounded-lg"}/>;
}
function Bubble({ m, mine, myName, q, active, flash, canPin, onPin, onOpen, receipt, replyText, onReply, onReact, onEdit, onDelete }) {
  const [open,setOpen]=useState(false);
  const copy=()=>{navigator.clipboard?.writeText(m.text||m.media?.name||"");setOpen(false);};
  const media=m.media;
  const download=async()=>{try{window.location.assign(await attachmentURL(media.id));}catch(e){window.alert(e.message);}};
  const thumbs=m.reactions.find(r=>r.emoji==="👍");
  const others=m.reactions.filter(r=>r.emoji!=="👍");
  const act="type-label-sm hover:text-on-surface";
  return (
    <div id={`msg-${m.id}`} className={cn("group flex max-w-[82%] items-start gap-gutter-sm max-sm:max-w-full", mine ? "ml-auto flex-row-reverse" : "mr-auto")}>
      <Avatar name={mine ? myName : m.by} size={32} className={mine ? "border-primary bg-primary text-on-primary" : undefined} />
      <div className={cn("relative flex min-w-0 flex-col gap-gutter-xs", mine ? "items-end" : "items-start")}>
        <div className={cn("flex min-w-0 max-w-full flex-col gap-gutter-xs rounded-xl border border-card-border px-gutter-lg py-gutter-md shadow-card transition-shadow", mine ? "rounded-tr-none bg-periwinkle-container text-on-periwinkle-container" : "rounded-tl-none bg-surface-container-lowest text-on-surface", (active || flash) && "ring-2 ring-primary")}>
          <div className="flex items-center justify-between gap-gutter-lg">
            <span className={cn("type-label-sm truncate", !mine && "text-on-surface-variant")}>{mine?"You":m.label||m.by}</span>
            <span className="type-body-sm inline-flex shrink-0 items-center gap-1 tabular-nums text-on-surface-variant">{m.pinned && <Pin size={11} />}{m.edited&&"edited · "}{timeOf(m)}{mine&&(receipt==="sent"?<Check size={14}/>:<CheckCheck size={15} className={receipt==="read"?"text-info":""}/>)}</span>
          </div>
          {m.replyTo&&<p className="type-body-sm border-l-2 border-primary pl-2 text-on-surface-variant">{replyText||"Earlier message"}</p>}
          {m.attachments.map(f=><SecureMedia key={f.id} id={m.id} media={f} kind={f.kind} mine={mine} onOpen={()=>onOpen({...m,kind:f.kind,media:f})}/>)}
          {m.text && <p className="type-body-md whitespace-pre-wrap break-words"><Rich text={m.text} q={q} /></p>}
        </div>
        {!m.deleted&&<div className="flex flex-wrap items-center gap-x-gutter-sm gap-y-1 rounded-2xl border border-card-border bg-surface-container-lowest/90 px-2.5 py-1 text-on-surface-variant">
          {canPin&&<><button className={act} onClick={onReply}>Reply</button><button className={act} onClick={onPin}>{m.pinned?"Unpin":"Pin"}</button>{mine&&m.kind==="text"&&<button className={act} onClick={onEdit}>Edit</button>}{mine&&<button className="type-label-sm hover:text-bad" onClick={onDelete}>Delete</button>}</>}
          <span className="inline-flex items-center gap-gutter-sm border-l border-card-border pl-1.5 text-on-surface">
            {canPin
              ? <button aria-label="React with thumbs up" aria-pressed={!!thumbs?.mine} className="type-label-sm inline-flex items-center gap-1 tabular-nums" onClick={onReact}><ThumbsUp size={13} className={thumbs?.mine?"fill-accent-lime":""}/>{thumbs?.count}</button>
              : thumbs && <span className="type-label-sm inline-flex items-center gap-1 tabular-nums"><ThumbsUp size={13}/>{thumbs.count}</span>}
            {others.map(r=><span key={r.emoji} className="type-label-sm tabular-nums">{r.emoji} {r.count}</span>)}
            <button aria-label="Message options" onClick={()=>setOpen(v=>!v)} className="hover:text-on-surface"><MoreVertical size={13}/></button>
          </span>
        </div>}
        {open && !m.deleted && (
          <div className={cn("absolute top-7 z-20 w-40 overflow-hidden rounded-lg border border-card-border bg-surface-container-lowest py-1 text-on-surface shadow-card-hover", mine ? "right-1" : "left-1")} onMouseLeave={() => setOpen(false)}>
            {(m.text || media) && <button onClick={copy} className={cn("type-body-md flex w-full items-center gap-2 px-3 py-2 text-left", panelItem)}><Copy size={14} />Copy</button>}
            {media&&<button onClick={download} className={cn("type-body-md flex w-full items-center gap-2 px-3 py-2", panelItem)}><Download size={14}/>Download</button>}
          </div>
        )}
      </div>
    </div>
  );
}

// ---------- composer ----------
function Composer({ t, canChat, mode, send, toast,onType,reply,clearReply,caps }) {
  const [text, setText] = useState("");
  const [emoji, setEmoji] = useState(false);
  const [attach, setAttach] = useState(false);
  const [rec, setRec] = useState(false);
  const [pending, setPending] = useState(null);
  const [caption,setCaption]=useState(""),[busy,setBusy]=useState(false),[status,setStatus]=useState("");
  const draftId=useRef(null),mediaId=useRef(null),operation=useRef(null),guard=useRef(false);
  const revoke=useRef(null),mounted=useRef(true);
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;operation.current?.abort();if(revoke.current)URL.revokeObjectURL(revoke.current);};},[]);
  const cancelPending=()=>{operation.current?.abort();guard.current=false;if(revoke.current)URL.revokeObjectURL(revoke.current);revoke.current=null;mediaId.current=null;setPending(null);setStatus("");setBusy(false);};
  const area = useRef(null);
  const wrap = useRef(null);
  const photo = useRef(null);
  const doc = useRef(null);

  useEffect(() => { const h = (e) => { if (wrap.current && !wrap.current.contains(e.target)) { setEmoji(false); setAttach(false); } }; document.addEventListener("mousedown", h); return () => document.removeEventListener("mousedown", h); }, []);
  useEffect(() => { const a = area.current; if (a) { a.style.height = "auto"; a.style.height = Math.min(a.scrollHeight, 120) + "px"; a.style.overflowY = a.scrollHeight > 120 ? "auto" : "hidden"; } }, [text]);

  const take=async(file)=>{
    if(!file||mode!=="chat"||!canChat||guard.current)return;
    if(file.size>MAX_BYTES||!file.size){toast("File is empty or exceeds 100 MB.");return;}
    cancelPending();const url=URL.createObjectURL(file);revoke.current=url;setPending({file,name:file.name,mime:file.type,size:file.size,url,kind:kindOf(file.type||""),fileId:null});setCaption("");setAttach(false);
  };
  useEffect(() => { const h = (e) => take(e.detail); window.addEventListener("inbox-file", h); return () => window.removeEventListener("inbox-file", h); }); // eslint-disable-line react-hooks/exhaustive-deps

  const insert = (e) => {
    const a = area.current;
    const s = a?.selectionStart ?? text.length, en = a?.selectionEnd ?? text.length;
    draftId.current=null;setText(text.slice(0, s) + e + text.slice(en));if(mode==="chat")onType();
    requestAnimationFrame(() => { a?.focus(); a?.setSelectionRange(s + e.length, s + e.length); });
  };
  // Each send button follows its own permission; a message with a link also needs the link permission.
  const may=caps?.actions||null;
  const linked=/(?:https?:\/\/|www\.)\S/i.test(text);
  const blocked=!!may&&(mode==="notes"?!may.notes_write:(!may.send_text||(linked&&!may.send_link)));
  const blockedWhy=blocked?(mode!=="notes"&&may.send_text&&linked?"You may not send links here.":"You may not send messages here."):"";
  const submit=async()=>{if(!text.trim()||guard.current||blocked)return;guard.current=true;setBusy(true);draftId.current||=crypto.randomUUID();const ok=await send({text,clientId:draftId.current});if(mounted.current){if(ok){setText("");setEmoji(false);draftId.current=null;}setBusy(false);}guard.current=false;};
  const sendMedia=async()=>{
    if(!pending||guard.current)return;
    guard.current=true;setBusy(true);const controller=new AbortController();operation.current=controller;let fileId=pending.fileId;
    try{
      if(!fileId){setStatus("Uploading…");const up=await uploadFile(t.id,pending.file,controller.signal);fileId=up.id;if(controller.signal.aborted)return;setPending(old=>old?{...old,fileId}:old);}
      // Keep waiting for the scan, but don't show the user an alarming status while it runs.
      setStatus("");
      let scan=await attachmentStatus(fileId,controller.signal);
      while(scan==="pending"){await new Promise(r=>setTimeout(r,3000));if(controller.signal.aborted)return;scan=await attachmentStatus(fileId,controller.signal);}
      if(controller.signal.aborted)return;
      if(scan!=="clean")throw Error("File rejected by security scan");
      mediaId.current||=crypto.randomUUID();setStatus("Sending…");
      if(await send({text:caption,fileId,clientId:mediaId.current}))cancelPending();else if(mounted.current)setStatus("Send failed. Retry.");
    }catch(e){if(!controller.signal.aborted&&mounted.current){setStatus(e.message);toast(e.message);}}
    finally{if(operation.current===controller){guard.current=false;if(mounted.current)setBusy(false);}}
  };
  const sendVoice=async({blob})=>{setRec(false);const ext=blob.type.startsWith("audio/mp4")?"mp4":blob.type.startsWith("audio/ogg")?"ogg":"webm";await take(new File([blob],"Voice message."+ext,{type:blob.type}));};
  if (!canChat) return <div className="type-body-md shrink-0 border-t border-card-border bg-surface-container-low px-gutter-lg py-gutter-lg text-center text-on-surface-variant">You have read-only access to this thread.</div>;
  return (
    <div ref={wrap} className="relative shrink-0 border-t border-card-border bg-surface-container-lowest p-gutter-md">
      {reply&&mode==="chat"&&<div className="type-body-sm mb-2 flex items-center justify-between gap-gutter-md rounded-lg bg-surface-container-low px-gutter-md py-1.5 text-on-surface-variant"><span className="min-w-0 truncate">Replying to {reply.by}: {reply.text}</span><button aria-label="Cancel reply" onClick={clearReply}><X size={14}/></button></div>}
      {emoji && <div className="absolute bottom-full left-gutter-md z-30 mb-1"><EmojiPicker onPick={insert} /></div>}
      {attach && mode === "chat" && (
        <div className="absolute bottom-full left-12 z-30 mb-1 w-52 overflow-hidden rounded-lg border border-card-border bg-surface-container-lowest py-1.5 shadow-card-hover">
          <button disabled={!!may&&!may.send_media} title={may&&!may.send_media?"You may not send photos or videos here.":""} onClick={() => photo.current.click()} className="type-body-md flex w-full items-center gap-gutter-md px-gutter-lg py-2.5 hover:bg-surface-container-low disabled:opacity-40"><ImageIcon size={18} className="text-on-surface-variant" />Photos and videos</button>
          <button disabled={!!may&&!may.send_document} title={may&&!may.send_document?"You may not send documents here.":""} onClick={() => doc.current.click()} className="type-body-md flex w-full items-center gap-gutter-md px-gutter-lg py-2.5 hover:bg-surface-container-low disabled:opacity-40"><FileText size={18} className="text-on-surface-variant" />Document</button>
        </div>
      )}
      <input ref={photo} type="file" accept="image/*,video/*" hidden data-testid="file-photo" onChange={(e) => { take(e.target.files[0]); e.target.value = ""; }} />
      <input ref={doc} type="file" hidden data-testid="file-doc" onChange={(e) => { take(e.target.files[0]); e.target.value = ""; }} />
      {rec ? <div className="flex items-center"><Recorder onSend={sendVoice} onCancel={() => setRec(false)} onError={(m) => { setRec(false); toast(m); }} /></div> : (
        <div className="flex items-center gap-gutter-xs rounded-2xl border border-card-border bg-surface-container-low p-1.5 focus-within:border-primary">
          <IconBtn className="size-8" label="Emoji" active={emoji} onClick={() => { setEmoji((v) => !v); setAttach(false); }}><Smile size={18} /></IconBtn>
          {mode === "chat" && <IconBtn className="size-8" label="Attach" active={attach} onClick={() => { setAttach((v) => !v); setEmoji(false); }}><Paperclip size={18} /></IconBtn>}
          <textarea ref={area} rows={1} value={text} onChange={(e) => {draftId.current=null;setText(e.target.value);if(mode==="chat")onType();}} disabled={busy} maxLength={8000} placeholder={mode === "notes" ? "Add a private note" : "Type a message"} data-testid="composer"
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }}
            className="type-body-md max-h-32 min-h-8 min-w-0 flex-1 resize-none overflow-hidden bg-transparent px-gutter-sm py-1.5 text-on-surface outline-none [scrollbar-width:none] placeholder:text-on-surface-variant [&::-webkit-scrollbar]:hidden" />
          {mode==="chat"&&<button onClick={()=>setRec(true)} aria-label="Record voice message" data-testid="mic" disabled={busy||(!!may&&!may.send_voice)} title={may&&!may.send_voice?"You may not send voice notes here.":""} className="grid size-8 shrink-0 place-items-center rounded-full text-on-surface-variant hover:bg-surface-container-lowest hover:text-on-surface disabled:opacity-40"><Mic size={18}/></button>}
          <button onClick={submit} disabled={busy||!text.trim()||blocked} aria-label="Send" data-testid="send" title={blockedWhy} className="grid size-9 shrink-0 place-items-center rounded-full bg-accent-lime text-on-accent-lime transition-opacity hover:opacity-90 disabled:opacity-50"><Send size={18}/></button>
        </div>
      )}
      {pending && (
        <div className="fixed inset-0 z-50 flex flex-col bg-surface-container-lowest/95" data-testid="attach-preview">
          <div className="flex items-center gap-gutter-md border-b border-card-border px-gutter-lg py-gutter-md"><button onClick={cancelPending} disabled={status==="Sending…"} aria-label="Cancel upload"><X size={20} /></button><p className="type-title-md">{pending.name}</p><span className="type-body-sm text-on-surface-variant">{kb(pending.size)}</span></div>
          <div className="grid flex-1 place-items-center overflow-hidden p-6">
            {pending.kind === "image" && <img src={pending.url} alt="" className="max-h-full max-w-full rounded-lg object-contain" />}
            {pending.kind === "video" && <video src={pending.url} controls className="max-h-full max-w-full rounded-lg" />}
            {pending.kind === "voice" && <audio src={pending.url} controls />}
            {pending.kind === "file" && <div className="text-center"><FileText size={72} className="mx-auto text-on-surface-variant" /><p className="type-title-md mt-3">{pending.name}</p><p className="type-body-sm text-on-surface-variant">No preview available</p></div>}
          </div>
          {status&&<p role="status" className="type-body-md px-6 py-2">{status}</p>}<div className="flex items-center gap-gutter-md border-t border-card-border px-6 py-gutter-md"><input autoFocus disabled={busy} value={caption} onChange={(e) => {mediaId.current=null;setCaption(e.target.value);}} onKeyDown={(e) => e.key === "Enter" && sendMedia()} placeholder="Add a caption" className="type-body-md h-11 flex-1 rounded-full border border-card-border bg-surface-container-low px-gutter-lg outline-none placeholder:text-on-surface-variant focus:border-primary" /><PulsatingButton onClick={sendMedia} disabled={busy} aria-label="Send file" data-testid="send-media" pulseColor="var(--ds-color-accent-lime)" className="size-11 bg-accent-lime text-on-accent-lime"><Send size={20} /></PulsatingButton></div>
        </div>
      )}
    </div>
  );
}

// ---------- panels ----------
function SearchPanel({ sq, setSq, matches, idx, setIdx }) {
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="p-3">
        <div className="relative"><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-on-surface-variant" /><input autoFocus value={sq} onChange={(e) => setSq(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && matches.length) setIdx((i) => (e.shiftKey ? (i - 1 + matches.length) % matches.length : (i + 1) % matches.length)); }} placeholder="Search in this chat" className={searchCls} data-testid="thread-search" /></div>
        {sq.trim() && <div className="mt-2 flex items-center justify-between text-xs text-on-surface-variant"><span data-testid="match-count">{matches.length ? `${idx + 1} of ${matches.length}` : "No results"}</span><span className="flex gap-1"><button disabled={!matches.length} onClick={() => setIdx((i) => (i - 1 + matches.length) % matches.length)} aria-label="Previous match" className="rounded p-1 hover:bg-surface-container-low disabled:opacity-40"><ChevronUp size={16} /></button><button disabled={!matches.length} onClick={() => setIdx((i) => (i + 1) % matches.length)} aria-label="Next match" className="rounded p-1 hover:bg-surface-container-low disabled:opacity-40"><ChevronDown size={16} /></button></span></div>}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {!sq.trim() && <p className="type-body-md px-6 py-10 text-center text-on-surface-variant">Search for messages, file names and links in this chat.</p>}
        {matches.map((m, i) => (
          <BlurFade key={m.id} duration={0.2}>
            <button onClick={() => setIdx(i)} className={cn("block w-full border-b border-card-border px-4 py-2.5 text-left hover:bg-surface-container-low", i === idx && "bg-surface-container-low")}>
              <p className="text-xs text-on-surface-variant">{m.by} · {dayLabel(dayKey(m))} {timeOf(m)}</p>
              <p className="line-clamp-2 text-sm"><Rich text={preview(m)} q={sq.trim()} /></p>
            </button>
          </BlurFade>
        ))}
      </div>
    </div>
  );
}

function MediaPanel({ msgs, onGo, onOpen }) {
  const [tab, setTab] = useState("media");
  const [q, setQ] = useState("");
  const ql = q.trim().toLowerCase();
  const items = useMemo(() => {
    const source = msgs.filter((m) => m.from !== "system");
    const real=source.flatMap(m=>m.attachments.map(f=>({...m,media:f,kind:f.kind})));
    const links = source.flatMap((m) => (m.text?.match(URL_RE) || []).map((u) => ({ m, u })));
    return {
      media: real.filter((m) => ["image", "video"].includes(m.kind)),
      docs: real.filter((m) => m.kind === "file"),
      voice: real.filter((m) => m.kind === "voice"),
      links,
    };
  }, [msgs]);
  const fil = (arr, f) => (ql ? arr.filter((x) => f(x).toLowerCase().includes(ql)) : arr);
  const media = fil(items.media, (m) => `${m.media.name} ${m.text}`);
  const docs = fil(items.docs, (m) => `${m.media.name} ${m.text}`);
  const voice = fil(items.voice, (m) => `${m.by} ${m.media.name}`);
  const links = fil(items.links, (x) => `${x.u} ${x.m.by}`);
  const tabs = [["media", "Media", items.media.length], ["docs", "Docs", items.docs.length], ["voice", "Voice", items.voice.length], ["links", "Links", items.links.length]];
  const empty = <p className="type-body-md px-6 py-10 text-center text-on-surface-variant">{ql ? "Nothing matches your search." : "Nothing shared yet."}</p>;
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="p-3"><div className="relative"><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-on-surface-variant" /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search media, files and links" className={searchCls} data-testid="media-search" /></div></div>
      <div className="flex border-b border-card-border px-2">{tabs.map(([k, l, n]) => <button key={k} onClick={() => setTab(k)} className={cn("flex-1 border-b-2 px-2 py-2 text-[13px]", tab === k ? "border-primary text-on-surface" : "border-transparent text-on-surface-variant")}>{l} {n}</button>)}</div>
      <div className="min-h-0 flex-1 overflow-y-auto p-2" data-testid={`media-${tab}`}>
        {tab === "media" && (media.length ? <div className="grid grid-cols-3 gap-1">{media.map((m) => <button key={m.media.id} onClick={() => onOpen(m)} className="relative aspect-square overflow-hidden rounded bg-surface-container-low" title={m.media.name}><SecureMedia media={m.media} kind={m.kind} id={m.id} thumb/>{m.kind==="video"&&<Play size={22} className="absolute inset-0 m-auto text-white" fill="white"/>}</button>)}</div> : empty)}
        {tab === "docs" && (docs.length ? docs.map((m) => <button key={m.media.id} onClick={() => onGo(m.id)} className="flex w-full items-center gap-3 rounded-lg px-2 py-2.5 text-left hover:bg-surface-container-low"><FileText size={24} className="shrink-0 text-on-surface-variant" /><span className="min-w-0 flex-1"><span className="block truncate text-sm">{m.media.name}</span><span className="text-xs text-on-surface-variant">{kb(m.media.size)} · {m.by}</span></span></button>) : empty)}
        {tab === "voice" && (voice.length ? voice.map((m) => <button key={m.media.id} onClick={() => onGo(m.id)} className="flex w-full items-center gap-3 rounded-lg px-2 py-2.5 text-left hover:bg-surface-container-low"><Mic size={20} className="shrink-0 text-on-surface" /><span className="min-w-0 flex-1"><span className="block text-sm">{m.by}</span><span className="text-xs text-on-surface-variant">Voice note · {dayLabel(dayKey(m))}</span></span></button>) : empty)}
        {tab === "links" && (links.length ? links.map((x, i) => <div key={i} className="flex items-center gap-3 rounded-lg px-2 py-2.5 hover:bg-surface-container-low"><Link2 size={20} className="shrink-0 text-on-surface-variant" /><span className="min-w-0 flex-1"><a href={x.u} target="_blank" rel="noreferrer" className="block truncate text-sm text-info">{x.u}</a><button onClick={() => onGo(x.m.id)} className="text-xs text-on-surface-variant hover:underline">{x.m.by} · go to message</button></span></div>) : empty)}
      </div>
    </div>
  );
}

function PinnedPanel({ pinned, canPin, onGo, onUnpin }) {
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      {pinned.length === 0 && <p className="type-body-md px-6 py-10 text-center text-on-surface-variant">No pinned messages. Choose Pin on a message. Up to 3 can be pinned.</p>}
      {pinned.map((m) => (
        <div key={m.id} className="border-b border-card-border px-4 py-3">
          <p className="text-xs text-on-surface-variant">{m.by} · pinned</p>
          <button onClick={() => onGo(m.id)} className="mt-0.5 block w-full text-left text-sm hover:underline">{preview(m)}</button>
          <button disabled={!canPin} onClick={() => onUnpin(m)} className="mt-1.5 flex items-center gap-1 text-xs text-on-surface disabled:opacity-40"><PinOff size={12} />Unpin</button>
        </div>
      ))}
    </div>
  );
}

function Lightbox({ m, onClose }) {
  useEffect(() => { const h = (e) => e.key === "Escape" && onClose(); window.addEventListener("keydown", h); return () => window.removeEventListener("keydown", h); }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-black/90" onClick={onClose} data-testid="lightbox">
      <div className="flex items-center gap-3 px-5 py-3 text-white" onClick={(e) => e.stopPropagation()}><button onClick={onClose} aria-label="Close"><ArrowLeft size={20} /></button><p className="flex-1 truncate text-sm">{m.by} · {m.media.name}</p><button aria-label="Download" onClick={async()=>{try{window.location.assign(await attachmentURL(m.media.id));}catch(e){window.alert(e.message);}}}><Download size={20}/></button></div>
      <div className="grid flex-1 place-items-center overflow-hidden p-6" onClick={(e) => e.stopPropagation()}>
        <SecureMedia media={m.media} kind={m.kind} id={m.id} light/>
      </div>
      {m.text && <p className="pb-6 text-center text-sm text-white">{m.text}</p>}
    </div>
  );
}
