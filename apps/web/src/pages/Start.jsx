import { Suspense, lazy } from "react";
import { useNavigate, Link } from "react-router-dom";
import { MANAGER_PEOPLE, PEOPLE_LIST, ROLE_LABEL } from "../lib/data.js";
import { PRESET_INFO } from "../lib/perms.js";
import { BlurFade } from "../components/magicui/blur-fade.jsx";
import { Card } from "../components/ui.jsx";
import { useApp } from "../store.jsx";

const AuthPanel = lazy(() => import("../AuthPanel.jsx"));

const BLURB = {
  owner: "Billing, verification, appoints Brand Managers. Holds every flag.",
  brand_manager: "Runs the brand across branches. Limits, budgets, reassignment.",
  branch_manager: "Runs Mumbai: its team, briefs, events and deals.",
  marketing: "Mumbai. Discovers creators, drafts briefs, invites, chats.",
  marketing_delhi: "Delhi. Same role, a different branch. Try the outreach lock.",
  finance: "Places protected holds, second-approves releases.",
  viewer: "Read-only access for legal, audit or leadership.",
};

export default function Start() {
  const { signIn } = useApp();
  const nav = useNavigate();
  const go = (key, to) => { signIn(key); nav(to); };
  return (
    <div className="min-h-full bg-bg px-6 py-10">
      <div className="mx-auto max-w-5xl">
        <Link to="/" className="mb-8 flex items-center gap-2 text-[15px] font-semibold tracking-tight">
          <span className="grid size-7 place-items-center rounded-lg bg-ink text-[13px] text-white">C</span>CollaboNet
        </Link>
        <BlurFade><h1 className="text-3xl font-semibold tracking-tight">Pick who you are</h1></BlurFade>
        <BlurFade delay={0.05}><p className="mt-2 max-w-xl text-sm text-muted">The demo runs on sample data in your browser. Switch roles at any time from the sidebar to see both sides of the same deal.</p></BlurFade>

        <h2 className="mt-10 mb-3 text-xs font-medium uppercase tracking-wide text-faint">Brand: Lumen Beverages</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {PEOPLE_LIST.map((p, i) => (
            <BlurFade key={p.key} delay={0.04 * i}>
              <button onClick={() => go(p.key, "/brand")} className="lift press w-full text-left">
                <Card className="h-full p-4">
                  <p className="font-medium">{p.name}</p>
                  <p className="text-xs text-accent">{ROLE_LABEL[p.role]}{p.scope === "branch" ? `, ${p.branch}` : ""}</p>
                  <p className="mt-2 text-sm text-muted">{BLURB[p.key]}</p>
                </Card>
              </button>
            </BlurFade>
          ))}
        </div>

        <h2 className="mt-10 mb-3 text-xs font-medium uppercase tracking-wide text-faint">Creator: Zoya Mehta</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <button onClick={() => go("creator", "/creator")} className="lift press text-left">
            <Card className="h-full p-4"><p className="font-medium">Zoya Mehta</p><p className="text-xs text-accent">Creator (owner)</p><p className="mt-2 text-sm text-muted">Identity, audience and money. The only role that changes payout or security.</p></Card>
          </button>
          {Object.values(MANAGER_PEOPLE).map((m) => (
            <button key={m.key} onClick={() => go(m.key, "/creator")} className="lift press text-left">
              <Card className="h-full p-4"><p className="font-medium">{m.name}</p><p className="text-xs text-accent">Manager: {PRESET_INFO[m.preset].label}</p><p className="mt-2 text-sm text-muted">{PRESET_INFO[m.preset].does}</p></Card>
            </button>
          ))}
        </div>

        {import.meta.env.VITE_NEON_AUTH_URL && (
          <details className="mt-10 rounded-xl border border-line bg-white px-5 py-3">
            <summary className="cursor-pointer text-sm font-medium">Use a real account instead</summary>
            <Suspense fallback={<p className="p-3 text-sm text-muted">Loading...</p>}><AuthPanel /></Suspense>
            <Link to="/messages" className="mt-4 inline-block rounded-lg bg-ink px-4 py-2 text-sm text-white">Open real inbox</Link>
          </details>
        )}
      </div>
    </div>
  );
}
