import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, motion } from "motion/react";
import { Lock, Star, X } from "lucide-react";
import { useApp } from "../../store.jsx";
import { inr } from "../../lib/data.js";
import { MIN_DEALS, profileOf, shortDate } from "../../lib/discover.js";
import { Avatar, Chip } from "../ui.jsx";
import { OutreachChip } from "../InviteFlow.jsx";
import { CardActions } from "./CreatorCard.jsx";
import { LockNote, NotShared, Src, VerifiedMark } from "./parts.jsx";
import { cn } from "../../lib/cn.js";

const TABS = ["Overview", "Platforms", "Audience", "Portfolio", "Collaboration", "Availability", "Verification"];
const Section = ({ title, children, src, at }) => (
  <section className="border-b border-line py-4 last:border-0">
    <div className="mb-2 flex items-center justify-between gap-2"><h3 className="text-xs font-medium uppercase tracking-wide text-muted">{title}</h3>{src && <Src src={src} at={at} />}</div>
    {children}
  </section>
);
const Line = ({ k, children }) => <div className="flex items-start justify-between gap-4 py-1 text-sm"><span className="text-muted">{k}</span><span className="text-right font-medium">{children}</span></div>;
const Bar = ({ label, pct }) => (
  <div className="flex items-center gap-3 py-1 text-sm"><span className="w-24 shrink-0 text-muted">{label}</span><span className="h-2 flex-1 overflow-hidden rounded-full bg-soft"><span className="block h-full rounded-full bg-accent" style={{ width: `${Math.min(100, pct)}%` }} /></span><span className="w-10 text-right text-xs">{pct}%</span></div>
);

export default function MediaKitDrawer({ creator, chip, campaign, person, canInvite, canRates, delegated, onClose, onInvite, onContact }) {
  const { state } = useApp();
  const [tab, setTab] = useState("Overview");
  useEffect(() => { if (creator) setTab("Overview"); }, [creator?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!creator) return;
    const k = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [creator, onClose]);

  const c = creator;
  const p = c ? profileOf(c.id) : {};
  const claim = c ? state.claims[c.id] : null;
  const engaged = !!c && (claim?.status === "engaged" || state.deals.some((d) => d.creatorId === c.id));
  const roleOk = ["owner", "brand_manager"].includes(person.role) || (person.role === "branch_manager" && claim?.branch === person.branch) || (person.role === "marketing" && claim?.ownerId === person.id);
  const showShared = canRates && engaged && roleOk;
  const reliable = p.collabs && p.collabs.completed >= MIN_DEALS;

  return createPortal(
    <AnimatePresence>
      {c && (
        <motion.div className="fixed inset-0 z-50 flex justify-end bg-black/20" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
          <motion.aside role="dialog" aria-label={`Media Kit, ${c.name}`} initial={{ x: 48, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 48, opacity: 0 }} transition={{ duration: 0.2 }}
            className="flex h-full w-full flex-col bg-white shadow-xl sm:max-w-xl" onMouseDown={(e) => e.stopPropagation()}>
            <div className="flex items-start gap-3 border-b border-line px-5 py-4">
              <Avatar name={c.name} size={48} />
              <div className="min-w-0 flex-1">
                <p className="flex items-center gap-1.5 text-lg font-semibold">{c.name}<VerifiedMark verified={c.verified} /></p>
                <p className="text-sm text-muted">{c.handle} · {c.city}</p>
                <div className="mt-2"><OutreachChip chip={chip} /></div>
              </div>
              <button onClick={onClose} className="rounded-md p-1 text-muted hover:bg-soft" aria-label="Close"><X size={16} /></button>
            </div>
            <div className="flex gap-1 overflow-x-auto border-b border-line px-3">
              {TABS.map((t) => <button key={t} onClick={() => setTab(t)} className={cn("-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm", tab === t ? "border-ink font-medium" : "border-transparent text-muted hover:text-ink")}>{t}</button>)}
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto px-5">
              {tab === "Overview" && (
                <>
                  <Section title="About" src="D" at={p.sync}>
                    <p className="text-sm">{c.bio}</p>
                    <div className="mt-3 flex flex-wrap gap-1.5">{c.genres.map((g) => <Chip key={g} tone="accent">{g}</Chip>)}{(p.roles || []).map((r) => <Chip key={r}>{r}</Chip>)}</div>
                  </Section>
                  <Section title="Profile">
                    <Line k="Content languages">{p.langs ? p.langs.join(", ") : <NotShared />}</Line>
                    <Line k="Operating region">{p.region || <NotShared />}</Line>
                    <Line k="Representation">{p.manager ? "Has manager (Authorized by creator)" : "Independent"}</Line>
                    <Line k="Contact preference">{p.manager ? "Via manager" : "Via platform chat"}</Line>
                    <Line k="Rating"><span className="inline-flex items-center gap-1"><Star size={12} className="fill-ink" />{c.rating}</span></Line>
                  </Section>
                  <LockNote>Email and phone are never shown. All contact happens through platform chat after an invite or application is accepted.</LockNote>
                  <div className="h-4" />
                </>
              )}
              {tab === "Platforms" && (
                <Section title="Channels">
                  {c.platforms.map(([n, v]) => {
                    const m = p.metrics?.[n];
                    const status = { verified: "Verified account", connected: "Connected", manual: "Manually listed" }[p.accounts?.[n]];
                    return (
                      <div key={n} className="mb-3 rounded-xl border border-line p-3">
                        <div className="flex items-center justify-between"><p className="font-medium">{n}</p><Chip tone={p.accounts?.[n] === "manual" ? "muted" : "ok"}>{status || "Not shared"}</Chip></div>
                        <Line k="Followers">{Intl.NumberFormat("en-IN").format(v)}</Line>
                        <Line k="Engagement rate (90 days)">{m ? `${m.er}%` : <NotShared />}</Line>
                        <Line k="Average views per post">{m ? Intl.NumberFormat("en-IN").format(m.views) : <NotShared />}</Line>
                        <Line k="Follower growth (90 days)">{m ? `${m.growth > 0 ? "+" : ""}${m.growth}%` : <NotShared />}</Line>
                        {n === "YouTube" && <Line k="Watch-time retention">{m?.retention ? `${m.retention}%` : <NotShared />}</Line>}
                        <div className="mt-1"><Src src={p.accounts?.[n] === "manual" ? "D" : "C"} at={m?.at || p.sync} /></div>
                      </div>
                    );
                  })}
                  <p className="text-[11px] text-faint">A YouTube view, an Instagram view and a live viewer are different measures and are never added together.</p>
                </Section>
              )}
              {tab === "Audience" && (p.aud ? (
                <>
                  <Section title="Audience location" src="C" at={p.aud.at}>{Object.entries(p.aud.geo).sort((a, b) => b[1] - a[1]).map(([k, v]) => <Bar key={k} label={k} pct={v} />)}</Section>
                  <Section title="Audience age bracket" src="C" at={p.aud.at}>{Object.entries(p.aud.age).map(([k, v]) => <Bar key={k} label={k.replace("-", "–")} pct={v} />)}<p className="mt-1 text-[11px] text-faint">Audience data. It says nothing about the creator.</p></Section>
                  <Section title="Audience language" src="C" at={p.aud.at}><p className="text-sm">{p.aud.lang.join(", ")}</p></Section>
                  <Section title="Audience authenticity" src="E" at={p.aud.at}>{p.aud.auth ? <p className="text-sm font-medium">{p.aud.auth[0]}–{p.aud.auth[1]}% <span className="font-normal text-muted">estimated range</span></p> : <NotShared />}</Section>
                </>
              ) : <div className="py-6"><LockNote>This creator has not shared audience data. They appear as "Data not shared" in audience filters.</LockNote></div>)}
              {tab === "Portfolio" && (
                <Section title="Selected work" src="D" at={p.sync}>
                  {(p.portfolio || []).length ? <ul className="space-y-2">{p.portfolio.map((w) => <li key={w} className="rounded-lg border border-line px-3 py-2 text-sm">{w}</li>)}</ul> : <NotShared>No portfolio shared</NotShared>}
                </Section>
              )}
              {tab === "Collaboration" && (
                <>
                  <Section title="Public" src="D" at={p.sync}>
                    <Line k="Open to">{p.openTo ? p.openTo.join(", ") : <NotShared />}</Line>
                    <Line k="Formats">{p.formats ? p.formats.join(", ") : <NotShared />}</Line>
                    <Line k="Commercial models">{canRates ? (p.commercial ? p.commercial.join(", ") : <NotShared />) : <span className="text-faint">Needs permission</span>}</Line>
                    <Line k="Collaborations completed">{p.collabs ? `${p.collabs.completed} (${p.collabs.paid} paid, ${p.collabs.barter} barter)` : <NotShared />}</Line>
                    <Line k="Brand categories">{p.collabs ? p.collabs.cats.join(", ") : <NotShared />}</Line>
                    <Line k="Content tone">{p.tone ? p.tone.join(", ") : <NotShared />}</Line>
                    {p.exclusivity && <Line k="Category restriction"><span className="text-warn">{p.exclusivity}</span></Line>}
                    <Line k="Starting-from rates">
                      {!canRates ? <span className="text-faint">Needs permission</span> : p.band ? <span className="text-right">{Object.entries(p.band).map(([k, v]) => <span key={k} className="block">{k} from {inr(v)}</span>)}</span> : <NotShared>Rate not shared</NotShared>}
                    </Line>
                  </Section>
                  <Section title="Shared after acceptance">
                    {showShared ? (
                      <>{Object.entries(c.rates).map(([k, v]) => <Line key={k} k={k}>{inr(v)}</Line>)}<p className="mt-1 text-[11px] text-faint">Shared by the creator with {state.claims[c.id]?.branch || "this"} branch. The private rate floor is never shown.</p></>
                    ) : (
                      <p className="flex items-center gap-2 rounded-lg bg-soft px-3 py-2.5 text-sm text-muted"><Lock size={14} className="shrink-0" /><b className="text-ink">Shared after acceptance.</b> Exact rates appear once the creator accepts, and only to people on the engagement.</p>
                    )}
                  </Section>
                </>
              )}
              {tab === "Availability" && (
                <Section title="Availability" src="D" at={p.sync}>
                  <Line k="Status">{p.avail ? p.avail.status : <NotShared />}</Line>
                  <Line k="Free from">{p.avail ? shortDate(p.avail.from) : <NotShared />}</Line>
                  <Line k="Travel">{p.travel || <NotShared />}</Line>
                  <Line k="On-site or remote">{p.onsite ? p.onsite.join(", ") : <NotShared />}</Line>
                  <Line k="Event capabilities">{p.eventCaps ? p.eventCaps.join(", ") : <NotShared />}</Line>
                  <Line k="Posting frequency">{p.freq || <NotShared />}</Line>
                </Section>
              )}
              {tab === "Verification" && (
                <>
                  <Section title="Identity and accounts" src="V">
                    <Line k="Identity">{c.verified ? "Verified" : <span className="text-muted">Not verified</span>}</Line>
                    {c.platforms.map(([n]) => <Line key={n} k={n}>{{ verified: "Verified account", connected: "Connected", manual: "Manually listed" }[p.accounts?.[n]] || <NotShared />}</Line>)}
                  </Section>
                  <Section title="Reliability" src="S">
                    {reliable && p.rel ? (
                      <>
                        <Line k="On-time delivery">{p.rel.onTime}%</Line>
                        <Line k="Response time">{p.rel.response}</Line>
                        <Line k="Brand testimonials">{p.testimonials ? "Yes" : "None yet"}</Line>
                        <p className="mt-1 text-[11px] text-faint">Based on {p.collabs.completed} completed deals on CollaboNet. The creator can appeal an indicator.</p>
                      </>
                    ) : <p className="text-sm text-muted">Not enough history. Indicators show after {MIN_DEALS} completed deals.</p>}
                  </Section>
                </>
              )}
            </div>

            <div className="flex items-center justify-between gap-3 border-t border-line bg-bg px-5 py-3">
              <p className="text-xs text-faint">Opening a Media Kit is logged for abuse review.</p>
              <CardActions chip={chip} campaign={campaign} canInvite={canInvite} delegated={delegated} onInvite={() => onInvite(c.id)} onContact={(m) => onContact(c.id, m)} />
            </div>
          </motion.aside>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}
