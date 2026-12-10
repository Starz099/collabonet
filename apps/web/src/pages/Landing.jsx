import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Check } from "lucide-react";
import { BlurFade } from "../components/magicui/blur-fade.jsx";
import { BorderBeam } from "../components/magicui/border-beam.jsx";
import { NumberTicker } from "../components/magicui/number-ticker.jsx";
import { ShimmerButton } from "../components/magicui/shimmer-button.jsx";
import { STAGES } from "../lib/deal.js";
import { useApp } from "../store.jsx";

const STEPS = [
  ["Engage", "Invite or apply. Chat opens only after the other side says yes."],
  ["Converse", "One thread per brand and creator, with labeled participants."],
  ["Contract", "Prefilled from the brief and chat. Signed by people with authority."],
  ["Fund", "A protected payment hold puts the deal live."],
  ["Execute", "Submit, review, approve. Money moves only on approved work."],
  ["Close", "Both sides review each other. Reviews appear together."],
];

export default function Landing() {
  const nav = useNavigate();
  const { session } = useApp();
  const enter = () => nav(session ? (session.persona === "brand" ? "/brand" : "/creator") : "/start");
  return (
    <div className="min-h-full bg-bg">
      <header className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
        <span className="flex items-center gap-2 text-[15px] font-semibold tracking-tight">
          <span className="grid size-7 place-items-center rounded-lg bg-ink text-[13px] text-white">C</span>CollaboNet
        </span>
        <button onClick={enter} className="draw text-sm text-muted hover:text-ink">Open the demo</button>
      </header>

      <section className="relative mx-auto grid min-h-[calc(100vh-4rem)] max-w-6xl items-center gap-12 px-6 pb-16 lg:grid-cols-[1.05fr_1fr]">
        <div className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[70%]"><div className="dot-pattern h-full w-full" /></div>
        <div>
          <BlurFade delay={0.05}><p className="mb-4 text-sm font-medium text-accent">Brands and creators, one pipeline</p></BlurFade>
          <BlurFade delay={0.12}>
            <h1 className="text-5xl font-semibold leading-[1.05] tracking-tight text-balance md:text-6xl">From first invite to final payout, in one place.</h1>
          </BlurFade>
          <BlurFade delay={0.2}>
            <p className="mt-5 max-w-md text-base text-muted">Every brief, chat, contract, deliverable and payment lives in one deal. Brands act as organizations, and every action is signed by a named person.</p>
          </BlurFade>
          <BlurFade delay={0.28}>
            <div className="mt-8 flex flex-wrap items-center gap-4">
              <ShimmerButton onClick={enter}>Open the demo <ArrowRight size={16} /></ShimmerButton>
              <Link to="/start" className="draw text-sm font-medium">Choose a role</Link>
            </div>
          </BlurFade>
          <BlurFade delay={0.36}>
            <dl className="mt-12 grid max-w-md grid-cols-3 gap-6 border-t border-line pt-6">
              {[[6, "stages in the spine"], [10, "role scopes"], [1, "voice per brand"]].map(([n, l]) => (
                <div key={l}><dt className="text-2xl font-semibold"><NumberTicker value={n} /></dt><dd className="text-xs text-muted">{l}</dd></div>
              ))}
            </dl>
          </BlurFade>
        </div>

        <BlurFade delay={0.3} direction="up" offset={14}>
          <div className="relative overflow-hidden rounded-2xl border border-line bg-white p-6 shadow-[0_20px_50px_-30px_rgba(0,0,0,.25)]">
            <BorderBeam size={120} duration={9} />
            <div className="flex items-center justify-between">
              <div><p className="text-xs text-muted">Deal D-1001</p><p className="font-medium">Monsoon Reels</p></div>
              <span className="rounded-full border border-green-200 bg-green-50 px-2 py-0.5 text-xs font-medium text-ok">Active</span>
            </div>
            <ol className="mt-6 space-y-3">
              {STAGES.map((s, i) => (
                <li key={s} className="flex items-center gap-3 text-sm">
                  <span className={`grid size-5 place-items-center rounded-full text-[11px] ${i < 4 ? "bg-accent text-white" : i === 4 ? "border border-accent text-accent" : "border border-line text-faint"}`}>{i < 4 ? <Check size={11} /> : i + 1}</span>
                  <span className={i > 4 ? "text-faint" : ""}>{s}</span>
                  {i === 4 && <span className="ml-auto text-xs text-muted">1 deliverable in review</span>}
                </li>
              ))}
            </ol>
            <div className="mt-6 rounded-lg bg-soft px-3 py-2.5 text-xs text-muted">Next: Riya approves the reels, then Finance releases ₹60,000.</div>
          </div>
        </BlurFade>
      </section>

      <section className="border-t border-line bg-white">
        <div className="mx-auto max-w-6xl px-6 py-20">
          <BlurFade inView><h2 className="max-w-lg text-3xl font-semibold tracking-tight">One spine. Each stage has one next action.</h2></BlurFade>
          <div className="mt-10 grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
            {STEPS.map(([t, d], i) => (
              <BlurFade key={t} inView delay={i * 0.05}>
                <div className="lift h-full bg-white p-6">
                  <p className="text-xs text-faint">0{i + 1}</p>
                  <p className="mt-2 font-medium">{t}</p>
                  <p className="mt-1 text-sm text-muted">{d}</p>
                </div>
              </BlurFade>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
