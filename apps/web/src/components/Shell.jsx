import { useEffect, useMemo, useRef, useState } from "react";
import PinnedBlur from "./PinnedBlur.jsx";
import { NavLink, Outlet, useLocation, useNavigate, Link } from "react-router-dom";
import { motion } from "motion/react";
import * as Icons from "lucide-react";
import { ArrowUpRight, Award, ChevronDown, FilePlus2, Lock, LogOut, Menu, PanelLeftClose, PanelLeftOpen, RefreshCw } from "lucide-react";
import { useApp } from "../store.jsx";
import { useAuth } from "../features/account/AuthContext.jsx";
import { navFor, groupNav, canAny, ORG } from "../lib/perms.js";
import { ORG as ORGDATA, creatorById } from "../lib/data.js";
import { Avatar, Toast, Button, Modal, Select } from "./ui.jsx";
import { cn } from "../lib/cn.js";
import { ActingAsBanner } from "../features/creator-team/ManagerView.jsx";
import InviteNotice from "../features/creator-team/InviteNotice.jsx";
import NotificationBell from "../features/company/NotificationBell.jsx";
import { Brandmark, BrandGlyph } from "./Brandmark.jsx";
import { ShellTitleContext, ShellHeading } from "./ShellTitle.jsx";
import { useNavBadges } from "../features/workspace/useNavBadges.js";

// The workspace context card: what you are acting as, right under the wordmark.
function ContextCard({ kind, name, sub }) {
  return (
    <div className="flex items-center justify-between gap-gutter-sm rounded-xl border border-card-border bg-surface-container-lowest p-gutter-md">
      <div className="min-w-0">
        <p className="type-label-sm uppercase text-on-surface-variant">{kind}</p>
        <p className="type-title-md truncate text-on-surface">{name}</p>
        {sub && <p className="type-body-sm truncate text-on-surface-variant">{sub}</p>}
      </div>
      <span className="size-10 shrink-0 rounded-lg border border-card-border bg-gradient-to-br from-periwinkle-container via-info-container to-unread-container" aria-hidden />
    </div>
  );
}

// Upgrade card from the reference sidebar. There is no billing yet, so the
// button explains that instead of pretending to start a checkout.
function ProCard() {
  const [open, setOpen] = useState(false);
  const button = useRef(null);
  // One orbit of the ring shortly after load, then once a minute, to draw the eye.
  useEffect(() => {
    let done;
    const attract = () => {
      const el = button.current;
      if (!el || el.matches(":hover")) return;
      el.classList.add("is-attracting");
      done = setTimeout(() => el.classList.remove("is-attracting"), 2000);
    };
    const first = setTimeout(attract, 2200);
    const every = setInterval(attract, 60000);
    return () => { clearTimeout(first); clearTimeout(done); clearInterval(every); };
  }, []);
  return (
    <>
      <button ref={button} type="button" onClick={() => setOpen(true)} aria-haspopup="dialog"
        className="orbit-shell mb-1 flex w-full text-left focus-visible:outline-none">
        <span className="orbit-inner flex w-full items-center justify-between gap-1.5 py-2.5 pl-2 pr-2.5">
          <span className="flex min-w-0 items-center gap-2">
            <span className="orbit-badge grid size-9 shrink-0 place-items-center rounded-full" aria-hidden><Award size={20} strokeWidth={1.8} /></span>
            <span className="min-w-0">
              <span className="type-title-md block whitespace-nowrap text-on-surface">Collabonet Pro</span>
              <span className="type-body-sm block truncate text-on-surface-variant">Upgrade plan</span>
            </span>
          </span>
          <span className="orbit-pill type-label-sm shrink-0 rounded-full px-1.5 py-0.5">PRO</span>
        </span>
      </button>
      <Modal open={open} onClose={() => setOpen(false)} title="Collabonet Pro" footer={<Button variant="secondary" onClick={() => setOpen(false)}>Close</Button>}>
        <p className="text-sm text-muted">Paid plans are not available yet. Everything in your workspace stays free until they launch.</p>
      </Modal>
    </>
  );
}

// Scrollable middle of the sidebar. When more items sit below the fold, a soft
// blurred fade marks the bottom edge; it disappears once you reach the end.
function ScrollFade({ children }) {
  const ref = useRef(null);
  const [more, setMore] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const check = () => setMore(el.scrollHeight - el.scrollTop - el.clientHeight > 2);
    check();
    el.addEventListener("scroll", check, { passive: true });
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(check);
    ro?.observe(el);
    if (el.firstElementChild) ro?.observe(el.firstElementChild);
    return () => { el.removeEventListener("scroll", check); ro?.disconnect(); };
  }, []);
  return (
    <div className="relative -mx-gutter-xs min-h-0 flex-1">
      <motion.div layoutScroll ref={ref} data-scroll-blur="off" className="h-full overflow-y-auto overscroll-contain px-gutter-xs [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">{children}</motion.div>
      <div aria-hidden className={cn(
        "pointer-events-none absolute inset-x-0 bottom-0 h-14 bg-gradient-to-t from-shell-canvas via-shell-canvas/60 to-transparent backdrop-blur-[3px] [mask-image:linear-gradient(to_top,black_35%,transparent)] transition-opacity duration-surface-enter ease-surface-enter",
        more ? "opacity-100" : "opacity-0",
      )} />
    </div>
  );
}

const navItemCls = (isActive) => cn(
  "nav-item relative isolate flex items-center gap-gutter-md rounded-lg px-gutter-md py-2 transition-colors duration-state-change ease-state-change",
  // The active fill is a separate element so it can slide between items.
  isActive ? "text-on-periwinkle-container" : "text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface",
);

export default function Shell() {
  const { state, session, branchView, setBranchView, reload, status } = useApp();
  const auth = useAuth();
  const navigate = useNavigate();
  const signOut = async () => { await auth.signOut(); navigate("/start"); };
  const [open, setOpen] = useState(false);
  const [titleSlot, setTitleSlot] = useState(null);
  // Desktop sidebar can collapse to an icon rail; the choice is remembered on this device.
  const [collapsed, setCollapsed] = useState(() => { try { return localStorage.getItem("collabonet-sidebar-collapsed") === "1"; } catch { return false; } });
  const toggleCollapsed = () => setCollapsed((c) => { try { localStorage.setItem("collabonet-sidebar-collapsed", c ? "0" : "1"); } catch { /* private mode */ } return !c; });
  const loc = useLocation();
  const nav = navFor(state, session);
  const badges = useNavBadges(session);
  const inbox = /\/inbox(\/|$)/.test(loc.pathname);
  // Find Work opens details under its own path; keep it mounted so filters and scroll survive.
  const pageKey = loc.pathname.startsWith("/creator/find-work") ? "/creator/find-work" : loc.pathname;
  const isAgency = session.persona === "agency";
  const isBrand = session.persona === "brand" || isAgency;
  const p = session.person;
  const active = nav.find((n) => (n.end ? loc.pathname === n.to : loc.pathname.startsWith(n.to)));
  const title = active?.label;

  const sections = useMemo(() => groupNav(nav), [nav]);

  // Persona primary action, mirroring the reference's sidebar CTA.
  const cta = isAgency
    ? { label: "New Pitch", to: "/agency/campaigns", allowed: canAny(session, ["org.pitches.list.view"]) }
    : isBrand
      ? { label: "New Brief", to: "/brand/briefs", allowed: canAny(session, [ORG.briefDraft, ORG.briefEdit]) }
      : { label: "Find Work", to: "/creator/find-work", allowed: true };

  const renderSidebar = (mini, drawer) => (
    <div className={cn("flex h-full flex-col gap-gutter-lg px-gutter-xs py-gutter-xs", mini && "items-center")}>
      <div className={cn("flex shrink-0 flex-col gap-gutter-lg", mini && "items-center")}>
        <div className={cn("flex items-center justify-between gap-gutter-sm px-gutter-xs pt-gutter-xs", mini && "flex-col px-0")}>
          <Link to="/" className="block min-w-0" aria-label="Collabonet home">
            {mini ? <BrandGlyph size={28} /> : <Brandmark className="flex items-center gap-2" />}
          </Link>
          {!drawer && (
            <button type="button" onClick={toggleCollapsed} aria-expanded={!mini} aria-label={mini ? "Expand sidebar" : "Collapse sidebar"} title={mini ? "Expand sidebar" : "Collapse sidebar"}
              className="grid size-7 shrink-0 place-items-center rounded-lg border border-card-border bg-surface-container-lowest text-on-surface-variant transition-colors duration-state-change hover:bg-surface-container-low hover:text-on-surface">
              {mini ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}
            </button>
          )}
        </div>

        {!mini && <ContextCard
          kind={isAgency ? "Agency" : isBrand ? "Brand" : "Creator"}
          name={isAgency ? session.workspace?.name : isBrand ? ORGDATA.name : creatorById(session.creatorId).name}
          sub={isBrand && p.branch ? `${p.branch} branch` : p.roleLabel || p.role}
        />}

        {cta.allowed && (
          <button type="button" onClick={() => { setOpen(false); navigate(cta.to); }} title={mini ? cta.label : undefined} aria-label={mini ? cta.label : undefined}
            className={cn("press shine type-label-lg inline-flex items-center justify-center gap-gutter-sm rounded-lg bg-primary text-on-primary transition-colors duration-state-change ease-state-change hover:bg-primary-container", mini ? "size-11" : "w-full px-gutter-lg py-2.5")}>
            <FilePlus2 size={17} strokeWidth={1.8} />{!mini && cta.label}
          </button>
        )}
      </div>

      <ScrollFade>
        <nav aria-label="Primary" className={cn("flex flex-col gap-gutter-lg pb-gutter-md", mini && "items-center")}>
          {sections.map((sec) => (
            <div key={sec.name || "main"} className="flex flex-col gap-gutter-xs">
              {sec.name && !mini && <p className="type-label-sm px-gutter-md uppercase text-on-surface-variant">{sec.name}</p>}
              {sec.items.map((n) => {
                const Icon = Icons[n.icon] || Icons.Circle;
                const count = n.badge ? badges[n.badge] : undefined;
                return (
                  <NavLink key={n.to} to={n.to} end={n.end} onClick={() => setOpen(false)} title={mini ? n.label : undefined} aria-label={mini ? n.label : undefined}
                    className={({ isActive }) => cn(navItemCls(isActive), mini && "justify-center px-0 size-11", n.state === "locked" && "opacity-70")}>
                    {({ isActive }) => <>
                    {isActive && <motion.span aria-hidden layoutId={drawer ? "nav-pill-drawer" : "nav-pill"} transition={{ type: "spring", stiffness: 380, damping: 28 }} className="absolute inset-0 -z-10 rounded-lg bg-periwinkle-container" />}
                    <Icon size={18} strokeWidth={1.8} aria-hidden className={isActive ? "nav-active-icon" : undefined} />
                    {mini ? (count ? <span className="absolute right-1.5 top-1.5 size-2 rounded-full bg-primary" aria-hidden /> : null) : <>
                    <span className={cn("type-label-lg flex-1 truncate", isActive && "nav-active-label")}>{n.label}</span>
                    {count ? <span className="type-label-sm inline-flex items-center justify-center rounded-full bg-surface-container px-2 py-0.5 tabular-nums text-on-surface-variant">{count > 99 ? "99+" : count}</span> : null}
                    {n.state === "locked" && <Lock size={12} />}
                    </>}
                    </>}
                  </NavLink>
                );
              })}
            </div>
          ))}

        </nav>
      </ScrollFade>

      <div className={cn("flex shrink-0 flex-col gap-gutter-lg", mini && "items-center")}>
        {!mini && <ProCard />}
        <div className={cn("flex flex-col gap-gutter-md border-t border-card-border pt-gutter-md", mini && "items-center")}>
          {mini ? <>
            <Link to={`/${session.persona}/account`} onClick={() => setOpen(false)} title="My profile" aria-label="My profile" className="rounded-full transition-shadow hover:ring-2 hover:ring-primary/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"><Avatar name={p.name} size={36} /></Link>
            <button type="button" title="Sign out" aria-label="Sign out" onClick={signOut} className="grid size-7 place-items-center rounded-full text-on-surface-variant hover:bg-red-50 hover:text-red-600 focus-visible:bg-red-50 focus-visible:text-red-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"><LogOut size={15} /></button>
          </> : <>
          <div className="flex items-center justify-between gap-gutter-sm px-gutter-xs">
            <Link to={`/${session.persona}/account`} onClick={() => setOpen(false)} title="My profile and settings" className="press -m-1 flex min-w-0 flex-1 cursor-pointer items-center gap-gutter-sm rounded-xl p-1 transition-colors duration-state-change hover:bg-surface-container focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
              <Avatar name={p.name} size={36} />
              <div className="min-w-0">
                <p className="type-title-md truncate text-on-surface">{p.name}</p>
                <p className="type-body-sm truncate text-on-surface-variant">{isBrand ? p.roleLabel || p.role : session.isManager ? `Manager · ${session.workspace?.role || ""}` : "Creator"}</p>
              </div>
            </Link>
            <div className="flex shrink-0 items-center gap-gutter-xs">
              <button type="button" title="Reload from the server" aria-label="Reload from the server" onClick={reload} className="grid size-7 place-items-center rounded-full text-on-surface-variant hover:bg-blue-50 hover:text-blue-600 focus-visible:bg-blue-50 focus-visible:text-blue-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"><RefreshCw size={15} className={status === "refreshing" ? "animate-spin" : ""} /></button>
              <button type="button" title="Sign out" aria-label="Sign out" onClick={signOut} className="grid size-7 place-items-center rounded-full text-on-surface-variant hover:bg-red-50 hover:text-red-600 focus-visible:bg-red-50 focus-visible:text-red-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"><LogOut size={15} /></button>
            </div>
          </div>
          </>}
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex h-full gap-gutter-xl bg-shell-canvas p-gutter-sm md:p-gutter-lg lg:pb-gutter-2xl lg:pl-gutter-lg lg:pr-gutter-2xl lg:pt-gutter-md">
      <aside className={cn("hidden shrink-0 overflow-clip [overflow-clip-margin:18px] transition-[width] duration-surface-enter ease-surface-enter md:block", collapsed ? "w-[76px]" : "w-[244px]")}>{renderSidebar(collapsed, false)}</aside>
      {open && (
        <div className="fade-in fixed inset-0 z-40 bg-scrim/30 md:hidden" onClick={() => setOpen(false)}>
          <aside className="drawer-in h-full w-[268px] overflow-hidden bg-shell-canvas p-gutter-md" onClick={(e) => e.stopPropagation()}>{renderSidebar(false, true)}</aside>
        </div>
      )}
      <main className="flex min-w-0 flex-1 flex-col overflow-hidden rounded-2xl border border-card-border bg-surface shadow-[0_6px_28px_rgba(17,19,21,0.05)]">
        <header className="flex shrink-0 flex-wrap items-center justify-between gap-gutter-md px-gutter-xl pb-gutter-sm pt-gutter-md lg:px-gutter-2xl">
          <div className="flex min-w-0 flex-1 items-center gap-gutter-sm">
            <button type="button" aria-label="Open menu" className="grid size-9 shrink-0 place-items-center rounded-full border border-card-border bg-surface-container-lowest md:hidden" onClick={() => setOpen(true)}><Menu size={18} /></button>
            <div className="shell-title min-w-0 flex-1">
              <div ref={setTitleSlot} className="shell-title-slot min-w-0" />
              <div className="shell-title-default">{title && <ShellHeading>{title}</ShellHeading>}</div>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-gutter-sm">
            {session.persona === "brand" && p.scope === "org" && !/^\/brand\/(discover|dashboard)/.test(loc.pathname) && (
              <div className="relative">
                <Select aria-label="Branch view" value={branchView} onChange={(e) => setBranchView(e.target.value)}
                  className="type-label-md h-8 appearance-none rounded-full border border-card-border bg-surface-container-lowest pl-gutter-md pr-8 text-on-surface outline-none transition-colors duration-state-change hover:bg-surface-container-low focus:border-primary">
                  <option>All branches</option>
                  {ORGDATA.branches.map((b) => <option key={b}>{b}</option>)}
                </Select>
                <ChevronDown size={14} className="pointer-events-none absolute right-2.5 top-[9px] text-on-surface-variant" />
              </div>
            )}
            {session.persona === "brand" && p.scope === "branch" && !loc.pathname.startsWith("/brand/discover") && (
              <span className="type-label-md rounded-full border border-card-border bg-surface-container-lowest px-gutter-md py-1.5 text-on-surface">Branch: {p.branch}</span>
            )}
            {isBrand
              ? session.orgId && <NotificationBell base={`/organizations/${session.orgId}`} />
              : session.creatorId && <NotificationBell key={session.creatorId} base={`/creators/${session.creatorId}`} />}
          </div>
        </header>
        <InviteNotice />
        {session.isManager && <ActingAsBanner />}
        <ShellTitleContext.Provider value={titleSlot}>
          <div className={cn("min-h-0 flex-1", inbox ? "overflow-hidden" : "overflow-y-auto")}>
            {!inbox && <div className="sticky top-0 z-10 h-0"><PinnedBlur side="top" height={28} /></div>}
            {inbox
              ? <div className="h-full px-gutter-xl pb-gutter-xl pt-gutter-sm lg:px-gutter-2xl"><Outlet /></div>
              : <div key={pageKey} className="page-enter mx-auto w-full max-w-[1360px] px-gutter-xl pb-gutter-xl pt-gutter-sm lg:px-gutter-2xl"><Outlet /></div>}
          </div>
        </ShellTitleContext.Provider>
      </main>
      <Toast toast={state.toast} />
    </div>
  );
}
