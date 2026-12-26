import { useEffect, useMemo, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate, Link } from "react-router-dom";
import * as Icons from "lucide-react";
import { FilePlus2, Lock, LogOut, Menu, RefreshCw, ChevronsUpDown, Users } from "lucide-react";
import { useApp, workspaceKey } from "../store.jsx";
import { useAuth } from "../features/account/AuthContext.jsx";
import { demoMode } from "../auth.js";
import { navFor, groupNav, canAny, ORG } from "../lib/perms.js";
import { personaOf } from "../features/account/access.js";
import { ORG as ORGDATA, creatorById } from "../lib/data.js";
import { Avatar, Chip, Select, Toast, SectionLabel, Button } from "./ui.jsx";
import { cn } from "../lib/cn.js";
import { ActingAsBanner } from "../features/creator-team/ManagerView.jsx";
import InviteNotice from "../features/creator-team/InviteNotice.jsx";
import NotificationBell from "../features/company/NotificationBell.jsx";
import { Brandmark } from "./Brandmark.jsx";
import TabStrip from "./tabs/TabStrip.jsx";
import { useNavBadges } from "../features/workspace/useNavBadges.js";
import { useRecents, pushRecent, shortAgo } from "../lib/recents.js";

// The signed-in account's workspaces, from GET /api/v1/account.
export function WorkspaceSwitcher() {
  const { workspace, workspaces, choose } = useApp();
  const nav = useNavigate();
  if (workspaces.length < 2) return null;
  const go = (k) => { const w = workspaces.find((x) => workspaceKey(x) === k); if (!w) return; choose(w); nav(`/${personaOf(w)}/dashboard`); };
  return (
    <label className="block">
      <SectionLabel className="mb-1 block">Workspace</SectionLabel>
      <div className="relative">
        <select value={workspaceKey(workspace)} onChange={(e) => go(e.target.value)} className="h-9 w-full appearance-none rounded-lg border border-line bg-white pl-3 pr-8 text-[13px] outline-none focus:border-accent">
          {workspaces.map((w) => <option key={workspaceKey(w)} value={workspaceKey(w)}>{w.name} · {w.role}{w.branch ? ` (${w.branch})` : ""}</option>)}
        </select>
        <ChevronsUpDown size={14} className="pointer-events-none absolute right-2.5 top-2.5 text-faint" />
      </div>
    </label>
  );
}

// Stable per-workspace gradient for the context card thumbnail.
const GRADIENTS = [
  "from-amber-200 via-rose-200 to-indigo-300",
  "from-sky-200 via-indigo-200 to-fuchsia-300",
  "from-emerald-200 via-teal-200 to-sky-300",
  "from-rose-200 via-orange-200 to-amber-300",
  "from-violet-200 via-purple-200 to-pink-300",
];
const gradientFor = (seed = "") => GRADIENTS[[...seed].reduce((n, c) => n + c.charCodeAt(0), 0) % GRADIENTS.length];

// The workspace context card: what you are acting as, right under the wordmark.
function ContextCard({ kind, name, sub }) {
  return (
    <div className="mx-3 flex items-center gap-3 rounded-xl border border-line bg-card p-2.5">
      <div className="min-w-0 flex-1">
        <SectionLabel className="px-0">{kind}</SectionLabel>
        <p className="truncate text-[13.5px] font-semibold leading-tight">{name}</p>
        {sub && <p className="truncate text-[11.5px] text-muted">{sub}</p>}
      </div>
      <span className={cn("size-10 shrink-0 rounded-lg bg-gradient-to-br", gradientFor(name))} aria-hidden />
    </div>
  );
}

export default function Shell() {
  const { state, session, branchView, setBranchView, reload, status } = useApp();
  const auth = useAuth();
  const navigate = useNavigate();
  const signOut = async () => { await auth.signOut(); navigate("/start"); };
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const nav = navFor(state, session);
  const badges = useNavBadges(session);
  const inbox = /\/inbox(\/|$)/.test(loc.pathname);
  const isAgency = session.persona === "agency";
  const isBrand = session.persona === "brand" || isAgency;
  const p = session.person;

  const scope = session.persona === "creator" ? `creator:${session.creatorId}` : `${session.persona}:${session.orgId}`;
  const recents = useRecents(scope);
  const active = nav.find((n) => (n.end ? loc.pathname === n.to : loc.pathname.startsWith(n.to)));

  // Module-level trail. Part 3 re-pushes with a resolved entity title once a tab has one.
  useEffect(() => {
    if (active && !active.end) pushRecent(scope, { path: loc.pathname, title: active.label, icon: active.icon });
  }, [scope, loc.pathname, active?.label, active?.icon, active?.end]);

  const sections = useMemo(() => groupNav(nav), [nav]);

  // Persona primary action, mirroring the reference's sidebar CTA.
  const cta = isAgency
    ? { label: "New Pitch", to: "/agency/campaigns", allowed: canAny(session, ["org.pitches.list.view"]) }
    : isBrand
      ? { label: "New Brief", to: "/brand/briefs", allowed: canAny(session, [ORG.briefDraft, ORG.briefEdit]) }
      : { label: "Find Work", to: "/creator/find-work", allowed: true };

  const sidebar = (
    <div className="flex h-full flex-col bg-card">
      <Link to="/" className="flex items-center gap-2 px-4 py-4">
        <Brandmark className="flex items-center gap-2" />
      </Link>

      <ContextCard
        kind={isAgency ? "Agency" : isBrand ? "Brand" : "Creator"}
        name={isAgency ? session.workspace?.name : isBrand ? ORGDATA.name : creatorById(session.creatorId).name}
        sub={isBrand && p.branch ? `${p.branch} branch` : p.roleLabel || p.role}
      />

      {cta.allowed && (
        <div className="px-3 pb-1 pt-3">
          <Button className="w-full" onClick={() => { setOpen(false); navigate(cta.to); }}>
            <FilePlus2 size={15} strokeWidth={1.8} />{cta.label}
          </Button>
        </div>
      )}

      <nav className="flex-1 overflow-y-auto px-3 pt-2">
        {sections.map((sec) => (
          <div key={sec.name || "main"} className={cn(sec.name && "mt-5")}>
            {sec.name && <SectionLabel className="mb-1.5">{sec.name}</SectionLabel>}
            <div className="space-y-0.5">
              {sec.items.map((n) => {
                const Icon = Icons[n.icon];
                const count = n.badge ? badges[n.badge] : undefined;
                return (
                  <NavLink key={n.to} to={n.to} end={n.end} onClick={() => setOpen(false)}
                    className={({ isActive }) => cn("press flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13.5px] transition-colors", isActive ? "bg-soft font-medium text-ink" : "text-muted hover:bg-soft hover:text-ink", n.state === "locked" && "opacity-70")}>
                    <Icon size={16} strokeWidth={1.8} />
                    <span className="flex-1 truncate">{n.label}</span>
                    {count ? <span className="text-xs font-medium text-muted">{count > 99 ? "99+" : count}</span> : null}
                    {n.state === "locked" && <Lock size={12} />}
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}

        {recents.length > 0 && (
          <div className="mt-5">
            <SectionLabel className="mb-1.5">Recent</SectionLabel>
            <div className="space-y-0.5">
              {recents.map((r) => {
                const Icon = Icons[r.icon] || Icons.File;
                return (
                  <Link key={r.path} to={r.path} onClick={() => setOpen(false)}
                    className="press flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13.5px] text-muted transition-colors hover:bg-soft hover:text-ink">
                    <Icon size={16} strokeWidth={1.8} />
                    <span className="flex-1 truncate">{r.title}</span>
                    <span className="shrink-0 text-[11px] text-faint">{shortAgo(r.at)}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        )}
      </nav>

      <div className="space-y-3 border-t border-line p-4">
        <WorkspaceSwitcher />
        {demoMode && <Link to="/start" className="flex items-center gap-1.5 px-1 text-xs text-accent"><Users size={12} />Switch demo persona</Link>}
        <div className="flex items-center gap-2">
          <Avatar name={p.name} size={28} />
          <div className="min-w-0 flex-1">
            <p className="truncate text-[13px] font-medium">{p.name}</p>
            <p className="truncate text-xs text-muted">{isBrand ? p.roleLabel || p.role : session.isManager ? `Manager · ${session.workspace?.role || ""}` : "Creator"}</p>
          </div>
          <button title="Reload from the server" onClick={reload} className="rounded-md p-1.5 text-faint hover:bg-soft hover:text-ink"><RefreshCw size={14} className={status === "refreshing" ? "animate-spin" : ""} /></button>
          <button title="Sign out" onClick={signOut} className="rounded-md p-1.5 text-faint hover:bg-soft hover:text-ink"><LogOut size={14} /></button>
        </div>
      </div>
    </div>
  );

  // Part 2 renders the strip with the current page as a single pinned tab.
  // Part 3 replaces these props with the real multi-tab engine.
  const stripTabs = active ? [{ id: "home", title: active.label, icon: active.icon, closable: false }] : [];

  return (
    <div className="flex h-full bg-bg">
      <aside className="hidden w-60 shrink-0 border-r border-line md:block">{sidebar}</aside>
      {open && <div className="fixed inset-0 z-40 bg-black/30 md:hidden" onClick={() => setOpen(false)}><aside className="h-full w-64" onClick={(e) => e.stopPropagation()}>{sidebar}</aside></div>}
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-1 border-b border-line bg-bg pr-3 md:pr-0">
          <button className="ml-2 rounded-md p-1.5 hover:bg-soft md:hidden" onClick={() => setOpen(true)}><Menu size={18} /></button>
          <div className="min-w-0 flex-1 [&>div]:border-b-0">
            <TabStrip tabs={stripTabs} activeId="home" canBack={false} canAdd={false} onHome={() => navigate(`/${session.persona}/dashboard`)} />
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {session.persona === "brand" && p.scope === "org" && !loc.pathname.startsWith("/brand/discover") && (
              <Select value={branchView} onChange={(e) => setBranchView(e.target.value)} className="h-8 w-40 text-[13px]">
                <option>All branches</option>
                {ORGDATA.branches.map((b) => <option key={b}>{b}</option>)}
              </Select>
            )}
            {session.persona === "brand" && p.scope === "branch" && <Chip>Branch: {p.branch}</Chip>}
            {isBrand && session.orgId && <NotificationBell orgId={session.orgId} />}
          </div>
        </div>
        <InviteNotice />
        {session.isManager && <ActingAsBanner />}
        <main className={cn("min-h-0 flex-1", inbox ? "overflow-hidden" : "overflow-y-auto")}>
          {inbox ? <div className="h-full"><Outlet /></div> : <div className="mx-auto w-full max-w-6xl px-6 py-8"><Outlet /></div>}
        </main>
      </div>
      <Toast toast={state.toast} />
    </div>
  );
}
