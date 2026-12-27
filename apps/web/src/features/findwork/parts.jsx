// Small Find Work building blocks: brand avatar, cover, enter-once animation, sentinel, overflow menu, fit popover,
// inline disabled reasons and the undo toast.
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { BadgeCheck, Check, CircleHelp, MoreHorizontal, X } from "lucide-react";
import { cn } from "../../lib/cn.js";
import { brandTint, coverTint, initials } from "./format.js";
import { fileUrl } from "./useFindWork.js";

const reduced = () => typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// One IntersectionObserver for every card. A card fades and rises once, when it first enters the viewport:
// at most 6 at a time, 60 ms apart. Transform and opacity only.
let observer = null;
const waiting = new Map();
let queue = [];
let ticking = false;
function pump() {
  // More than 6 waiting (a fast scroll): show the extras at once, without animation.
  while (queue.length > 6) queue.shift()(true);
  if (ticking || !queue.length) return;
  ticking = true;
  queue.shift()(false);
  setTimeout(() => { ticking = false; pump(); }, 60);
}
function watch(el, fn) {
  if (typeof IntersectionObserver === "undefined") { fn(); return () => {}; }
  observer ||= new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      const cb = waiting.get(e.target);
      waiting.delete(e.target);
      observer.unobserve(e.target);
      if (cb) { queue.push(cb); pump(); }
    }
  }, { rootMargin: "0px 0px -40px 0px" });
  waiting.set(el, fn);
  observer.observe(el);
  return () => { waiting.delete(el); observer?.unobserve(el); };
}
const entered = new Set(); // ids already shown, so going back does not replay the animation
export function useEnterOnce(id) {
  const ref = useRef(null);
  const [shown, setShown] = useState(() => (entered.has(id) || reduced() ? "instant" : ""));
  useEffect(() => {
    if (shown || !ref.current) return undefined;
    return watch(ref.current, (instant) => { entered.add(id); setShown(instant ? "instant" : "animate"); });
  }, [id, shown]);
  return [ref, shown === "animate" ? "fw-entered" : shown === "instant" ? "" : "fw-enter"];
}

// Calls onVisible once when the element is within `rootMargin` of the scroll area.
export function useInView(onVisible, { rootMargin = "0px", once = true, root = null, enabled = true, refresh } = {}) {
  const ref = useRef(null);
  const cb = useRef(onVisible);
  cb.current = onVisible;
  useEffect(() => {
    const el = ref.current;
    if (!el || !enabled || typeof IntersectionObserver === "undefined") return undefined;
    const io = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) { cb.current(); if (once) io.disconnect(); }
    }, { rootMargin, root: root?.current || null });
    io.observe(el);
    return () => io.disconnect();
  }, [rootMargin, once, root, enabled, refresh]);
  return ref;
}

export function useFile(creatorId, fileId) {
  const [url, setUrl] = useState(null);
  const ref = useInView(() => { fileUrl(creatorId, fileId).then(setUrl).catch(() => setUrl(null)); }, { rootMargin: "400px", enabled: !!fileId });
  return [ref, url];
}

export function BrandAvatar({ creatorId, brand, size = 40 }) {
  const [ref, url] = useFile(creatorId, brand?.logo_file_id);
  return (
    <span ref={ref} style={{ width: size, height: size }} className={cn("relative inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full text-[13px] font-semibold", brandTint(brand?.id))} aria-hidden="true">
      {initials(brand?.name)}
      {url && <img src={url} alt="" loading="lazy" decoding="async" className="absolute inset-0 size-full object-cover" />}
    </span>
  );
}

export const Verified = ({ on }) => (on ? <BadgeCheck size={14} className="shrink-0 text-info" aria-label="Verified brand" /> : null);

// The first image attached to the brief, or a generated cover keyed to the primary genre. The box reserves its
// aspect ratio, so nothing moves when the image arrives; the image fades over a blurred tint.
export function Cover({ creatorId, item, platforms = [], summary, icons, vtName, compact = false }) {
  const [ref, url] = useFile(creatorId, item.cover_file_id);
  const [loaded, setLoaded] = useState(false);
  return (
    <div ref={ref} style={vtName ? { viewTransitionName: vtName } : undefined}
      className={cn("relative w-full overflow-hidden bg-gradient-to-br", compact ? "h-[68px]" : "aspect-[4/3] sm:aspect-video", coverTint(item.genres?.[0]))}>
      {url ? (
        <img src={url} alt="" loading="lazy" decoding="async" onLoad={() => setLoaded(true)}
          className={cn("absolute inset-0 size-full object-cover transition-opacity duration-200 ease-out", loaded ? "opacity-100" : "opacity-0")} />
      ) : (
        <div className={cn("absolute inset-0 flex", compact ? "flex-row items-center justify-between gap-3 px-4" : "flex-col justify-end gap-2 p-5")}>
          <div className="flex shrink-0 gap-1.5">{platforms.map((p) => <span key={p} className="inline-flex items-center gap-1 rounded-full bg-white/80 px-2 py-0.5 text-[11px] font-medium capitalize text-ink">{icons?.[p]}{p}</span>)}</div>
          {summary && <p className={cn("font-semibold tracking-tight text-ink/80", compact ? "min-w-0 truncate text-sm" : "text-lg")}>{summary}</p>}
        </div>
      )}
      {url && !loaded && <div className="absolute inset-0 backdrop-blur-xl" />}
    </div>
  );
}

// A disabled button always says why, on screen, not only in a hover title.
export function Reason({ reason, id }) {
  if (!reason) return null;
  return (
    <p id={id} className="mt-1.5 text-xs text-muted">
      {reason.text}{reason.fix && <> · <Link to={reason.fix.to} className="font-medium text-accent">{reason.fix.label} →</Link></>}
    </p>
  );
}

export function Menu({ label = "More actions", items }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const key = (e) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", key); };
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <button type="button" aria-label={label} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)} className="press rounded-full p-2 text-muted hover:bg-soft hover:text-ink"><MoreHorizontal size={18} /></button>
      {open && (
        <div role="menu" className="pop-in absolute right-0 top-full z-30 mt-1 w-52 overflow-hidden rounded-xl border border-line bg-white py-1 shadow-lg">
          {items.map((it) => <button key={it.label} role="menuitem" type="button" onClick={() => { setOpen(false); it.onClick(); }} className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-soft">{it.icon}{it.label}</button>)}
        </div>
      )}
    </div>
  );
}

const MARK = { true: <Check size={13} className="text-ok" aria-label="Yes" />, false: <X size={13} className="text-bad" aria-label="No" />, null: <CircleHelp size={13} className="text-faint" aria-label="Unknown" /> };
export function FitStrip({ fit }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const key = (e) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", key); };
  }, [open]);
  if (!fit?.level) return null;
  const tone = fit.level === "strong" ? "bg-ok/10 text-ok" : fit.level === "good" ? "bg-accent-soft text-accent" : "bg-soft text-muted";
  return (
    <div ref={ref} className="relative">
      <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)} className={cn("press inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium", tone)}>
        {fit.label}<span className="font-normal opacity-70">· why?</span>
      </button>
      {open && (
        <div role="dialog" aria-label="Why this fit" className="pop-in pop-in-left absolute left-0 top-full z-30 mt-1.5 w-72 rounded-xl border border-line bg-white p-3 shadow-lg">
          <ul className="space-y-1.5 text-[13px]">
            {fit.reasons.map((r) => (
              <li key={r.key} className="flex items-start gap-2">
                <span className="mt-0.5">{MARK[String(r.ok)]}</span>
                <span className="min-w-0 flex-1">{r.text}{r.fix && <> <Link to={r.fix.to} className="text-accent">{r.fix.label}</Link></>}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

// Bottom toast with an Undo button (hide brand, not interested) or a plain message (errors, queued actions).
export function FeedToast({ toast, onClose }) {
  useEffect(() => {
    if (!toast) return undefined;
    const t = setTimeout(onClose, toast.undo ? 6000 : 4200);
    return () => clearTimeout(t);
  }, [toast, onClose]);
  if (!toast) return null;
  return (
    <div role="status" aria-live="polite" className="fixed inset-x-3 bottom-4 z-[60] mx-auto flex max-w-md items-center gap-3 rounded-xl border border-line bg-ink px-4 py-3 text-sm text-white shadow-lg sm:bottom-6">
      <span className={cn("size-2 shrink-0 rounded-full", toast.tone === "bad" ? "bg-bad" : toast.tone === "warn" ? "bg-warn" : "bg-ok")} />
      <span className="min-w-0 flex-1">{toast.text}</span>
      {toast.undo && <button type="button" onClick={() => { toast.undo(); onClose(); }} className="font-semibold text-accent-soft underline-offset-2 hover:underline">Undo</button>}
      <button type="button" onClick={onClose} aria-label="Dismiss" className="text-white/60 hover:text-white"><X size={14} /></button>
    </div>
  );
}

export function haptic() {
  if (typeof navigator !== "undefined" && typeof navigator.vibrate === "function" && window.matchMedia?.("(pointer: coarse)").matches) navigator.vibrate(10);
}
