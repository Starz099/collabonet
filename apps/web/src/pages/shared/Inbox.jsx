import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft, ChevronDown, ChevronUp, Copy, Download, FileText, Image as ImageIcon, Link2, Mic, MoreVertical, Paperclip, Pin, PinOff,
  Play, Search, Send, Smile, Star, X,
} from "lucide-react";
import { useApp } from "../../store.jsx";
import { creatorById } from "../../lib/data.js";
import { authorize, brandMay, creatorCan } from "../../lib/perms.js";
import { exportChat } from "../../lib/export.js";
import { ProposeContract } from "../../components/TermsForm.jsx";
import { EmojiPicker } from "../../components/inbox/EmojiPicker.jsx";
import { Recorder, VoicePlayer, fmtDur } from "../../components/inbox/Voice.jsx";
import { AnimatedListItem } from "../../components/magicui/animated-list.jsx";
import { DotPattern } from "../../components/magicui/dot-pattern.jsx";
import { PulsatingButton } from "../../components/magicui/pulsating-button.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";
import { cn } from "../../lib/cn.js";

const MAX_BYTES = 3 * 1024 * 1024;
const READ_KEY = "collabonet-read-v1";
const FAV_KEY = "collabonet-fav-v1";
const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
const save = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* ignore */ } };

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

// ---------- helpers ----------
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const URL_RE = /(https?:\/\/[^\s]+)/g;
const dayKey = (m) => (m.t.length > 10 ? new Date(m.t).toLocaleDateString("en-CA") : m.t);
const timeOf = (m) => (m.t.length > 10 ? new Date(m.t).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }) : "");
const dayLabel = (key) => {
  const today = new Date().toLocaleDateString("en-CA");
  const y = new Date(Date.now() - 864e5).toLocaleDateString("en-CA");
  if (key === today) return "Today";
  if (key === y) return "Yesterday";
  return new Date(key + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });
};
const kb = (n) => (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const preview = (m) => (!m ? "" : m.kind === "voice" ? `🎤 Voice message (${fmtDur(m.media?.duration || 0)})` : m.kind === "image" ? `📷 ${m.text || "Photo"}` : m.kind === "video" ? `🎥 ${m.text || "Video"}` : m.kind === "file" ? `📄 ${m.media?.name}` : m.text);
const searchable = (m) => `${m.text || ""} ${m.media?.name || ""}`.toLowerCase();

function Rich({ text, q }) {
  const parts = text.split(URL_RE);
  return parts.map((p, i) => {
    if (/^https?:\/\//.test(p)) return <a key={i} href={p} target="_blank" rel="noreferrer" className="break-all text-[#027eb5] underline">{p}</a>;
    if (!q) return <Fragment key={i}>{p}</Fragment>;
    return <Fragment key={i}>{p.split(new RegExp(`(${esc(q)})`, "ig")).map((x, k) => (x.toLowerCase() === q.toLowerCase() ? <mark key={k} className="rounded bg-[#ffd279] px-0.5 text-black">{x}</mark> : x))}</Fragment>;
  });
}

const DarkAvatar = ({ name, size = 40 }) => (
  <span style={{ width: size, height: size, fontSize: size * 0.36 }} className="grid shrink-0 place-items-center rounded-full bg-[#dfe5e7] font-medium text-[#54656f]">{name.split(" ").map((x) => x[0]).slice(0, 2).join("")}</span>
);

const readFile = (file) => new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(file); });
const kindOf = (mime) => (mime.startsWith("image/") ? "image" : mime.startsWith("video/") ? "video" : "file");

// ---------- main ----------
export default function Inbox() {
  const { state, session, act } = useApp();
  const { threadId } = useParams();
  const nav = useNavigate();
  const base = session.persona === "brand" ? "/brand" : "/creator";
  const isBrand = session.persona === "brand";
  const p = session.person;
  const threads = useMemo(() => visibleThreads(state, session), [state, session]);
  const t = threads.find((x) => x.id === threadId) || (threadId ? null : threads[0]);

  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("all");
  const [read, setRead] = useState(() => load(READ_KEY, {}));
  const [favs, setFavs] = useState(() => load(FAV_KEY, []));
  const rk = (th) => `${session.persona}:${th.id}`;
  const myMsgs = (th) => th.messages.filter((m) => m.from !== "system");
  const unread = (th) => { const ms = myMsgs(th); const i = ms.findIndex((m) => m.id === read[rk(th)]); return ms.slice(i + 1).filter((m) => m.from !== session.persona).length; };

  useEffect(() => {
    if (!t) return;
    const last = myMsgs(t).at(-1);
    if (last && read[rk(t)] !== last.id) { const n = { ...read, [rk(t)]: last.id }; setRead(n); save(READ_KEY, n); }
  }, [t?.id, t?.messages.length]); // eslint-disable-line react-hooks/exhaustive-deps

  const nameOf = (x) => (x.kind === "collab" ? creatorById(x.withId === session.creatorId ? x.creatorId : x.withId).name : isBrand ? creatorById(x.creatorId).name : "Lumen Beverages");
  const ql = q.trim().toLowerCase();
  const list = threads.filter((x) => {
    if (filter === "unread" && !unread(x)) return false;
    if (filter === "fav" && !favs.includes(x.id)) return false;
    return !ql || nameOf(x).toLowerCase().includes(ql) || x.messages.some((m) => searchable(m).includes(ql));
  });
  const toggleFav = (id) => { const n = favs.includes(id) ? favs.filter((x) => x !== id) : [...favs, id]; setFavs(n); save(FAV_KEY, n); };

  if (threads.length === 0) return <div className="m-6 rounded-2xl border border-line bg-white p-10 text-center"><p className="font-medium">No conversations yet</p><p className="mt-1 text-sm text-muted">A thread appears here as soon as the other side accepts an invite, an application or a walk-in spot.</p></div>;

  return (
    <div className="flex h-full min-h-0 w-full overflow-hidden bg-white text-[#111b21]" data-testid="inbox">
      {/* chat list */}
      <aside className="flex w-[22rem] shrink-0 flex-col border-r border-[#e9edef] max-lg:w-64">
        <div className="px-4 pb-2 pt-4"><h1 className="text-xl font-semibold">Chats</h1></div>
        <div className="px-3">
          <div className="relative"><Search size={14} className="absolute left-3 top-2.5 text-[#667781]" /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search chats and messages" className="h-9 w-full rounded-lg bg-[#f0f2f5] pl-9 pr-3 text-sm outline-none placeholder:text-[#667781]" data-testid="chat-list-search" /></div>
          <div className="mt-3 flex gap-2 pb-2">
            {[["all", "All"], ["unread", `Unread ${threads.filter((x) => unread(x)).length || ""}`], ["fav", "Favourites"]].map(([k, l]) => <button key={k} onClick={() => setFilter(k)} className={cn("rounded-full border px-3 py-1 text-[13px]", filter === k ? "border-[#00a884]/40 bg-[#d9fdd3] text-[#008069]" : "border-[#e9edef] text-[#667781] hover:bg-[#f5f6f6]")}>{l}</button>)}
          </div>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {list.length === 0 && <p className="p-6 text-center text-sm text-[#667781]">No chats match.</p>}
          {list.map((x) => {
            const hit = ql ? x.messages.find((m) => searchable(m).includes(ql)) : null;
            const last = hit || x.messages.at(-1);
            const n = unread(x);
            return (
              <Link key={x.id} to={`${base}/inbox/${x.id}`} className={cn("flex items-center gap-3 px-3 py-2.5 hover:bg-[#f5f6f6]", t?.id === x.id && "bg-[#f0f2f5]")}>
                <DarkAvatar name={nameOf(x)} size={46} />
                <div className="min-w-0 flex-1 border-b border-[#e9edef] pb-2.5">
                  <div className="flex items-center justify-between gap-2"><p className="truncate text-[15px]">{nameOf(x)}</p><span className={cn("text-xs", n ? "text-[#00a884]" : "text-[#667781]")}>{last && timeOf(last) || (last?.t.length === 10 ? new Date(last.t + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : "")}</span></div>
                  <div className="flex items-center justify-between gap-2"><p className="truncate text-[13px] text-[#667781]">{last?.from === session.persona && last.from !== "system" ? "You: " : ""}{preview(last)}</p>
                    <span className="flex items-center gap-1">{favs.includes(x.id) && <Star size={12} className="fill-[#667781] text-[#667781]" />}{n > 0 && <span className="grid min-w-5 place-items-center rounded-full bg-[#00a884] px-1.5 text-[11px] font-medium text-white">{n}</span>}</span></div>
                </div>
              </Link>
            );
          })}
        </div>
      </aside>

      {/* conversation */}
      {!t ? <div className="grid flex-1 place-items-center text-[#667781]">Thread not found</div> : (
        <Conversation key={t.id} t={t} nameOf={nameOf} fav={favs.includes(t.id)} onFav={() => toggleFav(t.id)} nav={nav} base={base} />
      )}
    </div>
  );
}

// ---------- conversation ----------
function Conversation({ t, nameOf, fav, onFav, nav, base }) {
  const { state, session, act } = useApp();
  const isBrand = session.persona === "brand";
  const p = session.person;
  const canChat = isBrand ? brandMay(p, "chat") && p.role !== "viewer" : creatorCan(state, session, "chat") === "y";
  const deal = state.deals.find((d) => d.creatorId === t.creatorId && d.source.refId === t.source?.refId && d.status !== "closed");
  const canPropose = isBrand && !t.kind && !deal && authorize(state, session, { type: "DEAL_CREATE", threadId: t.id }).ok;

  const [mode, setMode] = useState("chat"); // chat | notes
  const [panel, setPanel] = useState(null); // search | media | pinned
  const [menu, setMenu] = useState(false);
  const [propose, setPropose] = useState(false);
  const [sq, setSq] = useState("");
  const [idx, setIdx] = useState(0);
  const [pinIdx, setPinIdx] = useState(0);
  const [flash, setFlash] = useState(null);
  const [light, setLight] = useState(null);
  const [drag, setDrag] = useState(false);
  const endRef = useRef(null);
  const initial = useRef(t.messages.length).current;
  const notes = isBrand ? t.notesBrand : t.notesCreator;
  const msgs = t.messages;
  const pinned = msgs.filter((m) => m.pinned);
  const matches = useMemo(() => (sq.trim() ? msgs.filter((m) => m.from !== "system" && searchable(m).includes(sq.trim().toLowerCase())) : []), [msgs, sq]);
  const activeId = panel === "search" ? matches[idx]?.id : null;

  const goTo = (id) => {
    setFlash(id);
    requestAnimationFrame(() => document.getElementById(`msg-${id}`)?.scrollIntoView({ block: "center", behavior: "smooth" }));
    setTimeout(() => setFlash((f) => (f === id ? null : f)), 1600);
  };
  useEffect(() => { if (activeId) goTo(activeId); }, [activeId, idx]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setIdx(0); }, [sq]);
  useEffect(() => { if (panel !== "search") endRef.current?.scrollIntoView({ block: "end" }); }, [msgs.length, mode, panel]);
  useEffect(() => { endRef.current?.scrollIntoView({ block: "end" }); }, []);

  const send = (payload) => act(mode === "notes" ? "NOTE" : "MESSAGE", { threadId: t.id, side: isBrand ? "brand" : "creator", ...payload });
  const toast = (text) => act("TOAST", { text, tone: "bad" });

  const groups = [];
  msgs.forEach((m, i) => { const k = dayKey(m); const last = groups.at(-1); if (!last || last.key !== k) groups.push({ key: k, items: [] }); groups.at(-1).items.push({ m, i }); });

  const dropFile = async (e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files?.[0]; if (f && canChat && mode === "chat") window.dispatchEvent(new CustomEvent("inbox-file", { detail: f })); };

  return (
    <section className="relative flex min-w-0 flex-1" onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={dropFile}>
      <div className="flex min-w-0 flex-1 flex-col">
        {/* header */}
        <header className="flex h-[3.75rem] shrink-0 items-center gap-3 bg-[#f0f2f5] px-4">
          <DarkAvatar name={nameOf(t)} size={40} />
          <div className="min-w-0 flex-1">
            <p className="truncate text-[15px]">{nameOf(t)}</p>
            <p className="truncate text-xs text-[#667781]">{t.participants.map((x) => x.name).join(", ") || "Collaboration chat"}</p>
          </div>
          {canPropose && <button onClick={() => setPropose(true)} className="rounded-full bg-[#00a884] px-3 py-1.5 text-[13px] font-medium text-white hover:bg-[#008f72]">Propose contract</button>}
          {deal && <button onClick={() => nav(`${base}/deals/${deal.id}`)} className="rounded-full border border-[#e9edef] px-3 py-1.5 text-[13px] text-[#3b4a54] hover:bg-black/5">Open deal</button>}
          <IconBtn label="Search messages" active={panel === "search"} onClick={() => setPanel(panel === "search" ? null : "search")}><Search size={19} /></IconBtn>
          <IconBtn label="Media, docs and links" active={panel === "media"} onClick={() => setPanel(panel === "media" ? null : "media")}><ImageIcon size={19} /></IconBtn>
          <IconBtn label="Pinned messages" active={panel === "pinned"} onClick={() => setPanel(panel === "pinned" ? null : "pinned")}><Pin size={19} />{pinned.length > 0 && <span className="absolute -right-0.5 -top-0.5 grid size-4 place-items-center rounded-full bg-[#00a884] text-[10px] font-semibold text-white">{pinned.length}</span>}</IconBtn>
          <IconBtn label={fav ? "Remove from favourites" : "Add to favourites"} onClick={onFav}><Star size={19} className={fav ? "fill-[#f5b301] text-[#f5b301]" : ""} /></IconBtn>
          <div className="relative">
            <IconBtn label="Menu" onClick={() => setMenu((v) => !v)}><MoreVertical size={19} /></IconBtn>
            {menu && (
              <div className="absolute right-0 top-11 z-30 w-56 overflow-hidden rounded-lg border border-[#e9edef] bg-white py-1.5 text-sm shadow-2xl" onMouseLeave={() => setMenu(false)}>
                <MenuItem onClick={() => { setMode(mode === "notes" ? "chat" : "notes"); setMenu(false); }}>{mode === "notes" ? "Back to messages" : isBrand ? "Internal notes" : "Private notes"}</MenuItem>
                {isBrand && <MenuItem disabled={p.role !== "owner"} onClick={() => { exportChat(t, nameOf(t)); setMenu(false); }}>{p.role === "owner" ? "Export chat (PDF)" : "Export chat (Owners only)"}</MenuItem>}
                {!isBrand && !session.isManager && ["either", "manager_first"].map((v) => <MenuItem key={v} onClick={() => { act("ROUTING", { value: v }); setMenu(false); }}>{state.creatorSettings.routing === v ? "✓ " : ""}{v === "either" ? "Either of us answers" : "Manager answers first"}</MenuItem>)}
              </div>
            )}
          </div>
        </header>

        {/* pinned banner */}
        {mode === "chat" && pinned.length > 0 && (
          <button onClick={() => { const i = pinIdx % pinned.length; goTo(pinned[i].id); setPinIdx(i + 1); }} className="flex items-center gap-3 border-b border-[#e9edef] bg-[#f7f8f9] px-4 py-2 text-left hover:bg-[#f5f6f6]" data-testid="pinned-banner">
            <Pin size={14} className="shrink-0 text-[#00a884]" />
            <div className="min-w-0 flex-1"><p className="text-xs text-[#00a884]">Pinned message {pinned.length > 1 ? `${(pinIdx % pinned.length) + 1} of ${pinned.length}` : ""}</p><p className="truncate text-[13px] text-[#3b4a54]">{preview(pinned[pinIdx % pinned.length])}</p></div>
          </button>
        )}

        {/* messages */}
        <div className="relative min-h-0 flex-1 bg-[#efeae2]">
          <DotPattern className="fill-black/[0.07]" />
          <div className="relative h-full space-y-1 overflow-y-auto px-[6%] py-4" data-testid="messages">
            <div className="mb-3 flex flex-col items-center gap-2">
              <span className="rounded-lg bg-white/90 shadow-sm px-3 py-1.5 text-center text-xs text-[#54656f]">{mode === "notes" ? (isBrand ? "Brand-internal notes. The creator never sees these." : "Private to the creator side. The brand never sees these.") : `From ${t.source?.kind}: ${t.source?.title}. Only people added to this thread can read it. Colleagues and managers join as labeled participants.`}</span>
            </div>
            {mode === "notes" ? (
              <>{notes.map((n) => <div key={n.id} className="ml-auto max-w-[70%] rounded-lg bg-[#d9fdd3] px-3 py-1.5 text-sm"><p className="text-[11px] text-[#667781]">{n.by}</p>{n.text}</div>)}{notes.length === 0 && <p className="text-center text-sm text-[#667781]">No notes yet.</p>}</>
            ) : groups.map((g) => (
              <div key={g.key} className="space-y-1">
                <div className="my-3 flex justify-center"><span className="rounded-lg bg-white/90 shadow-sm px-3 py-1 text-xs text-[#667781]">{dayLabel(g.key)}</span></div>
                {g.items.map(({ m, i }) => (
                  <AnimatedListItem key={m.id} animate={i >= initial}>
                    {m.from === "system" ? <p className="mx-auto my-2 w-fit max-w-[80%] rounded-lg bg-white/90 shadow-sm px-3 py-1 text-center text-xs text-[#667781]">{m.text}</p> : (
                      <Bubble m={m} mine={m.from === session.persona} q={panel === "search" ? sq.trim() : ""} active={activeId === m.id} flash={flash === m.id} canPin={canChat} onPin={() => act("PIN_MESSAGE", { threadId: t.id, messageId: m.id })} onOpen={() => setLight(m)} />
                    )}
                  </AnimatedListItem>
                ))}
              </div>
            ))}
            <div ref={endRef} />
          </div>
          {drag && <div className="absolute inset-0 z-20 grid place-items-center bg-white/85 text-lg text-[#00a884]">Drop a file to send</div>}
        </div>

        <Composer t={t} canChat={canChat} mode={mode} send={send} toast={toast} />
      </div>

      {/* side panels */}
      {panel && (
        <aside className="flex w-[21rem] shrink-0 flex-col border-l border-[#e9edef] bg-white max-xl:absolute max-xl:inset-y-0 max-xl:right-0 max-xl:z-20 max-xl:shadow-2xl" data-testid={`panel-${panel}`}>
          <div className="flex h-[3.75rem] items-center gap-3 bg-[#f0f2f5] px-4"><button onClick={() => setPanel(null)} aria-label="Close panel" className="text-[#54656f] hover:text-white"><X size={19} /></button><p className="text-[15px]">{panel === "search" ? "Search messages" : panel === "media" ? "Media, links and docs" : "Pinned messages"}</p></div>
          {panel === "search" && <SearchPanel sq={sq} setSq={setSq} matches={matches} idx={idx} setIdx={setIdx} />}
          {panel === "media" && <MediaPanel msgs={msgs} onGo={(id) => { goTo(id); }} onOpen={setLight} />}
          {panel === "pinned" && <PinnedPanel pinned={pinned} canPin={canChat} onGo={goTo} onUnpin={(m) => act("PIN_MESSAGE", { threadId: t.id, messageId: m.id })} />}
        </aside>
      )}

      {light && <Lightbox m={light} onClose={() => setLight(null)} />}
      {propose && <ProposeContract thread={t} onClose={() => setPropose(false)} />}
    </section>
  );
}

const IconBtn = ({ label, active, onClick, children }) => <button onClick={onClick} aria-label={label} title={label} className={cn("relative grid size-9 place-items-center rounded-full text-[#54656f] hover:bg-black/5 hover:text-white", active && "bg-black/5 text-white")}>{children}</button>;
const MenuItem = ({ children, onClick, disabled }) => <button disabled={disabled} onClick={onClick} className="block w-full px-4 py-2.5 text-left text-[#3b4a54] hover:bg-[#f5f6f6] disabled:opacity-40">{children}</button>;

// ---------- bubble ----------
function Bubble({ m, mine, q, active, flash, canPin, onPin, onOpen }) {
  const [open, setOpen] = useState(false);
  const copy = () => { navigator.clipboard?.writeText(m.text || m.media?.name || ""); setOpen(false); };
  const media = m.media;
  return (
    <div id={`msg-${m.id}`} className={cn("group flex", mine ? "justify-end" : "justify-start")}>
      <div className={cn("relative max-w-[72%] rounded-lg px-2.5 py-1.5 text-[14.2px] leading-snug shadow-sm transition-shadow", mine ? "bg-[#d9fdd3]" : "bg-white", (active || flash) && "ring-2 ring-[#ffd279]")}>
        {!mine && <p className="mb-0.5 text-[12.5px] font-medium text-[#027eb5]">{m.by} <span className="font-normal text-[#667781]">· {m.label}</span></p>}
        {m.kind === "voice" && media && <VoicePlayer id={m.id} src={media.url} duration={media.duration} mine={mine} />}
        {m.kind === "image" && media && <button onClick={onOpen} className="mb-1 block overflow-hidden rounded-md"><img src={media.url} alt={media.name} className="max-h-64 max-w-full object-cover" /></button>}
        {m.kind === "video" && media && <div className="relative mb-1"><video src={media.url} controls className="max-h-64 max-w-full rounded-md" /></div>}
        {m.kind === "file" && media && <a href={media.url} download={media.name} className="mb-1 flex items-center gap-3 rounded-md bg-black/5 p-2.5"><FileText size={26} className="shrink-0 text-[#667781]" /><span className="min-w-0 flex-1"><span className="block truncate text-sm"><Rich text={media.name} q={q} /></span><span className="text-[11px] text-[#667781]">{kb(media.size)}</span></span><Download size={16} className="text-[#667781]" /></a>}
        {m.text && <p className="whitespace-pre-wrap break-words"><Rich text={m.text} q={q} /></p>}
        <p className="mt-0.5 flex items-center justify-end gap-1 text-[11px] text-[#667781]">{m.pinned && <Pin size={10} />}{timeOf(m)}</p>
        <button onClick={() => setOpen((v) => !v)} aria-label="Message options" className="absolute right-1 top-1 hidden rounded-full bg-inherit p-0.5 text-[#54656f] group-hover:block"><ChevronDown size={16} /></button>
        {open && (
          <div className={cn("absolute top-7 z-20 w-40 overflow-hidden rounded-lg border border-[#e9edef] bg-white py-1 text-sm shadow-2xl", mine ? "right-1" : "left-full ml-1")} onMouseLeave={() => setOpen(false)}>
            <button disabled={!canPin} onClick={() => { onPin(); setOpen(false); }} className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-[#f5f6f6] disabled:opacity-40">{m.pinned ? <PinOff size={14} /> : <Pin size={14} />}{m.pinned ? "Unpin" : "Pin"}</button>
            {(m.text || media) && <button onClick={copy} className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-[#f5f6f6]"><Copy size={14} />Copy</button>}
            {media && <a href={media.url} download={media.name} className="flex w-full items-center gap-2 px-3 py-2 hover:bg-[#f5f6f6]"><Download size={14} />Download</a>}
          </div>
        )}
      </div>
    </div>
  );
}

// ---------- composer ----------
function Composer({ t, canChat, mode, send, toast }) {
  const [text, setText] = useState("");
  const [emoji, setEmoji] = useState(false);
  const [attach, setAttach] = useState(false);
  const [rec, setRec] = useState(false);
  const [pending, setPending] = useState(null);
  const [caption, setCaption] = useState("");
  const area = useRef(null);
  const wrap = useRef(null);
  const photo = useRef(null);
  const doc = useRef(null);

  useEffect(() => { const h = (e) => { if (wrap.current && !wrap.current.contains(e.target)) { setEmoji(false); setAttach(false); } }; document.addEventListener("mousedown", h); return () => document.removeEventListener("mousedown", h); }, []);
  useEffect(() => { const a = area.current; if (a) { a.style.height = "auto"; a.style.height = Math.min(a.scrollHeight, 120) + "px"; a.style.overflowY = a.scrollHeight > 120 ? "auto" : "hidden"; } }, [text]);

  const take = async (file) => {
    if (!file) return;
    if (file.size > MAX_BYTES) { toast(`${file.name} is ${kb(file.size)}. The demo limit is 3 MB per file.`); return; }
    try { const url = await readFile(file); setPending({ name: file.name, mime: file.type || "application/octet-stream", size: file.size, url, kind: kindOf(file.type || "") }); setCaption(""); setAttach(false); } catch { toast("Could not read that file."); }
  };
  useEffect(() => { const h = (e) => take(e.detail); window.addEventListener("inbox-file", h); return () => window.removeEventListener("inbox-file", h); }); // eslint-disable-line react-hooks/exhaustive-deps

  const insert = (e) => {
    const a = area.current;
    const s = a?.selectionStart ?? text.length, en = a?.selectionEnd ?? text.length;
    setText(text.slice(0, s) + e + text.slice(en));
    requestAnimationFrame(() => { a?.focus(); a?.setSelectionRange(s + e.length, s + e.length); });
  };
  const submit = () => { if (!text.trim()) return; if (send({ text })) { setText(""); setEmoji(false); } };
  const sendMedia = () => { if (send({ text: caption, kind: pending.kind, media: { name: pending.name, mime: pending.mime, size: pending.size, url: pending.url } })) setPending(null); };
  const sendVoice = async ({ blob, duration }) => {
    setRec(false);
    if (blob.size > MAX_BYTES) { toast("That voice message is too large for the demo."); return; }
    const url = await readFile(blob);
    send({ kind: "voice", media: { name: `Voice message ${new Date().toLocaleTimeString("en-IN")}.webm`, mime: blob.type, size: blob.size, url, duration } });
  };

  if (!canChat) return <div className="bg-[#f0f2f5] px-4 py-4 text-center text-sm text-[#667781]">You have read-only access to this thread.</div>;
  return (
    <div ref={wrap} className="relative bg-[#f0f2f5] px-3 py-2.5">
      {emoji && <div className="absolute bottom-[4.2rem] left-3 z-30"><EmojiPicker onPick={insert} /></div>}
      {attach && mode === "chat" && (
        <div className="absolute bottom-[4.2rem] left-12 z-30 w-52 overflow-hidden rounded-xl border border-[#e9edef] bg-white py-2 text-sm shadow-2xl">
          <button onClick={() => photo.current.click()} className="flex w-full items-center gap-3 px-4 py-2.5 hover:bg-[#f5f6f6]"><ImageIcon size={18} className="text-[#027eb5]" />Photos and videos</button>
          <button onClick={() => doc.current.click()} className="flex w-full items-center gap-3 px-4 py-2.5 hover:bg-[#f5f6f6]"><FileText size={18} className="text-[#a78bfa]" />Document</button>
        </div>
      )}
      <input ref={photo} type="file" accept="image/*,video/*" hidden data-testid="file-photo" onChange={(e) => { take(e.target.files[0]); e.target.value = ""; }} />
      <input ref={doc} type="file" hidden data-testid="file-doc" onChange={(e) => { take(e.target.files[0]); e.target.value = ""; }} />
      {rec ? <div className="flex items-center"><Recorder onSend={sendVoice} onCancel={() => setRec(false)} onError={(m) => { setRec(false); toast(m); }} /></div> : (
        <div className="flex items-end gap-1.5">
          <IconBtn label="Emoji" active={emoji} onClick={() => { setEmoji((v) => !v); setAttach(false); }}><Smile size={22} /></IconBtn>
          {mode === "chat" && <IconBtn label="Attach" active={attach} onClick={() => { setAttach((v) => !v); setEmoji(false); }}><Paperclip size={21} /></IconBtn>}
          <textarea ref={area} rows={1} value={text} onChange={(e) => setText(e.target.value)} placeholder={mode === "notes" ? "Add a private note" : "Type a message"} data-testid="composer"
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }}
            className="max-h-32 min-h-10 flex-1 resize-none overflow-hidden [scrollbar-width:none] [&::-webkit-scrollbar]:hidden rounded-lg border border-[#e9edef] bg-white px-4 py-2.5 text-[15px] text-[#111b21] outline-none placeholder:text-[#667781]" />
          {text.trim() ? <button onClick={submit} aria-label="Send" data-testid="send" className="grid size-10 place-items-center rounded-full text-[#00a884] hover:bg-black/5"><Send size={22} /></button>
            : mode === "chat" ? <button onClick={() => setRec(true)} aria-label="Record voice message" data-testid="mic" className="grid size-10 place-items-center rounded-full text-[#54656f] hover:bg-black/5"><Mic size={22} /></button> : null}
        </div>
      )}
      {pending && (
        <div className="fixed inset-0 z-50 flex flex-col bg-white/95" data-testid="attach-preview">
          <div className="flex items-center gap-3 bg-[#f0f2f5] px-4 py-3"><button onClick={() => setPending(null)} aria-label="Cancel upload"><X size={20} /></button><p className="text-[15px]">{pending.name}</p><span className="text-xs text-[#667781]">{kb(pending.size)}</span></div>
          <div className="grid flex-1 place-items-center overflow-hidden p-6">
            {pending.kind === "image" && <img src={pending.url} alt="" className="max-h-full max-w-full rounded-lg object-contain" />}
            {pending.kind === "video" && <video src={pending.url} controls className="max-h-full max-w-full rounded-lg" />}
            {pending.kind === "file" && <div className="text-center"><FileText size={72} className="mx-auto text-[#667781]" /><p className="mt-3">{pending.name}</p><p className="text-sm text-[#667781]">No preview available</p></div>}
          </div>
          <div className="flex items-center gap-3 bg-[#f0f2f5] px-6 py-3"><input autoFocus value={caption} onChange={(e) => setCaption(e.target.value)} onKeyDown={(e) => e.key === "Enter" && sendMedia()} placeholder="Add a caption" className="h-11 flex-1 rounded-lg border border-[#e9edef] bg-white px-4 text-[15px] outline-none placeholder:text-[#667781]" /><PulsatingButton onClick={sendMedia} aria-label="Send file" data-testid="send-media" className="size-11"><Send size={20} /></PulsatingButton></div>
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
        <div className="relative"><Search size={14} className="absolute left-3 top-2.5 text-[#667781]" /><input autoFocus value={sq} onChange={(e) => setSq(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && matches.length) setIdx((i) => (e.shiftKey ? (i - 1 + matches.length) % matches.length : (i + 1) % matches.length)); }} placeholder="Search in this chat" className="h-9 w-full rounded-lg bg-[#f0f2f5] pl-9 pr-3 text-sm outline-none placeholder:text-[#667781]" data-testid="thread-search" /></div>
        {sq.trim() && <div className="mt-2 flex items-center justify-between text-xs text-[#667781]"><span data-testid="match-count">{matches.length ? `${idx + 1} of ${matches.length}` : "No results"}</span><span className="flex gap-1"><button disabled={!matches.length} onClick={() => setIdx((i) => (i - 1 + matches.length) % matches.length)} aria-label="Previous match" className="rounded p-1 hover:bg-[#f5f6f6] disabled:opacity-40"><ChevronUp size={16} /></button><button disabled={!matches.length} onClick={() => setIdx((i) => (i + 1) % matches.length)} aria-label="Next match" className="rounded p-1 hover:bg-[#f5f6f6] disabled:opacity-40"><ChevronDown size={16} /></button></span></div>}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {!sq.trim() && <p className="px-6 py-10 text-center text-sm text-[#667781]">Search for messages, file names and links in this chat.</p>}
        {matches.map((m, i) => (
          <BlurFade key={m.id} duration={0.2}>
            <button onClick={() => setIdx(i)} className={cn("block w-full border-b border-[#e9edef] px-4 py-2.5 text-left hover:bg-[#f5f6f6]", i === idx && "bg-[#f0f2f5]")}>
              <p className="text-xs text-[#667781]">{m.by} · {dayLabel(dayKey(m))} {timeOf(m)}</p>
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
    const real = msgs.filter((m) => m.from !== "system");
    const links = real.flatMap((m) => (m.text?.match(URL_RE) || []).map((u) => ({ m, u })));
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
  const empty = <p className="px-6 py-10 text-center text-sm text-[#667781]">{ql ? "Nothing matches your search." : "Nothing shared yet."}</p>;
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="p-3"><div className="relative"><Search size={14} className="absolute left-3 top-2.5 text-[#667781]" /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search media, files and links" className="h-9 w-full rounded-lg bg-[#f0f2f5] pl-9 pr-3 text-sm outline-none placeholder:text-[#667781]" data-testid="media-search" /></div></div>
      <div className="flex border-b border-[#e9edef] px-2">{tabs.map(([k, l, n]) => <button key={k} onClick={() => setTab(k)} className={cn("flex-1 border-b-2 px-2 py-2 text-[13px]", tab === k ? "border-[#00a884] text-[#00a884]" : "border-transparent text-[#667781]")}>{l} {n}</button>)}</div>
      <div className="min-h-0 flex-1 overflow-y-auto p-2" data-testid={`media-${tab}`}>
        {tab === "media" && (media.length ? <div className="grid grid-cols-3 gap-1">{media.map((m) => <button key={m.id} onClick={() => onOpen(m)} className="relative aspect-square overflow-hidden rounded bg-[#f0f2f5]" title={m.media.name}>{m.kind === "image" ? <img src={m.media.url} alt={m.media.name} className="size-full object-cover" /> : <><video src={m.media.url} className="size-full object-cover" /><Play size={22} className="absolute inset-0 m-auto text-white" fill="white" /></>}</button>)}</div> : empty)}
        {tab === "docs" && (docs.length ? docs.map((m) => <button key={m.id} onClick={() => onGo(m.id)} className="flex w-full items-center gap-3 rounded-lg px-2 py-2.5 text-left hover:bg-[#f5f6f6]"><FileText size={24} className="shrink-0 text-[#667781]" /><span className="min-w-0 flex-1"><span className="block truncate text-sm">{m.media.name}</span><span className="text-xs text-[#667781]">{kb(m.media.size)} · {m.by}</span></span></button>) : empty)}
        {tab === "voice" && (voice.length ? voice.map((m) => <button key={m.id} onClick={() => onGo(m.id)} className="flex w-full items-center gap-3 rounded-lg px-2 py-2.5 text-left hover:bg-[#f5f6f6]"><Mic size={20} className="shrink-0 text-[#00a884]" /><span className="min-w-0 flex-1"><span className="block text-sm">{m.by}</span><span className="text-xs text-[#667781]">{fmtDur(m.media.duration)} · {dayLabel(dayKey(m))}</span></span></button>) : empty)}
        {tab === "links" && (links.length ? links.map((x, i) => <div key={i} className="flex items-center gap-3 rounded-lg px-2 py-2.5 hover:bg-[#f5f6f6]"><Link2 size={20} className="shrink-0 text-[#667781]" /><span className="min-w-0 flex-1"><a href={x.u} target="_blank" rel="noreferrer" className="block truncate text-sm text-[#027eb5]">{x.u}</a><button onClick={() => onGo(x.m.id)} className="text-xs text-[#667781] hover:underline">{x.m.by} · go to message</button></span></div>) : empty)}
      </div>
    </div>
  );
}

function PinnedPanel({ pinned, canPin, onGo, onUnpin }) {
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      {pinned.length === 0 && <p className="px-6 py-10 text-center text-sm text-[#667781]">No pinned messages. Open a message's menu and choose Pin. Up to 3 can be pinned.</p>}
      {pinned.map((m) => (
        <div key={m.id} className="border-b border-[#e9edef] px-4 py-3">
          <p className="text-xs text-[#667781]">{m.by} · pinned by {m.pinnedBy}</p>
          <button onClick={() => onGo(m.id)} className="mt-0.5 block w-full text-left text-sm hover:underline">{preview(m)}</button>
          <button disabled={!canPin} onClick={() => onUnpin(m)} className="mt-1.5 flex items-center gap-1 text-xs text-[#00a884] disabled:opacity-40"><PinOff size={12} />Unpin</button>
        </div>
      ))}
    </div>
  );
}

function Lightbox({ m, onClose }) {
  useEffect(() => { const h = (e) => e.key === "Escape" && onClose(); window.addEventListener("keydown", h); return () => window.removeEventListener("keydown", h); }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-black/90" onClick={onClose} data-testid="lightbox">
      <div className="flex items-center gap-3 px-5 py-3 text-white" onClick={(e) => e.stopPropagation()}><button onClick={onClose} aria-label="Close"><ArrowLeft size={20} /></button><p className="flex-1 truncate text-sm">{m.by} · {m.media.name}</p><a href={m.media.url} download={m.media.name} aria-label="Download"><Download size={20} /></a></div>
      <div className="grid flex-1 place-items-center overflow-hidden p-6" onClick={(e) => e.stopPropagation()}>
        {m.kind === "video" ? <video src={m.media.url} controls autoPlay className="max-h-full max-w-full" /> : <img src={m.media.url} alt={m.media.name} className="max-h-full max-w-full object-contain" />}
      </div>
      {m.text && <p className="pb-6 text-center text-sm text-white">{m.text}</p>}
    </div>
  );
}
