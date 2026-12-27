// The Find Work feed cards: a brief is a social post, an event is a poster. Both are memoised; the page passes stable
// callbacks and replaces only the item that changed, so a Save re-renders one card.
import { memo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Bookmark, CalendarPlus, Clock, EyeOff, Link2, MapPin, Share2, ThumbsDown } from "lucide-react";
import { SiFacebook, SiInstagram, SiPinterest, SiSnapchat, SiTiktok, SiTwitch, SiX, SiYoutube } from "react-icons/si";
import { FaBlog, FaLinkedin, FaPodcast } from "react-icons/fa";
import { cn } from "../../lib/cn.js";
import { BrandAvatar, Cover, FitStrip, Menu, Reason, Verified, useEnterOnce } from "./parts.jsx";
import { FMT, ago, downloadIcs } from "./format.js";
import { briefView, eventView } from "./model.js";

export const PLATFORM_ICON = {
  instagram: <SiInstagram size={11} aria-hidden />, youtube: <SiYoutube size={11} aria-hidden />, tiktok: <SiTiktok size={11} aria-hidden />,
  x: <SiX size={11} aria-hidden />, facebook: <SiFacebook size={11} aria-hidden />, twitch: <SiTwitch size={11} aria-hidden />,
  snapchat: <SiSnapchat size={11} aria-hidden />, pinterest: <SiPinterest size={11} aria-hidden />, linkedin: <FaLinkedin size={11} aria-hidden />,
  podcast: <FaPodcast size={11} aria-hidden />, blog: <FaBlog size={11} aria-hidden />,
};

const toneCls = { ok: "bg-ok/10 text-ok", info: "bg-info/10 text-info", warn: "bg-warn/10 text-warn", bad: "bg-bad/10 text-bad", muted: "bg-soft text-muted" };
export const StatusChip = ({ tone = "muted", children }) => <span className={cn("inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium", toneCls[tone])}>{children}</span>;

function IconButton({ label, pressed, onClick, disabled, children, className, describedBy }) {
  return (
    <button type="button" aria-label={label} aria-pressed={pressed} disabled={disabled} aria-describedby={describedBy} onClick={onClick}
      className={cn("press inline-flex size-10 shrink-0 items-center justify-center rounded-xl text-muted transition-colors hover:bg-soft hover:text-ink disabled:cursor-not-allowed disabled:opacity-40", className)}>
      {children}
    </button>
  );
}

function SaveButton({ saved, onToggle, can }) {
  const [pop, setPop] = useState(0);
  return (
    <IconButton label={saved ? "Remove from saved" : "Save"} pressed={saved} disabled={!can.ok} onClick={() => { setPop((n) => n + 1); onToggle(); }}>
      <Bookmark key={pop} size={18} className={cn(saved && "fill-current text-accent", pop > 0 && "fw-pop")} />
    </IconButton>
  );
}

function Description({ text }) {
  const [open, setOpen] = useState(false);
  if (!text) return null;
  return (
    <div className="text-[13px] leading-snug text-muted">
      <p className={cn(!open && "line-clamp-2")}>{text}</p>
      {!open && text.length > 180 && <button type="button" onClick={() => setOpen(true)} className="mt-0.5 font-medium text-ink">…more</button>}
    </div>
  );
}

export const BriefCard = memo(function BriefCard({ item, viewer, creatorId, can, compared, compareFull, onSave, onApply, onCompare, onOpen, onHide, onNotInterested, onShare, onPrefetch }) {
  const [ref, enter] = useEnterOnce(item.id);
  const coverRef = useRef(null);
  const titleRef = useRef(null);
  const v = briefView(item, viewer, FMT);
  const headingId = `brief-${item.id}`;
  const reasonId = `brief-reason-${item.id}`;
  const open = (e) => { e?.preventDefault(); onOpen(item, { cover: coverRef.current, title: titleRef.current }); };
  return (
    <article ref={ref} aria-labelledby={headingId} onMouseEnter={() => onPrefetch(item)}
      className={cn("fw-card overflow-hidden rounded-2xl border border-line bg-white transition-shadow duration-200 ease-out hover:shadow-[0_8px_24px_-16px_rgb(0_0_0/.3)] active:shadow-sm", enter)}>
      <header className="flex items-center gap-3 px-4 pt-3 pb-2">
        <BrandAvatar creatorId={creatorId} brand={item.brand} />
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-1 text-sm font-semibold"><span className="truncate">{item.brand?.name}</span><Verified on={item.brand?.verified} />
            <span className="shrink-0 font-normal text-faint">· Posted {ago(item.published_at)}</span></p>
          {item.branch && <p className="truncate text-xs text-muted">{item.branch}</p>}
        </div>
        <Menu label={`More actions for ${item.title}`} items={[
          { label: "Copy link", icon: <Link2 size={14} />, onClick: () => onShare(item) },
          { label: `Hide ${item.brand?.name || "this brand"}`, icon: <EyeOff size={14} />, onClick: () => onHide(item) },
          { label: "Not interested", icon: <ThumbsDown size={14} />, onClick: () => onNotInterested(item) },
        ]} />
      </header>
      <a href={`/creator/find-work/briefs/${item.id}`} onClick={open} className="block focus-visible:outline-none" aria-label={`Open ${item.title}`} tabIndex={-1}>
        <div ref={coverRef}><Cover compact creatorId={creatorId} item={item} platforms={item.platforms} summary={v.summary} icons={PLATFORM_ICON} /></div>
      </a>
      <div className="space-y-1.5 px-4 pt-2.5">
        <div className="flex items-baseline justify-between gap-3">
          <h3 id={headingId} ref={titleRef} className="line-clamp-1 min-w-0 text-[15px] font-semibold leading-snug tracking-tight">
            <a href={`/creator/find-work/briefs/${item.id}`} onClick={open} className="hover:underline focus-visible:underline">{item.title}</a>
          </h3>
          <p className="shrink-0 text-[15px] font-bold">{v.pay}</p>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          {v.genres.length > 0 ? (
            <ul className="flex flex-wrap gap-1.5" aria-label="Genres">
              {v.genres.map((g) => <li key={g.name} className={cn("rounded-full border px-2.5 py-0.5 text-xs", g.mine ? "border-accent bg-accent text-white" : "border-line text-muted")}>{g.name}</li>)}
            </ul>
          ) : <span />}
          <p className="flex items-center gap-1.5 text-xs text-muted">{v.spots}<span aria-hidden>·</span><span className={cn("inline-flex items-center gap-1 font-medium", v.deadline.urgent && "text-bad")}><Clock size={13} aria-hidden />{v.deadline.text}</span></p>
        </div>
        <Description text={item.description} />
        <FitStrip fit={v.fit} />
      </div>
      <div className="mt-2 flex items-center gap-1 border-t border-line px-2 py-1.5">
        <div className="min-w-0 flex-1 px-1">
          {v.action.type === "status" ? (
            <div className="flex flex-wrap items-center gap-2">
              <StatusChip tone={v.action.tone}>{v.action.label}</StatusChip>
              {v.action.link && <Link to={v.action.link} className="text-xs font-medium text-accent">Open invites →</Link>}
            </div>
          ) : (
            <button type="button" disabled={v.action.disabled} aria-describedby={v.action.reason ? reasonId : undefined} onClick={() => onApply(item)}
              className="press h-9 w-full rounded-xl bg-ink text-sm font-semibold text-white transition-colors hover:bg-ink/90 disabled:cursor-not-allowed disabled:bg-soft disabled:text-faint">
              {v.action.label}
            </button>
          )}
        </div>
        <SaveButton saved={item.saved} onToggle={() => onSave(item)} can={can.save} />
        <label className={cn("press inline-flex size-10 shrink-0 cursor-pointer items-center justify-center rounded-xl hover:bg-soft", compareFull && !compared && "cursor-not-allowed opacity-40")}>
          <input type="checkbox" className="size-4 accent-ink" checked={compared} disabled={compareFull && !compared} onChange={(e) => onCompare(item, e.target.checked)} aria-label={`Compare ${item.title}`} />
        </label>
        <IconButton label={`Share ${item.title}`} onClick={() => onShare(item)}><Share2 size={17} /></IconButton>
      </div>
      <div className="px-3 empty:hidden [&:has(*)]:pb-2">
        {v.action.type === "apply" && v.action.disabled && <Reason id={reasonId} reason={v.action.reason} />}
        {!can.save.ok && <p className="mt-1 text-xs text-muted">Save: {can.save.reason}</p>}
      </div>
    </article>
  );
});

export const EventCard = memo(function EventCard({ item, creatorId, can, busy, onJoin, onLeave, onSave, onOpen, onPrefetch }) {
  const [ref, enter] = useEnterOnce(item.id);
  const v = eventView(item, FMT);
  const headingId = `event-${item.id}`;
  const reasonId = `event-reason-${item.id}`;
  const blocked = v.action.disabled || (v.action.type === "join" && !can.join.ok) || (v.action.type === "waitlist" && !can.join.ok);
  const reason = v.action.reason || (!can.join.ok ? { text: can.join.reason } : null);
  return (
    <article ref={ref} aria-labelledby={headingId} onMouseEnter={() => onPrefetch(item)}
      className={cn("fw-event rounded-2xl border border-line bg-white p-4 transition-shadow duration-200 ease-out hover:shadow-[0_8px_24px_-16px_rgb(0_0_0/.3)]", enter)}>
      <div className="flex gap-4">
        <div className="date-orb flex w-[72px] shrink-0 flex-col items-center justify-center rounded-xl py-3" aria-hidden="true">
          <span className="text-[11px] font-bold tracking-widest">{v.day}</span>
          <span className="text-3xl font-bold leading-none">{v.date}</span>
          <span className="text-[11px] font-bold tracking-widest">{v.month}</span>
        </div>
        <div className="min-w-0 flex-1 space-y-2">
          <h3 id={headingId} className="line-clamp-2 text-[15px] font-semibold leading-snug">
            <a href={`/creator/find-work/events/${item.id}`} onClick={(e) => { e.preventDefault(); onOpen(item, {}); }} className="hover:underline">{item.title}</a>
          </h3>
          <div className="flex items-center gap-2 text-xs text-muted">
            <BrandAvatar creatorId={creatorId} brand={item.brand} size={20} />
            <span className="truncate font-medium text-ink">{item.brand?.name}</span><Verified on={item.brand?.verified} />
          </div>
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
            <span className="inline-flex items-center gap-1"><MapPin size={12} aria-hidden />{v.place}</span>
            <span className="inline-flex items-center gap-1"><Clock size={12} aria-hidden />{v.time}</span>
          </p>
          <div>
            <div className="h-1.5 overflow-hidden rounded-full bg-soft" role="progressbar" aria-label="Spots taken" aria-valuemin={0} aria-valuemax={item.capacity} aria-valuenow={Math.round(v.spots.ratio * item.capacity)}>
              <div className="h-full origin-left rounded-full bg-accent" style={{ transform: `scaleX(${v.spots.ratio})` }} />
            </div>
            <p className="mt-1 text-[11px] text-muted">{v.spots.text}</p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <StatusChip tone={item.is_paid ? "ok" : "muted"}>{v.paid}</StatusChip>
            <StatusChip tone="muted">{v.approval}</StatusChip>
            {v.full && <StatusChip tone="bad">Full</StatusChip>}
          </div>
          <p className={cn("text-xs", v.eligibility.ok ? "text-ok" : "text-muted")}>
            {v.eligibility.ok ? `✓ ${v.eligibility.text}` : <>{v.eligibility.text}{v.eligibility.fix && <>, <Link to={v.eligibility.fix.to} className="font-medium text-accent">{v.eligibility.fix.label} →</Link></>}</>}
          </p>
          {v.clash && <p className="rounded-lg bg-warn/10 px-2.5 py-1.5 text-xs text-warn">{v.clash}</p>}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-1 border-t border-line pt-2">
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
          {v.action.type === "status" ? (
            <>
              <StatusChip tone={v.action.tone}>{v.action.label}</StatusChip>
              <button type="button" disabled={!can.leave.ok || busy} onClick={() => onLeave(item)} aria-describedby={!can.leave.ok ? reasonId : undefined}
                className="press h-9 rounded-xl border border-line px-3 text-sm text-ink hover:bg-soft disabled:opacity-40">{item.my_status === "waitlisted" ? "Leave waitlist" : "Leave"}</button>
            </>
          ) : (
            <button type="button" disabled={blocked || busy} aria-describedby={blocked ? reasonId : undefined} onClick={() => onJoin(item)}
              className="press h-9 rounded-xl bg-ink px-4 text-sm font-semibold text-white hover:bg-ink/90 disabled:cursor-not-allowed disabled:bg-soft disabled:text-faint">
              {busy ? "Sending…" : v.action.label}
            </button>
          )}
        </div>
        <SaveButton saved={item.saved} onToggle={() => onSave(item)} can={can.save} />
        <IconButton label={`Add ${item.title} to calendar`} onClick={() => downloadIcs(item)}><CalendarPlus size={17} /></IconButton>
      </div>
      {blocked && v.action.type !== "status" && <Reason id={reasonId} reason={reason} />}
      {v.action.type === "status" && !can.leave.ok && <Reason id={reasonId} reason={{ text: can.leave.reason }} />}
    </article>
  );
});
