// Brief and event detail: a right-side panel over the feed on desktop, a full-screen sheet on phones. The URL is
// /creator/find-work/briefs/:id or /events/:id, so Back closes it and a link opens it. Loaded lazily.
import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { motion, useReducedMotion } from "motion/react";
import { ArrowLeft, CalendarPlus, Check, CircleHelp, Globe, MapPin, Paperclip, X } from "lucide-react";
import { cn } from "../../lib/cn.js";
import { BrandAvatar, Cover, Reason, Verified } from "./parts.jsx";
import { PLATFORM_ICON, StatusChip } from "./cards.jsx";
import { FMT, downloadIcs, money } from "./format.js";
import { briefView, eventView } from "./model.js";
import { useDetail } from "./useFindWork.js";
import { findWorkApi } from "./api.js";

const Mark = ({ ok }) => (ok === true ? <Check size={14} className="text-ok" aria-label="Yes" /> : ok === false ? <X size={14} className="text-bad" aria-label="No" /> : <CircleHelp size={14} className="text-faint" aria-label="Unknown" />);
const Section = ({ title, children }) => <section className="border-t border-line px-5 py-4"><h3 className="mb-2 text-[13px] font-semibold">{title}</h3>{children}</section>;
const day = (d) => (d ? new Date(d).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "No date");

function Shell({ onClose, label, children, footer }) {
  const reduce = useReducedMotion();
  const ref = useRef(null);
  useEffect(() => {
    const key = (e) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", key);
    ref.current?.focus();
    return () => document.removeEventListener("keydown", key);
  }, [onClose]);
  return createPortal(
    <div className="fixed inset-0 z-50 flex justify-end bg-black/25" onMouseDown={onClose}>
      <motion.aside ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={label} onMouseDown={(e) => e.stopPropagation()}
        initial={reduce ? false : { x: 32, opacity: 0 }} animate={{ x: 0, opacity: 1 }} transition={{ duration: 0.2, ease: "easeOut" }}
        className="flex h-full w-full flex-col bg-white shadow-2xl outline-none sm:max-w-[560px]">
        <div className="flex items-center gap-2 border-b border-line px-3 py-2.5">
          <button type="button" onClick={onClose} aria-label="Back to the feed" className="rounded-lg p-2 text-muted hover:bg-soft sm:hidden"><ArrowLeft size={18} /></button>
          <p className="min-w-0 flex-1 truncate text-sm font-medium">{label}</p>
          <button type="button" onClick={onClose} aria-label="Close" className="hidden rounded-lg p-2 text-muted hover:bg-soft sm:block"><X size={18} /></button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>
        {footer && <div className="border-t border-line bg-white px-5 py-3">{footer}</div>}
      </motion.aside>
    </div>,
    document.body,
  );
}

const Skeleton = () => <div className="space-y-3 p-5" aria-busy="true"><div className="fw-shimmer aspect-video rounded-xl" /><div className="fw-shimmer h-5 w-3/4 rounded" /><div className="fw-shimmer h-4 w-1/2 rounded" /><div className="fw-shimmer h-24 rounded" /></div>;

function Calendar({ entries, visible }) {
  if (!visible) return <p className="text-xs text-muted">Your role cannot see this creator's calendar.</p>;
  if (!entries?.length) return <p className="text-xs text-muted">Nothing on your calendar for these dates.</p>;
  return <ul className="space-y-1 text-[13px]">{entries.map((c) => <li key={c.id} className="flex justify-between gap-3"><span className="truncate">{c.title}</span><span className="shrink-0 text-xs text-muted">{day(c.starts_at)}</span></li>)}</ul>;
}

function About({ brand, creatorId }) {
  const pays = brand.pays || {};
  return (
    <div className="flex gap-3">
      <BrandAvatar creatorId={creatorId} brand={{ id: brand.id, name: brand.name, logo_file_id: brand.logo_file_id }} size={44} />
      <div className="min-w-0 space-y-1 text-[13px]">
        <p className="flex items-center gap-1 font-semibold">{brand.name}<Verified on={brand.verified} /></p>
        {brand.tagline && <p className="text-muted">{brand.tagline}</p>}
        {brand.description && <p className="line-clamp-4 text-muted">{brand.description}</p>}
        <p className="text-xs text-muted">
          {brand.rating != null ? `${brand.rating}★ from ${brand.reviews} review${brand.reviews === 1 ? "" : "s"}` : "No reviews yet"}
          {" · "}{pays.milestones ? `Paid ${pays.on_time} of ${pays.milestones} milestones on time` : "No payment history yet"}
          {brand.completed_deals ? ` · ${brand.completed_deals} completed deals` : ""}
        </p>
        {brand.website_url && <a href={brand.website_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs text-accent"><Globe size={12} />Website</a>}
      </div>
    </div>
  );
}

export function BriefDetail({ creatorId, id, viewer, onClose, onApply, onOpen }) {
  const { data, error, reload } = useDetail(creatorId, "brief", id);
  const v = data && briefView(data, viewer, FMT);
  const openFile = async (fileId) => { try { window.open((await findWorkApi.file(creatorId, fileId)).url, "_blank", "noopener"); } catch { /* the list shows only clean files */ } };
  return (
    <Shell onClose={onClose} label={data?.title || "Brief"} footer={data && (
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1"><p className="text-[15px] font-bold">{v.pay}</p><p className="text-xs text-muted">{v.spots}</p></div>
        {v.action.type === "status" ? <StatusChip tone={v.action.tone}>{v.action.label}</StatusChip>
          : <button type="button" disabled={v.action.disabled} onClick={() => onApply(data)} className="press h-11 rounded-xl bg-ink px-6 text-sm font-semibold text-white disabled:bg-soft disabled:text-faint">{v.action.label}</button>}
      </div>
    )}>
      {error ? <div className="p-5 text-sm"><p className="text-bad">{error}</p><button type="button" onClick={reload} className="mt-2 text-accent">Try again</button></div> : !data ? <Skeleton /> : (
        <>
          <div style={{ viewTransitionName: "fw-cover" }}><Cover creatorId={creatorId} item={data} platforms={data.platforms} summary={v.summary} icons={PLATFORM_ICON} /></div>
          <div className="space-y-2 px-5 py-4">
            <h2 className="text-lg font-semibold leading-snug" style={{ viewTransitionName: "fw-title" }}>{data.title}</h2>
            <div className="flex flex-wrap gap-1.5">{v.genres.map((g) => <span key={g.name} className={cn("rounded-full border px-2.5 py-0.5 text-xs", g.mine ? "border-accent bg-accent text-white" : "border-line text-muted")}>{g.name}</span>)}</div>
            <p className={cn("text-xs font-medium", v.deadline.urgent ? "text-bad" : "text-muted")}>{v.deadline.text}{data.deadline ? ` (${day(data.deadline)})` : ""}</p>
            {v.action.type === "apply" && v.action.disabled && <Reason reason={v.action.reason} />}
            <p className="whitespace-pre-line text-[13px] leading-relaxed text-ink/90">{data.description}</p>
            <p className="text-xs text-muted">{[data.compensation === "barter" ? "Barter (product only)" : data.compensation === "paid_and_barter" ? "Paid plus product" : "Paid",
              data.location_mode ? `${data.location_mode === "remote" ? "Remote" : data.location_mode === "onsite" ? "On site" : "Hybrid"}${data.location_city ? ` in ${data.location_city}` : ""}` : null,
              data.language ? `Language: ${data.language}` : null].filter(Boolean).join(" · ")}</p>
          </div>
          <Section title="Deliverables">
            {data.deliverables.length === 0 ? <p className="text-xs text-muted">The brand has not listed deliverables yet.</p> : (
              <div className="overflow-x-auto"><table className="w-full text-left text-[13px]">
                <thead><tr className="text-[11px] uppercase tracking-wide text-faint"><th className="py-1 pr-2 font-medium">What</th><th className="py-1 pr-2 font-medium">Platform</th><th className="py-1 pr-2 font-medium">Qty</th><th className="py-1 font-medium">Due</th></tr></thead>
                <tbody className="divide-y divide-line">{data.deliverables.map((d) => (
                  <tr key={d.position} className="align-top"><td className="py-2 pr-2"><p className="font-medium">{d.title}</p>{d.acceptance_criteria && <p className="text-xs text-muted">Accepted when: {d.acceptance_criteria}</p>}</td>
                    <td className="py-2 pr-2 capitalize">{d.platform || "Any"}</td><td className="py-2 pr-2">{d.quantity}</td><td className="py-2 text-xs">{day(d.due_at)}</td></tr>
                ))}</tbody>
              </table></div>
            )}
          </Section>
          {data.attachments?.length > 0 && (
            <Section title="Attachments">
              <ul className="space-y-1">{data.attachments.map((f) => <li key={f.id}><button type="button" onClick={() => openFile(f.id)} className="inline-flex items-center gap-1.5 text-[13px] text-accent"><Paperclip size={13} />{f.name}</button></li>)}</ul>
            </Section>
          )}
          <Section title="Can I apply?">
            <ul className="space-y-1.5 text-[13px]">
              {data.fit.reasons.map((r) => <li key={r.key} className="flex items-start gap-2"><Mark ok={r.ok} /><span>{r.text}{r.fix && <> <Link to={r.fix.to} className="text-accent">{r.fix.label}</Link></>}</span></li>)}
              {data.eligibility.reasons.filter((r) => !["followers", "followers_unknown"].includes(r.code)).map((r) => <li key={r.code} className="flex items-start gap-2"><Mark ok={false} /><span>{r.text}</span></li>)}
            </ul>
          </Section>
          <Section title="About the brand"><About brand={data.about_brand} creatorId={creatorId} /></Section>
          <Section title="My calendar for these dates"><Calendar entries={data.calendar} visible={data.calendar_visible} /></Section>
          {data.similar?.length > 0 && (
            <Section title="Similar briefs">
              <ul className="space-y-1">{data.similar.map((s) => (
                <li key={s.id}><button type="button" onClick={() => onOpen(s)} className="flex w-full items-center justify-between gap-3 rounded-lg px-2 py-1.5 text-left hover:bg-soft">
                  <span className="min-w-0"><span className="line-clamp-1 text-[13px] font-medium">{s.title}</span><span className="text-[11px] text-muted">{s.brand?.name}</span></span>
                  <span className="shrink-0 text-xs font-semibold">{money(s.pay_per_creator, s.currency)}</span></button></li>
              ))}</ul>
            </Section>
          )}
        </>
      )}
    </Shell>
  );
}

export function EventDetail({ creatorId, id, onClose, onJoin, onLeave, can }) {
  const { data, error, reload } = useDetail(creatorId, "event", id);
  const v = data && eventView(data, FMT);
  return (
    <Shell onClose={onClose} label={data?.title || "Event"} footer={data && (
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={() => downloadIcs(data)} className="press inline-flex h-11 items-center gap-1.5 rounded-xl border border-line px-4 text-sm"><CalendarPlus size={15} />Add to calendar</button>
        <span className="flex-1" />
        {v.action.type === "status" ? <><StatusChip tone={v.action.tone}>{v.action.label}</StatusChip><button type="button" disabled={!can.leave.ok} onClick={() => onLeave(data)} className="press h-11 rounded-xl border border-line px-4 text-sm">Leave</button></>
          : <button type="button" disabled={v.action.disabled || !can.join.ok} onClick={() => onJoin(data)} className="press h-11 rounded-xl bg-ink px-6 text-sm font-semibold text-white disabled:bg-soft disabled:text-faint">{v.action.label}</button>}
      </div>
    )}>
      {error ? <div className="p-5 text-sm"><p className="text-bad">{error}</p><button type="button" onClick={reload} className="mt-2 text-accent">Try again</button></div> : !data ? <Skeleton /> : (
        <>
          <div className="space-y-2 px-5 py-4">
            <p className="text-xs font-semibold tracking-widest text-accent">{v.day} {v.date} {v.month} · {v.time}</p>
            <h2 className="text-lg font-semibold leading-snug">{data.title}</h2>
            <div className="flex flex-wrap gap-1.5"><StatusChip tone={data.is_paid ? "ok" : "muted"}>{v.paid}</StatusChip><StatusChip>{v.approval}</StatusChip>{v.full && <StatusChip tone="bad">Full{data.waitlist ? ` · ${data.waitlist} waiting` : ""}</StatusChip>}</div>
            {!v.eligibility.ok && <Reason reason={v.eligibility} />}
            {v.clash && <p className="rounded-lg bg-warn/10 px-2.5 py-1.5 text-xs text-warn">{v.clash}</p>}
            {data.description && <p className="whitespace-pre-line text-[13px] leading-relaxed">{data.description}</p>}
          </div>
          <Section title="Where">
            {data.is_online ? (data.online_url ? <a href={data.online_url} target="_blank" rel="noopener noreferrer" className="text-[13px] text-accent">{data.online_url}</a>
              : <p className="text-[13px] text-muted">Online. The link shows here once your spot is confirmed.</p>)
              : <p className="flex items-start gap-1.5 text-[13px]"><MapPin size={14} className="mt-0.5 text-muted" />{[data.venue_name, data.venue_address, data.city].filter(Boolean).join(", ")}</p>}
          </Section>
          <Section title="Spots">
            <div className="h-1.5 overflow-hidden rounded-full bg-soft"><div className="h-full origin-left rounded-full bg-accent" style={{ transform: `scaleX(${v.spots.ratio})` }} /></div>
            <p className="mt-1 text-xs text-muted">{v.spots.text}. {data.requires_approval ? "The host approves each request." : "Joining is instant until it is full."}</p>
          </Section>
          {(data.deliverables?.length > 0 || data.platforms?.length > 0) && (
            <Section title="Expected content">
              <ul className="space-y-1 text-[13px]">{(data.deliverables || []).map((d) => <li key={d.position}>{d.title}{d.platform ? ` on ${d.platform}` : ""}{d.due_at ? `, due ${day(d.due_at)}` : ""}</li>)}</ul>
              {data.platforms?.length > 0 && <p className="mt-1 text-xs text-muted">Platforms: {data.platforms.join(", ")}</p>}
            </Section>
          )}
          <Section title="About the brand"><About brand={data.about_brand} creatorId={creatorId} /></Section>
          <Section title="My calendar that day"><Calendar entries={data.calendar} visible={data.calendar_visible} /></Section>
        </>
      )}
    </Shell>
  );
}

export default BriefDetail;
