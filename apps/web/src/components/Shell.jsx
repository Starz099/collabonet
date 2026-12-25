import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate, Link } from "react-router-dom";
import * as Icons from "lucide-react";
import { Lock, LogOut, Menu, RotateCcw, ChevronsUpDown } from "lucide-react";
import { useApp } from "../store.jsx";
import {demoMode} from "../auth.js";
import { navFor } from "../lib/perms.js";
import { MANAGER_PEOPLE, ORG, PEOPLE_LIST, ROLE_LABEL, creatorById, CREATOR_ME } from "../lib/data.js";
import { Avatar, Chip, Select, Toast } from "./ui.jsx";
import { cn } from "../lib/cn.js";

const homeFor = (k) => (k === "creator" || k.startsWith("manager") ? "/creator/dashboard" : "/brand/dashboard");

export function RoleSwitcher() {
  const { session, signIn } = useApp();
  const nav = useNavigate();
  const go = (key) => { signIn(key); nav(homeFor(key)); };
  return (
    <label className="block">
      <span className="mb-1 block px-1 text-[11px] font-medium uppercase tracking-wide text-faint">View as</span>
      <div className="relative">
        <select value={session.key} onChange={(e) => go(e.target.value)} className="h-9 w-full appearance-none rounded-lg border border-line bg-white pl-3 pr-8 text-[13px] outline-none focus:border-accent">
          <optgroup label="Brand: Lumen Beverages">
            {PEOPLE_LIST.map((p) => <option key={p.key} value={p.key}>{p.name}, {ROLE_LABEL[p.role]}{p.scope === "branch" ? ` (${p.branch})` : ""}</option>)}
          </optgroup>
          <optgroup label="Creator: Zoya Mehta">
            <option value="creator">Zoya Mehta, Creator</option>
            {Object.values(MANAGER_PEOPLE).map((m) => <option key={m.key} value={m.key}>{m.name}, Manager ({m.preset})</option>)}
          </optgroup>
        </select>
        <ChevronsUpDown size={14} className="pointer-events-none absolute right-2.5 top-2.5 text-faint" />
      </div>
    </label>
  );
}

export default function Shell() {
  const { state, session, signOut, reset, branchView, setBranchView, actor } = useApp();
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const nav = navFor(state, session).filter(n=>!demoMode||n.label!=="Inbox");
  const inbox = /\/inbox(\/|$)/.test(loc.pathname);
  const isBrand = session.persona === "brand";
  const p = session.person;
  const title = nav.find((n) => (n.end ? loc.pathname === n.to : loc.pathname.startsWith(n.to)))?.label;

  const sidebar = (
    <div className="flex h-full flex-col">
      <Link to="/" className="flex items-center gap-2 px-5 py-5">
        <span className="grid size-7 place-items-center rounded-lg bg-ink text-[13px] font-semibold text-white">C</span>
        <span className="text-[15px] font-semibold tracking-tight">CollaboNet</span>
      </Link>
      <div className="px-4 pb-3">
        <p className="mb-1 px-1 text-[11px] font-medium uppercase tracking-wide text-faint">{isBrand ? "Brand" : "Creator"}</p>
        <p className="px-1 text-sm font-medium">{isBrand ? ORG.name : creatorById(CREATOR_ME).name}</p>
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3">
        {nav.map((n) => {
          const Icon = Icons[n.icon];
          return (
            <NavLink key={n.to} to={n.to} end={n.end} onClick={() => setOpen(false)}
              className={({ isActive }) => cn("press flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13.5px] transition-colors", isActive ? "bg-soft font-medium text-ink" : "text-muted hover:bg-soft hover:text-ink", n.state === "locked" && "opacity-70")}>
              <Icon size={16} strokeWidth={1.8} />
              <span className="flex-1">{n.label}</span>
              {n.state === "locked" && <Lock size={12} />}
            </NavLink>
          );
        })}
      </nav>
      <div className="space-y-3 border-t border-line p-4">
        <RoleSwitcher />
        <div className="flex items-center gap-2">
          <Avatar name={p.name} size={28} />
          <div className="min-w-0 flex-1">
            <p className="truncate text-[13px] font-medium">{p.name}</p>
            <p className="truncate text-xs text-muted">{isBrand ? ROLE_LABEL[p.role] : session.isManager ? "Manager" : "Creator"}</p>
          </div>
          <button title="Reset demo data" onClick={reset} className="rounded-md p-1.5 text-faint hover:bg-soft hover:text-ink"><RotateCcw size={14} /></button>
          <button title="Leave" onClick={signOut} className="rounded-md p-1.5 text-faint hover:bg-soft hover:text-ink"><LogOut size={14} /></button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex h-full bg-bg">
      <aside className="hidden w-60 shrink-0 border-r border-line bg-white md:block">{sidebar}</aside>
      {open && <div className="fixed inset-0 z-40 bg-black/30 md:hidden" onClick={() => setOpen(false)}><aside className="h-full w-64 bg-white" onClick={(e) => e.stopPropagation()}>{sidebar}</aside></div>}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-line bg-white px-5">
          <button className="rounded-md p-1.5 hover:bg-soft md:hidden" onClick={() => setOpen(true)}><Menu size={18} /></button>
          <span className="text-sm font-medium">{title}</span>
          <div className="ml-auto flex items-center gap-3">
            {isBrand && p.scope === "org" && !loc.pathname.startsWith("/brand/discover") && (
              <Select value={branchView} onChange={(e) => setBranchView(e.target.value)} className="h-8 w-40 text-[13px]">
                <option>All branches</option>
                {ORG.branches.map((b) => <option key={b}>{b}</option>)}
              </Select>
            )}
            {isBrand && p.scope === "branch" && <Chip>Branch: {p.branch}</Chip>}
          </div>
        </header>
        {session.isManager && (
          <div className="flex items-center gap-2 border-b border-amber-200 bg-amber-50 px-5 py-2 text-[13px] text-warn">
            <Icons.UserCog size={14} />
            <span>Acting as <b>{creatorById(CREATOR_ME).name}</b>. You are {actor.name}, {actor.roleLabel}. Every action is labeled "by Manager, on behalf of Creator". Items outside your scope show as locked.</span>
          </div>
        )}
        <main className={cn("min-h-0 flex-1", inbox ? "overflow-hidden" : "overflow-y-auto")}>
          {inbox ? <div className="h-full"><Outlet /></div> : <div className="mx-auto w-full max-w-6xl px-6 py-8"><Outlet /></div>}
        </main>
      </div>
      <Toast toast={state.toast} />
    </div>
  );
}
