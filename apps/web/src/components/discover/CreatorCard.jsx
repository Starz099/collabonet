import { useEffect, useRef, useState } from "react";
import { BadgeCheck, Bookmark, Check, ChevronDown, CircleSlash, HelpCircle, History, Lock, Timer, UserPlus, Users } from "lucide-react";
import { fmtK, profileOf, shortDate } from "../../lib/discover.js";
import { fmtLong } from "../../lib/outreach.js";
import { ORG } from "../../lib/data.js";
import { Button, Chip } from "../ui.jsx";
import { NotShared, Src } from "./parts.jsx";
import { cn } from "../../lib/cn.js";

const SHORT = { Instagram: "IG", YouTube: "YT", Twitch: "Twitch", LinkedIn: "LinkedIn", TikTok: "TikTok" };
const UNIT = { YouTube: "subscribers", Twitch: "followers", LinkedIn: "followers" };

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
      <Button size="sm" variant="secondary" className="h-9 border-primary px-4" onClick={() => setOpen((o) => !o)} aria-expanded={open}>Contact owner <ChevronDown size={14} /></Button>
      {open && (
        <ul className="pop-in absolute right-0 top-full z-30 mt-1.5 w-60 rounded-xl border border-card-border bg-surface-container-lowest p-1 shadow-card-hover" role="menu">
          {CONTACT.map(([k, l, h]) => (
            <li key={k}><button role="menuitem" className="w-full rounded-lg px-3 py-2 text-left hover:bg-surface-container-low" onClick={() => { setOpen(false); onPick(k); }}><span className="type-label-lg block text-on-surface">{l}</span><span className="type-body-sm block text-on-surface-variant">{h}</span></button></li>
          ))}
        </ul>
      )}
    </div>
  );
}

// The one clear next action for the relationship state. Cards and the Media Kit drawer share it.
export function CardActions({ chip, campaign, canInvite, delegated, onInvite, onContact, onKit, name, className, children }) {
  const here = campaign?.id;
  const coolsHere = chip.kind === "cooldown" && (chip.scope === "brand" || (here && chip.cooldownRef === here));
  let action;
  if (!canInvite) action = null;
  else if (chip.kind === "unassigned") action = <span className="type-body-sm text-on-surface-variant">In the reassignment queue</span>;
  else if (coolsHere) action = <span className="type-body-sm flex items-center gap-1 text-on-surface-variant"><Timer size={12} />{chip.scope === "brand" ? "Cooling down" : "Cooling down for this brief"} until {fmtLong(chip.cooldownUntil)}</span>;
  else if (chip.kind === "manager" && chip.strict && !delegated) action = <Button size="sm" variant="secondary" className="h-9 border-primary px-4" onClick={() => onContact("delegation")}>Ask for delegation</Button>;
  else if (["contacted", "engaged"].includes(chip.kind) && !chip.mine && !delegated) action = <ContactMenu onPick={onContact} />;
  else action = <Button size="sm" variant="highlight" className="h-9 px-4" onClick={onInvite} title={chip.kind === "cooldown" ? "They declined another brief. Inviting to a different one is allowed, with a warning." : ""}><UserPlus size={15} />Invite</Button>;
  return (
    <div className={cn("flex flex-wrap items-center justify-end gap-2", className)}>
      {children}
      {onKit && <Button size="sm" variant="secondary" className="h-9 px-3.5" onClick={onKit} aria-label={name ? `Open Media Kit for ${name}` : undefined}>Media Kit</Button>}
      {action}
    </div>
  );
}

const FIT_ICON = { met: <Check size={13} className="text-ok" />, not: <CircleSlash size={13} className="text-bad" />, unknown: <HelpCircle size={13} className="text-faint" /> };
const FIT_TEXT = { met: "Met", not: "Not met", unknown: "Not shared" };

export function FitChecklist({ fit }) {
  return (
    <ul className="mt-2 space-y-1 rounded-lg border border-card-border bg-surface-container-low px-3 py-2">
      {fit.rows.filter((r) => r.state !== "na").map((r) => (
        <li key={r.key} className="type-body-sm flex items-start gap-2">
          <span className="mt-0.5">{FIT_ICON[r.state]}</span>
          <span className="w-24 shrink-0 font-medium text-on-surface">{r.label}</span>
          <span className="text-on-surface-variant">{FIT_TEXT[r.state]}{r.note && r.state !== "unknown" ? `. ${r.note}` : ""}</span>
        </li>
      ))}
    </ul>
  );
}

// Relationship pill: the colour follows the state (worked with = neutral, engaged = info, being contacted = alert).
const CHIP_STYLE = {
  engaged: ["bg-info-container text-on-info-container border-info-container", Users],
  contacted: ["bg-unread-container text-on-unread-container border-unread-container", Timer],
  manager: ["bg-unread-container text-on-unread-container border-unread-container", Timer],
  cooldown: ["bg-amber-50 text-warn border-amber-200", Timer],
  past: ["bg-surface-container-low text-on-surface border-card-border", History],
  available: ["bg-secondary-container text-on-secondary-container border-secondary-container", Check],
};
export function RelationshipPill({ chip }) {
  const [cls, Icon] = CHIP_STYLE[chip.kind] || ["bg-surface-container-low text-on-surface border-card-border", History];
  return (
    <span className={cn("type-label-sm inline-flex max-w-full items-center gap-1.5 rounded-full border px-3 py-1 text-left", cls)}>
      <Icon size={13} className="shrink-0" aria-hidden />{chip.label}
    </span>
  );
}

const AVATAR_TONES = ["bg-surface-container text-on-surface", "bg-info-container text-on-info-container", "bg-periwinkle-container text-on-periwinkle-container", "bg-unread-container text-on-unread-container"];
const toneFor = (seed = "") => AVATAR_TONES[[...seed].reduce((n, ch) => n + ch.charCodeAt(0), 0) % AVATAR_TONES.length];
const initialsOf = (name = "") => name.split(" ").map((w) => w[0]).slice(0, 2).join("");

const Cell = ({ label, children }) => (
  <div className="min-w-0">
    <p className="type-label-sm text-on-surface-variant">{label}</p>
    <div className="mt-0.5 min-w-0">{children}</div>
  </div>
);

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
  const list = view === "list";
  const at = manual ? p.sync : plats.map(([n]) => p.metrics?.[n]?.at).filter(Boolean).sort().pop() || p.sync;
  const headline = c.headline || c.genres.join(" & ");
  const bio = c.bio && c.bio !== c.headline ? c.bio : "";

  // Reach cells: one platform shows followers and engagement apart; two platforms share a cell each.
  const er = (n) => p.metrics?.[n]?.er;
  const reach = plats.length === 1
    ? [
      <Cell key="r" label={plats[0][0]}><p className="type-title-md tabular-nums text-on-surface">{fmtK(plats[0][1])} {UNIT[plats[0][0]] || "followers"}</p></Cell>,
      <Cell key="e" label="Engagement"><p className="type-title-md tabular-nums text-on-surface">{er(plats[0][0]) != null ? `${er(plats[0][0])}% ER` : <NotShared>Not shared</NotShared>}</p></Cell>,
    ]
    : plats.map(([n, v]) => (
      <Cell key={n} label={n}><p className="type-title-md tabular-nums text-on-surface">{fmtK(v)}{er(n) != null ? ` · ${er(n)}% ER` : ""}</p></Cell>
    ));
  if (!plats.length) reach.push(<Cell key="none" label="Reach"><NotShared>No platforms shared</NotShared></Cell>);

  const select = (
    <span className="relative inline-grid size-9 shrink-0 place-items-center">
      <input type="checkbox" checked={selected} onChange={onSelect} aria-label={`Select ${c.name}`} title="Select to save to a list, compare or invite"
        className="peer absolute inset-0 size-9 cursor-pointer appearance-none rounded-full border border-card-border bg-surface-container-lowest transition-colors duration-state-change hover:bg-surface-container-low checked:border-primary checked:bg-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/25" />
      <Bookmark size={16} aria-hidden className="pointer-events-none relative text-on-surface-variant peer-checked:fill-current peer-checked:text-on-primary" />
    </span>
  );

  return (
    <article className={cn(
      "flex h-full flex-col gap-gutter-md transition-colors duration-state-change ease-state-change",
      list ? "px-gutter-xl py-gutter-xl hover:bg-surface-container-low/50" : "rounded-xl border border-card-border bg-surface-container-lowest p-gutter-lg shadow-card hover:shadow-card-hover",
      selected && (list ? "bg-periwinkle-container/30" : "border-primary"),
    )}>
      {/* 1. Who, and the next step */}
      <div className={cn("flex justify-between gap-gutter-md", list ? "flex-col @min-[640px]:flex-row @min-[640px]:items-center" : "flex-col")}>
        <div className="flex min-w-0 items-center gap-gutter-md">
          <span role="img" aria-label={c.name} className={cn("grid size-14 shrink-0 place-items-center rounded-full border border-card-border", toneFor(c.name))}>
            <span className="type-title-md font-display">{initialsOf(c.name)}</span>
          </span>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <button type="button" onClick={onKit} className="draw type-title-lg text-left text-on-surface">{c.name}</button>
              {c.verified
                ? <BadgeCheck size={17} className="shrink-0 fill-primary text-on-primary" aria-label="Verified" />
                : <span className="type-label-sm rounded-full border border-card-border bg-surface-container-low px-2 py-0.5 text-on-surface-variant">Not verified</span>}
            </div>
            <p className="type-body-md truncate font-medium text-on-surface">{[headline, c.city].filter(Boolean).join(" · ")}</p>
            <p className="type-mono-sm truncate font-normal text-on-surface-variant">{[c.handle, p.manager ? "Has manager (Authorized by creator)" : "Independent"].filter(Boolean).join(" · ")}</p>
          </div>
        </div>
        <CardActions chip={chip} campaign={x.campaign} canInvite={canInvite} delegated={delegated} onInvite={onInvite} onContact={onContact} onKit={onKit} name={c.name}
          className={cn("shrink-0", !list && "justify-start")}>{select}</CardActions>
      </div>

      {/* 2. Bio and fit */}
      {(bio || fit || item.total > 0 || item.status === "close" || item.status === "nodata") && (
        <div className="type-body-md space-y-1.5 text-on-surface-variant">
          {bio && <p className="max-w-2xl text-pretty">{bio}</p>}
          <div className="flex flex-wrap items-center gap-2">
            {fit ? (
              <button type="button" onClick={() => setShowFit((s) => !s)} aria-expanded={showFit} className="type-label-md inline-flex items-center gap-1.5 text-on-surface">
                <span className="flex gap-0.5" aria-hidden>{fit.rows.filter((r) => r.state !== "na").map((r) => <span key={r.key} className={cn("size-1.5 rounded-full", r.state === "met" ? "bg-ok" : r.state === "not" ? "bg-bad/70" : "bg-surface-container-highest")} />)}</span>
                {fit.met} of {fit.total} criteria met<ChevronDown size={12} className={cn("text-on-surface-variant transition-transform", showFit && "rotate-180")} />
              </button>
            ) : item.total > 0 ? <span className="type-label-md text-on-surface">Meets {item.met} of {item.total} filters</span> : null}
            {item.status === "close" && <Chip tone="warn">Missing: {item.missing.join(", ")}</Chip>}
            {item.status === "nodata" && <Chip tone="muted">Data not shared: {item.noData.join(", ")}</Chip>}
          </div>
          {showFit && fit && <FitChecklist fit={fit} />}
        </div>
      )}

      {/* 3. Metrics strip: reach, engagement, connection, audience */}
      <div className={cn("grid gap-gutter-md rounded-lg border border-card-border bg-surface-container-low/70 px-gutter-md py-gutter-sm", list ? "grid-cols-2 @min-[640px]:grid-cols-4" : "grid-cols-2")}>
        {reach}
        <Cell label="Connection">
          <p className="type-body-sm font-medium text-on-surface">{manual ? "Creator-declared" : "Platform-connected"}</p>
          <Src src={manual ? "D" : "C"} at={at} className="sr-only" />
        </Cell>
        <Cell label="Audience data">
          {p.aud
            ? <p className="type-body-sm text-on-surface">{topGeo[1]}% {topGeo[0]} · {topAge[1]}% aged {topAge[0].replace("-", "–")}</p>
            : <p className="type-body-sm text-on-surface-variant">Not shared</p>}
        </Cell>
      </div>

      {/* 4. Availability, rate and restrictions */}
      <p className="type-body-sm -mt-1 flex flex-wrap items-baseline gap-x-2 text-on-surface-variant">
        <span>{av ? (av.status === "Accepting briefs" ? "Accepting briefs" : av.status === "Booked" ? `Booked until ${shortDate(av.from)}` : `Limited, free from ${shortDate(av.from)}`) : "Availability not shared"}</span>
        <span aria-hidden>·</span>
        {!canRates ? <span className="inline-flex items-center gap-1"><Lock size={11} />Rates need permission</span> : band ? <span>{band[0]} from ₹{fmtK(band[1])} (public)</span> : <span>Rate not shared</span>}
        {p.exclusivity && <span className="text-warn">· Category restriction: {p.exclusivity}</span>}
        {listCount > 0 && <span className="inline-flex items-center gap-1"><span aria-hidden>·</span><Bookmark size={11} className="fill-current" />In {listCount} list{listCount > 1 ? "s" : ""}</span>}
      </p>

      {claimExpired && <p className="type-body-sm rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5 text-warn">Your {ORG.claimMinutes}-minute claim expired. The creator is re-checked when you invite again.</p>}

      {/* 5. Relationship and genres */}
      <div className="mt-auto flex flex-wrap items-center justify-between gap-gutter-sm">
        <div className="min-w-0"><RelationshipPill chip={chip} />{chip.note && chip.kind === "unassigned" && <p className="type-body-sm mt-1 text-on-surface-variant">{chip.note}</p>}</div>
        {c.genres.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5">
            {c.genres.map((g) => <span key={g} className="type-label-sm rounded-full bg-surface-container-low px-2.5 py-0.5 text-on-surface-variant">{g}</span>)}
          </div>
        )}
      </div>
    </article>
  );
}

