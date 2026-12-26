import { useEffect, useRef, useState } from "react";
import { Bookmark, Check, ChevronDown, CircleSlash, HelpCircle, Lock, Timer } from "lucide-react";
import { fmtK, profileOf, shortDate } from "../../lib/discover.js";
import { fmtLong } from "../../lib/outreach.js";
import { ORG } from "../../lib/data.js";
import { Avatar, Button, Card, Chip } from "../ui.jsx";
import { OutreachChip } from "../InviteFlow.jsx";
import { NotShared, Src, VerifiedMark } from "./parts.jsx";
import { cn } from "../../lib/cn.js";

const SHORT = { Instagram: "IG", YouTube: "YT", Twitch: "Twitch", LinkedIn: "LinkedIn", TikTok: "TikTok" };

// "Contact owner" replaces the vague "Ask or request": four clear routes.
const CONTACT = [["ask", "Ask owner", "A question, no commitment"], ["handoff", "Request handoff", "Move the relationship to you"], ["delegation", "Request delegation", "Outreach for one brief only"], ["notify", "Notify me when free", "Get a ping when the claim ends"]];

function ContactMenu({ onPick }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const h = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false);
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <Button size="sm" onClick={() => setOpen((o) => !o)} aria-expanded={open}>Contact owner <ChevronDown size={13} /></Button>
      {open && (
        <ul className="absolute bottom-full right-0 z-30 mb-1.5 w-60 rounded-xl border border-line bg-white p-1 shadow-xl" role="menu">
          {CONTACT.map(([k, l, h]) => (
            <li key={k}><button role="menuitem" className="w-full rounded-lg px-3 py-2 text-left hover:bg-soft" onClick={() => { setOpen(false); onPick(k); }}><span className="block text-[13px] font-medium">{l}</span><span className="block text-xs text-muted">{h}</span></button></li>
          ))}
        </ul>
      )}
    </div>
  );
}

// The one clear next action for the relationship state. Cards and the Media Kit drawer share it.
export function CardActions({ chip, campaign, canInvite, delegated, onInvite, onContact, onKit, className }) {
  const here = campaign?.id;
  const coolsHere = chip.kind === "cooldown" && (chip.scope === "brand" || (here && chip.cooldownRef === here));
  let action;
  if (!canInvite) action = null;
  else if (chip.kind === "unassigned") action = <span className="text-xs text-muted">In the reassignment queue</span>;
  else if (coolsHere) action = <span className="flex items-center gap-1 text-xs text-muted"><Timer size={12} />{chip.scope === "brand" ? "Cooling down" : "Cooling down for this brief"} until {fmtLong(chip.cooldownUntil)}</span>;
  else if (chip.kind === "manager" && chip.strict && !delegated) action = <Button size="sm" onClick={() => onContact("delegation")}>Ask for delegation</Button>;
  else if (["contacted", "engaged"].includes(chip.kind) && !chip.mine && !delegated) action = <ContactMenu onPick={onContact} />;
  else action = <Button size="sm" onClick={onInvite} title={chip.kind === "cooldown" ? "They declined another brief. Inviting to a different one is allowed, with a warning." : ""}>Invite</Button>;
  return (
    <div className={cn("flex flex-wrap items-center justify-end gap-2", className)}>
      {onKit && <Button size="sm" variant="secondary" onClick={onKit}>Media Kit</Button>}
      {action}
    </div>
  );
}

const FIT_ICON = { met: <Check size={13} className="text-ok" />, not: <CircleSlash size={13} className="text-bad" />, unknown: <HelpCircle size={13} className="text-faint" /> };
const FIT_TEXT = { met: "Met", not: "Not met", unknown: "Not shared" };

export function FitChecklist({ fit }) {
  return (
    <ul className="mt-2 space-y-1 rounded-lg bg-soft px-3 py-2">
      {fit.rows.filter((r) => r.state !== "na").map((r) => (
        <li key={r.key} className="flex items-start gap-2 text-xs">
          <span className="mt-0.5">{FIT_ICON[r.state]}</span>
          <span className="w-24 shrink-0 font-medium">{r.label}</span>
          <span className="text-muted">{FIT_TEXT[r.state]}{r.note && r.state !== "unknown" ? `. ${r.note}` : ""}</span>
        </li>
      ))}
    </ul>
  );
}

export default function CreatorCard({ item, chip, fit, x, selected, onSelect, onKit, onInvite, onContact, canInvite, canRates, delegated, listCount, view }) {
  const { c } = item;
  const p = profileOf(c.id);
  const [showFit, setShowFit] = useState(false);
  const plats = (x.platforms.length ? c.platforms.filter(([n]) => x.platforms.includes(n)) : [...c.platforms].sort((a, b) => b[1] - a[1]).slice(0, 2));
  const manual = plats.some(([n]) => p.accounts?.[n] === "manual");
  const claimExpired = chip.claim?.status === "claimed" && chip.claim.ownerId === x.person.id && chip.claim.until < Date.now();
  const topGeo = p.aud ? Object.entries(p.aud.geo).sort((a, b) => b[1] - a[1])[0] : null;
  const topAge = p.aud ? Object.entries(p.aud.age).sort((a, b) => b[1] - a[1])[0] : null;
  const bandEntries = p.band ? Object.entries(p.band) : [];
  // Lead with the main format (Reel or Video); fall back to the lowest band.
  const band = bandEntries.find(([k]) => k === "Reel" || k === "Video") || (bandEntries.length ? [...bandEntries].sort((a, b) => a[1] - b[1])[0] : null);
  const av = p.avail;

  return (
    <Card className={cn("lift flex h-full flex-col p-4", selected && "border-accent ring-1 ring-accent/30")}>
      {/* 1. Who */}
      <div className="flex items-start gap-3">
        <Avatar name={c.name} size={40} />
        <div className="min-w-0 flex-1">
          <button onClick={onKit} className="draw flex items-center gap-1.5 text-left font-medium">{c.name}<VerifiedMark verified={c.verified} /></button>
          <p className="truncate text-xs text-muted">{c.handle} · {c.city} · {p.manager ? "Has manager (Authorized by creator)" : "Independent"}</p>
        </div>
        {listCount > 0 && <span title={`In ${listCount} list${listCount > 1 ? "s" : ""}`} className="mt-1 text-faint"><Bookmark size={14} className="fill-current" /></span>}
        <input type="checkbox" checked={selected} onChange={onSelect} className="mt-1 size-4 accent-[#0f6b5c]" aria-label={`Select ${c.name}`} />
      </div>

      <div className={cn("mt-3 space-y-1.5 text-[13px]", view === "list" && "sm:grid sm:grid-cols-2 sm:gap-x-6 sm:space-y-0 sm:gap-y-1.5")}>
        {/* 2. Fit */}
        <div className={view === "list" ? "sm:col-span-2" : ""}>
          {fit ? (
            <button onClick={() => setShowFit((s) => !s)} aria-expanded={showFit} className="inline-flex items-center gap-1.5 font-medium text-ink">
              <span className="flex gap-0.5" aria-hidden>{fit.rows.filter((r) => r.state !== "na").map((r) => <span key={r.key} className={cn("size-1.5 rounded-full", r.state === "met" ? "bg-ok" : r.state === "not" ? "bg-bad/70" : "bg-line")} />)}</span>
              {fit.met} of {fit.total} criteria met<ChevronDown size={12} className={cn("text-faint transition-transform", showFit && "rotate-180")} />
            </button>
          ) : item.total > 0 ? <span className="font-medium">Meets {item.met} of {item.total} filters</span> : <span className="text-muted">{c.genres.join(", ")}</span>}
          {item.status === "close" && <Chip tone="warn" className="ml-2">Missing: {item.missing.join(", ")}</Chip>}
          {item.status === "nodata" && <Chip tone="muted" className="ml-2">Data not shared: {item.noData.join(", ")}</Chip>}
          {showFit && fit && <FitChecklist fit={fit} />}
        </div>

        {/* 3. Reach and engagement */}
        <p className="flex flex-wrap items-baseline gap-x-2">
          {plats.map(([n, v]) => {
            const m = p.metrics?.[n];
            return <span key={n}><b className="font-medium">{SHORT[n] || n} {fmtK(v)}</b> <span className="text-muted">{m ? `${m.er}% ER` : <NotShared>ER not shared</NotShared>}</span></span>;
          })}
          <Src src={manual ? "D" : "C"} at={manual ? p.sync : plats.map(([n]) => p.metrics?.[n]?.at).filter(Boolean).sort().pop() || p.sync} />
        </p>

        {/* 4. Audience */}
        <p className="flex flex-wrap items-baseline gap-x-2">
          {p.aud ? <><span className="text-muted">Audience: {topGeo[1]}% {topGeo[0]} · {topAge[1]}% aged {topAge[0].replace("-", "–")}</span><Src src="C" at={p.aud.at} /></> : <span className="text-muted">Audience: <NotShared>Data not shared</NotShared></span>}
        </p>

        {/* 5. Availability, rate, restrictions */}
        <p className="flex flex-wrap items-baseline gap-x-2 text-muted">
          <span>{av ? (av.status === "Accepting briefs" ? "Accepting briefs" : av.status === "Booked" ? `Booked until ${shortDate(av.from)}` : `Limited, free from ${shortDate(av.from)}`) : <NotShared>Availability not shared</NotShared>}</span>
          <span aria-hidden>·</span>
          {!canRates ? <span className="inline-flex items-center gap-1 text-faint"><Lock size={11} />Rates need permission</span> : band ? <span>{band[0]} from ₹{fmtK(band[1])} <span className="text-faint">(public)</span></span> : <NotShared>Rate not shared</NotShared>}
          {p.exclusivity && <span className="text-warn">· Category restriction: {p.exclusivity}</span>}
        </p>
      </div>

      {claimExpired && <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs text-warn">Your {ORG.claimMinutes}-minute claim expired. The creator is re-checked when you invite again.</p>}

      {/* Relationship chip and one clear action sit at the bottom */}
      <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-4">
        <div className="min-w-0"><OutreachChip chip={chip} />{chip.note && chip.kind === "unassigned" && <p className="mt-1 text-xs text-faint">{chip.note}</p>}</div>
        <CardActions chip={chip} campaign={x.campaign} canInvite={canInvite} delegated={delegated} onInvite={onInvite} onContact={onContact} onKit={onKit} />
      </div>
    </Card>
  );
}
