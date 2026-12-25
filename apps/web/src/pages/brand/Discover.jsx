import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BookmarkPlus, Lock, Search, Sparkles, X } from "lucide-react";
import { useApp } from "../../store.jsx";
import { CREATORS, ORG, TODAY } from "../../lib/data.js";
import { canSendOutreach, outreachChip } from "../../lib/outreach.js";
import { brandMay, canAny } from "../../lib/perms.js";
import { brandScope } from "../../lib/scope.js";
import {
  FILTER_BY_ID, SORTS, biggestBlocker, campaignFilters, campaignOf, daysSince, emptyAdv, evalAdv, exposed, advCount, filterLabel,
  fitChecklist, isEmptyValue, parseQuery, profileOf, runSearch, sortItems, stateGroup,
} from "../../lib/discover.js";
import { Button, Chip, Input, Modal, PageHeader, Select } from "../../components/ui.jsx";
import { BlockedActions, InviteModal } from "../../components/InviteFlow.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";
import { FilterEditor, Popover } from "../../components/discover/FilterControls.jsx";
import FiltersPanel from "../../components/discover/FiltersPanel.jsx";
import CreatorCard from "../../components/discover/CreatorCard.jsx";
import MediaKitDrawer from "../../components/discover/MediaKitDrawer.jsx";
import ReviewInvites from "../../components/discover/ReviewInvites.jsx";
import CompareModal from "../../components/discover/CompareModal.jsx";
import { ListsModal, SaveToList, SavedSearchMenu } from "../../components/discover/SavedMenus.jsx";
import { ErrorBoundary, InsufficientData, NoMatch, PresetBanner, SkeletonCards } from "../../components/discover/States.jsx";
import { canSeeShared, uid, useLocal } from "../../components/discover/storage.js";
import { cn } from "../../lib/cn.js";

const PAGE = 12;
const MAX_PAGES = 5; // page depth is capped so deep paging cannot be used to enumerate the creator base
const QUICK = ["genre", "platform", "location", "audSize", "availability", "relationship"];
const TABS = [["recommended", "Recommended"], ["available", "Available"], ["new", "New"], ["saved", "Saved"], ["worked", "Worked with"]];

// Remount per person so each person gets their own saved searches, lists and history.
export default function Discover() {
  const { session } = useApp();
  return <DiscoverPage key={session.key} />;
}

function DiscoverPage() {
  const { state, session, act, setBranchView } = useApp();
  const p = session.person;
  const canInvite = brandMay(p, "claimInvite");
  const canList = canAny(p, ["org.discover.shortlists.create"]);
  const canRates = canAny(p, ["org.discover.mediakit.view_rates"]);
  const canExport = canAny(p, ["org.discover.list.export"]);

  // ---- search state ----
  const [campaignKey, setCampaignKey] = useState("");
  const [text, setText] = useState("");
  const [smart, setSmart] = useState(false);
  const [nl, setNl] = useState(null);
  const [filters, setFilters] = useState([]);
  const [strict, setStrict] = useState(true);
  const [excludes, setExcludes] = useState([]);
  const [adv, setAdv] = useState(emptyAdv());
  const [tab, setTab] = useState("recommended");
  const [sort, setSort] = useState("");
  const [hideUnavail, setHideUnavail] = useState(false);
  const [view, setView] = useState("grid");
  const [page, setPage] = useState(1);
  // ---- ui state ----
  const [panel, setPanel] = useState(false);
  const [kitId, setKitId] = useState(null);
  const [inviteId, setInviteId] = useState(null);
  const [picked, setPicked] = useState([]);
  const [review, setReview] = useState([]);
  const [compare, setCompare] = useState(false);
  const [listsOpen, setListsOpen] = useState(false);
  const [blocked, setBlocked] = useState(null);
  const [notice, setNotice] = useState("");
  const [throttled, setThrottled] = useState(false);
  const [loading, setLoading] = useState(true);
  const [retry, setRetry] = useState(0);
  // ---- saved things, per browser ----
  const [searches, setSearches] = useLocal("collabonet-discover-searches", []);
  const [allLists, setAllLists] = useLocal("collabonet-discover-lists", []);
  const [history, setHistory] = useLocal(`collabonet-discover-history-${p.id}`, []);
  const [presetsOff, setPresetsOff] = useLocal("collabonet-discover-presets-off", false);

  useEffect(() => { setLoading(true); const t = setTimeout(() => setLoading(false), 450); return () => clearTimeout(t); }, [retry]);

  // ---- scope: briefs and events of the member's branch (org roles see all, or the branch they pick) ----
  const sc = brandScope(state, session);
  const campaignOptions = [
    ...sc.briefs.filter((b) => b.status === "open").map((b) => ({ key: `brief:${b.id}`, label: `${b.title} · ${b.branch} brief`, group: "Briefs" })),
    ...sc.events.filter((e) => ["published", "full"].includes(e.status)).map((e) => ({ key: `event:${e.id}`, label: `${e.title} · ${e.branch} event`, group: "Events" })),
  ];
  const campaign = campaignOptions.some((o) => o.key === campaignKey) ? campaignOf(state, campaignKey) : null;
  const scopeLabel = session.branch && session.branch !== "All branches" ? `${session.branch} branch` : "All branches";

  const chips = useMemo(() => Object.fromEntries(CREATORS.map((c) => [c.id, outreachChip(state, c.id, p)])), [state, p]);
  const chipOf = useCallback((id) => chips[id], [chips]);
  const lists = useMemo(() => allLists.filter((l) => canSeeShared(l, p)), [allLists, p]);
  const saved = useMemo(() => new Set(lists.flatMap((l) => l.ids)), [lists]);
  const mySaved = useMemo(() => new Set(lists.filter((l) => l.ownerId === p.id).flatMap((l) => l.ids)), [lists, p.id]);
  const platformSel = filters.find((f) => f.id === "platform")?.value || [];
  const x = useMemo(() => ({ platforms: platformSel, campaign, chipOf, saved, mySaved, state, person: p }), [platformSel.join(","), campaign, chipOf, saved, mySaved, state, p]); // eslint-disable-line react-hooks/exhaustive-deps

  // Only expose filters whose phase is live and whose data coverage is enough. Locked ones stay visible with a reason.
  const entries = useMemo(() => exposed(CREATORS, x, p), [x, p]);
  const usable = useMemo(() => new Set(entries.filter((e) => !e.locked).map((e) => e.def.id)), [entries]);
  const live = useMemo(() => filters.filter((f) => usable.has(f.id) && !isEmptyValue(FILTER_BY_ID[f.id], f.value)), [filters, usable]);

  // ---- run the search ----
  const raw = useMemo(() => runSearch(CREATORS, { filters: live, strict: false, text: smart ? "" : text, excludes, hideUnavailable: hideUnavail }, x).filter((it) => evalAdv(adv, it.c, x)), [live, smart, text, excludes, hideUnavail, adv, x]);
  const base = strict ? raw.filter((i) => i.status === "match") : raw;
  const noData = strict ? raw.filter((i) => i.status === "nodata") : [];
  const inTab = (it, which = tab) => {
    const k = chips[it.c.id].kind;
    if (which === "available") return ["available", "past"].includes(k);
    if (which === "new") return !!profileOf(it.c.id).joined && daysSince(profileOf(it.c.id).joined) <= 120;
    if (which === "saved") return saved.has(it.c.id);
    if (which === "worked") return k === "past" || state.deals.some((d) => d.creatorId === it.c.id);
    return true;
  };
  const tabItems = base.filter((it) => inTab(it));
  const sortKey = sort && (sort !== "fit" || campaign) && (sort !== "rate" || canRates) ? sort : campaign ? "fit" : "relevant";
  const sorted = useMemo(() => sortItems(tabItems, sortKey, x), [tabItems, sortKey, x]); // eslint-disable-line react-hooks/exhaustive-deps
  const depth = throttled ? 1 : Math.min(page, MAX_PAGES);
  const shown = sorted.slice(0, depth * PAGE);
  const groups = { available: 0, busy: 0, other: 0 };
  tabItems.forEach((i) => { const g = stateGroup(chips[i.c.id].kind); groups[g === "available" ? "available" : g === "busy" ? "busy" : "other"]++; });
  const blocker = !base.length && live.some((f) => f.mode === "mandatory") ? biggestBlocker(CREATORS, live, x) : null;

  // ---- history, and a guard against harvesting (rate-limit and log unusual volume) ----
  const sig = JSON.stringify([live, text, strict, excludes, adv, tab, smart]);
  const stamps = useRef([]);
  useEffect(() => {
    setPage(1);
    const now = Date.now();
    stamps.current = [...stamps.current.filter((t) => now - t < 60000), now];
    if (stamps.current.length > 40 && !throttled) { setThrottled(true); act("AUDIT_NOTE", { text: "Unusual Discover search volume. Results were limited to the first page." }); }
    if (!live.length && !text) return;
    const t = setTimeout(() => setHistory((h) => [{ label: `${text || "Filters"} · ${live.length} filter${live.length === 1 ? "" : "s"}`, text, filters: live, strict, campaignKey }, ...h.filter((i) => JSON.stringify(i.filters) + i.text !== JSON.stringify(live) + text)].slice(0, 20)), 1500);
    return () => clearTimeout(t);
  }, [sig]); // eslint-disable-line react-hooks/exhaustive-deps

  // ---- filter helpers ----
  const setFilter = (id, value) => setFilters((cur) => {
    if (value === undefined || isEmptyValue(FILTER_BY_ID[id], value)) return cur.filter((f) => f.id !== id);
    return cur.some((f) => f.id === id) ? cur.map((f) => (f.id === id ? { ...f, value } : f)) : [...cur, { id, value, mode: "mandatory" }];
  });
  const toggleMode = (id) => setFilters((cur) => cur.map((f) => (f.id === id ? { ...f, mode: f.mode === "mandatory" ? "preferred" : "mandatory" } : f)));
  const clearAll = () => { setFilters([]); setExcludes([]); setAdv(emptyAdv()); setText(""); setNl(null); };
  const pickCampaign = (key) => {
    setCampaignKey(key);
    setSort("");
    const cp = key ? campaignOf(state, key) : null;
    setFilters((cur) => { const mine = cur.filter((f) => f.from !== "campaign"); const add = campaignFilters(cp).filter((f) => !mine.some((m) => m.id === f.id)); return [...mine, ...add]; });
  };
  const applyPreset = (preset) => {
    setFilters((cur) => [...cur.filter((f) => !(f.id in preset.filters)), ...Object.entries(preset.filters).map(([id, value]) => ({ id, value, mode: "preferred" }))]);
    setPresetsOff(true);
  };
  const runSmart = () => { if (text.trim()) setNl(parseQuery(text, CREATORS)); };
  const applyNl = () => {
    setFilters((cur) => [...cur.filter((f) => !nl.chips.some((c) => c.id === f.id)), ...nl.chips.map(({ id, value, mode }) => ({ id, value, mode }))]);
    setNl(null); setText(""); setSmart(false);
  };

  // ---- saved searches and lists ----
  const visibleSearches = searches.filter((s) => canSeeShared(s, p));
  const openSearch = (s) => { setFilters(s.filters); setStrict(s.strict); setText(s.text || ""); setSmart(false); setCampaignKey(s.campaignKey || ""); setPanel(false); };
  const saveSearch = (name, visibility) => setSearches((cur) => [{ id: uid("ss"), name, visibility, ownerId: p.id, ownerName: p.name, branch: p.branch || null, filters: live, strict, text: smart ? "" : text, campaignKey, alerts: false, at: TODAY }, ...cur]);
  const createList = (name, ids) => setAllLists((cur) => [{ id: uid("ls"), name, ownerId: p.id, ownerName: p.name, branch: p.branch || null, visibility: "Private", ids }, ...cur]);
  const addToList = (listId, ids) => { setAllLists((cur) => cur.map((l) => (l.id === listId ? { ...l, ids: [...new Set([...l.ids, ...ids])] } : l))); setNotice(`Saved ${ids.length} to the list. Lists are for planning and do not claim anyone.`); setPicked([]); };
  const exportList = (l) => {
    const KEY = "collabonet-discover-exports";
    const now = Date.now();
    const recent = JSON.parse(localStorage.getItem(KEY) || "[]").filter((t) => now - t < 3600000);
    if (!session.workspace?.owner && recent.length >= 3) { setNotice("Export limit reached: 3 per hour. Ask an Owner, or try later."); return; }
    localStorage.setItem(KEY, JSON.stringify([...recent, now]));
    const rows = [["Name", "Handle", "City", "Genres"], ...l.ids.map((id) => { const c = CREATORS.find((i) => i.id === id); return [c.name, c.handle, c.city, c.genres.join("; ")]; })];
    const url = URL.createObjectURL(new Blob([rows.map((r) => r.map((v) => `"${v}"`).join(",")).join("\n")], { type: "text/csv" }));
    Object.assign(document.createElement("a"), { href: url, download: `${l.name}.csv` }).click();
    URL.revokeObjectURL(url);
    act("AUDIT_NOTE", { text: `Exported the list "${l.name}" (${l.ids.length} creators, no contact details)` });
    setNotice("Exported names, handles, cities and genres. Contact details and rates are never included. The export is logged.");
  };

  // ---- actions ----
  const openKit = (id) => { setKitId(id); act("AUDIT_NOTE", { text: `Opened the Media Kit of ${CREATORS.find((c) => c.id === id).name}` }); };
  const pickedStates = picked.reduce((a, id) => { const c = chips[id]; if (c.kind === "cooldown") a.cooling++; else if (["contacted", "engaged"].includes(c.kind) && !c.mine) a.conflicts++; else if (c.kind === "unassigned") a.conflicts++; else a.free++; return a; }, { free: 0, conflicts: 0, cooling: 0 });
  const togglePick = (id) => setPicked((cur) => (cur.includes(id) ? cur.filter((i) => i !== id) : [...cur, id]));
  const kitCreator = CREATORS.find((c) => c.id === kitId) || null;
  const mandatoryCount = live.filter((f) => f.mode === "mandatory").length;
  const filterCount = live.length + (advCount(adv) ? 1 : 0) + excludes.length;
  const blockerLabel = blocker ? FILTER_BY_ID[blocker.f.id].label : "";
  const cols = view === "list" ? "grid-cols-1" : "md:grid-cols-2 xl:grid-cols-3";

  return (
    <>
      <PageHeader title="Discover Creators" sub="Find the right creator, see why they fit, and take the safe next step: invite, ask the owner, or wait."
        actions={<>
          <SavedSearchMenu searches={visibleSearches} history={history} person={p} canSave={canList} canSaveNow={live.length > 0 || !!text.trim() || !!campaign}
            onSave={saveSearch} onOpen={openSearch} onOpenHistory={openSearch}
            onDelete={(s) => setSearches((c) => c.filter((i) => i.id !== s.id))}
            onDuplicate={(s) => setSearches((c) => [{ ...s, id: uid("ss"), name: `${s.name} copy`, ownerId: p.id, ownerName: p.name, branch: p.branch || null, visibility: "Private", alerts: false }, ...c])}
            onRename={(s, name) => setSearches((c) => c.map((i) => (i.id === s.id ? { ...i, name } : i)))}
            onAlerts={(s) => setSearches((c) => c.map((i) => (i.id === s.id ? { ...i, alerts: !i.alerts } : i)))} />
          <Button variant="secondary" size="sm" onClick={() => setListsOpen(true)}>Lists{lists.length ? ` (${lists.length})` : ""}</Button>
        </>} />

      {!canList && !canRates && !canInvite && <p className="mb-4 flex items-center gap-2 rounded-lg bg-soft px-3 py-2 text-xs text-muted"><Lock size={12} />Read-only access. You can search, open Media Kits and compare. Rates, lists and invites need more permissions.</p>}
      {notice && <p className="mb-4 flex items-start justify-between gap-3 rounded-lg border border-line bg-white px-3 py-2 text-xs text-muted" role="status">{notice}<button onClick={() => setNotice("")} aria-label="Dismiss"><X size={13} /></button></p>}
      {throttled && <p className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-warn" role="alert">Unusual search volume. Results are limited to the first page and this is logged for review.</p>}

      {/* Searching for */}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <label htmlFor="searching-for" className="text-sm font-medium">Searching for</label>
        <Select id="searching-for" className="w-full max-w-sm sm:w-auto" value={campaign ? campaignKey : ""} onChange={(e) => pickCampaign(e.target.value)}>
          <option value="">No campaign</option>
          {["Briefs", "Events"].map((g) => campaignOptions.some((o) => o.group === g) && <optgroup key={g} label={g}>{campaignOptions.filter((o) => o.group === g).map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}</optgroup>)}
        </Select>
        {campaign && <span className="text-xs text-muted">Requirements are loaded as Preferred chips. The fit checklist and invite target follow this {campaign.kind}.</span>}
      </div>

      {/* Search box and branch scope */}
      <div className="mb-3 flex flex-wrap gap-2">
        <div className="relative min-w-60 flex-1">
          <Search size={14} className="absolute left-3 top-3 text-faint" />
          <Input aria-label="Search creators" className={cn("pl-9 pr-24", smart && "border-accent")} value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => smart && e.key === "Enter" && runSmart()}
            placeholder={smart ? "Describe who you need, e.g. Hindi food creators in Delhi with Reels, under 2 lakh" : "Search name, handle, skill or city"} />
          <button type="button" onClick={() => { setSmart((s) => !s); setNl(null); }} aria-pressed={smart} title="Describe who you need in a sentence"
            className={cn("absolute right-1.5 top-1.5 inline-flex h-6 items-center gap-1 rounded-md px-2 text-xs", smart ? "bg-accent text-white" : "text-muted hover:bg-soft")}><Sparkles size={12} />Smart</button>
        </div>
        {p.scope === "org"
          ? <Select aria-label="Branch" className="w-44" value={session.branch} onChange={(e) => setBranchView(e.target.value)}><option>All branches</option>{ORG.branches.map((b) => <option key={b}>{b}</option>)}</Select>
          : <Chip className="self-center">Branch: {p.branch}</Chip>}
      </div>
      {smart && !nl && <p className="mb-3 text-xs text-muted">Press Enter. Your sentence becomes filter chips for you to review. Nothing is applied until you confirm.</p>}
      {nl && (
        <div className="mb-3 rounded-xl border border-accent/30 bg-accent-soft/40 p-3">
          <p className="mb-2 text-xs font-medium">We read your sentence as these filters. Review them before applying.</p>
          <div className="flex flex-wrap gap-1.5">
            {nl.chips.map((c, i) => <span key={i} className="inline-flex items-center gap-1 rounded-full border border-dashed border-accent bg-white px-2.5 py-1 text-xs">{filterLabel(c)}<button aria-label="Remove" onClick={() => setNl({ ...nl, chips: nl.chips.filter((_, j) => j !== i) })}><X size={11} /></button></span>)}
            {nl.chips.length === 0 && <span className="text-xs text-muted">Nothing recognised. Try a city, genre, platform or budget.</span>}
          </div>
          {nl.unmatched.length > 0 && <p className="mt-2 text-xs text-muted">Not understood, so not applied: {nl.unmatched.join(", ")}.</p>}
          <div className="mt-2 flex gap-2"><Button size="sm" disabled={!nl.chips.length} onClick={applyNl}>Apply {nl.chips.length} filter{nl.chips.length === 1 ? "" : "s"}</Button><Button size="sm" variant="ghost" onClick={() => setNl(null)}>Dismiss</Button></div>
        </div>
      )}

      {/* Quick filter bar */}
      <div className="mb-3 flex gap-2 overflow-x-auto pb-1 sm:flex-wrap sm:overflow-visible sm:pb-0">
        {QUICK.map((id) => {
          const e = entries.find((en) => en.def.id === id);
          if (!e) return null;
          const f = live.find((i) => i.id === id);
          return (
            <Popover key={id} label={e.def.label} active={!!f} summary={f ? filterLabel(f, { short: true }) : ""}
              footer={<><span>{sorted.length} creator{sorted.length === 1 ? "" : "s"}</span>{f && <button className="text-accent" onClick={() => setFilter(id, undefined)}>Clear</button>}</>}>
              <p className="mb-2 text-xs font-medium text-muted">{e.def.label}</p>
              <FilterEditor def={e.def} value={f?.value ?? filters.find((i) => i.id === id)?.value} onChange={(v) => setFilter(id, v)} creators={CREATORS} x={x} />
            </Popover>
          );
        })}
        <Button variant="secondary" className="shrink-0" onClick={() => setPanel(true)}>All filters{filterCount ? ` (${filterCount})` : ""}</Button>
      </div>

      {/* Collections */}
      <div className="mb-3 flex gap-1 overflow-x-auto border-b border-line" role="tablist">
        {TABS.map(([k, l]) => {
          const n = base.filter((it) => inTab(it, k)).length;
          return <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cn("-mb-px flex items-center gap-1.5 whitespace-nowrap border-b-2 px-3 py-2 text-sm", tab === k ? "border-ink font-medium" : "border-transparent text-muted hover:text-ink")}>{l}<span className="rounded-full bg-soft px-1.5 text-xs text-muted">{n}</span></button>;
        })}
      </div>

      {/* Active chips */}
      {(live.length > 0 || excludes.length > 0 || advCount(adv) > 0 || (text && !smart)) && (
        <div className="mb-3 flex flex-wrap items-center gap-2" aria-label="Active filters">
          <span className="text-xs text-muted">Active:</span>
          {text && !smart && <span className="inline-flex items-center gap-1 rounded-full bg-ink px-2.5 py-1 text-xs text-white">"{text}"<button aria-label="Clear search text" onClick={() => setText("")}><X size={11} /></button></span>}
          {live.map((f) => (
            <span key={f.id} className={cn("inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs", f.mode === "mandatory" ? "border-ink bg-ink text-white" : "border-ink/50 bg-white text-ink")}>
              <button onClick={() => toggleMode(f.id)} title={f.mode === "mandatory" ? "Mandatory. Click to make it Preferred." : "Preferred, only ranks. Click to make it Mandatory."}>{f.mode === "preferred" && <span className="mr-1 opacity-60">Prefer</span>}{filterLabel(f)}{f.from === "campaign" && <span className="ml-1 opacity-60">· brief</span>}</button>
              <button aria-label={`Remove ${FILTER_BY_ID[f.id].label}`} onClick={() => setFilter(f.id, undefined)}><X size={11} /></button>
            </span>
          ))}
          {excludes.length > 0 && <span className="inline-flex items-center gap-1 rounded-full border border-line px-2.5 py-1 text-xs text-muted">{excludes.length} exclusion{excludes.length === 1 ? "" : "s"}<button aria-label="Clear exclusions" onClick={() => setExcludes([])}><X size={11} /></button></span>}
          {advCount(adv) > 0 && <span className="inline-flex items-center gap-1 rounded-full border border-line px-2.5 py-1 text-xs text-muted">Advanced rule ({advCount(adv)})<button aria-label="Clear advanced rule" onClick={() => setAdv(emptyAdv())}><X size={11} /></button></span>}
          <div className="ml-auto flex items-center gap-3">
            <div className="inline-flex overflow-hidden rounded-md border border-line text-xs" role="group" aria-label="Matching">
              {[[true, "Strict"], [false, "Flexible"]].map(([v, l]) => <button key={l} aria-pressed={strict === v} onClick={() => setStrict(v)} title={v ? "Only creators who meet every Mandatory filter" : "Also show close matches and creators with data not shared"} className={cn("px-2.5 py-1", strict === v ? "bg-ink text-white" : "text-muted")}>{l}</button>)}
            </div>
            <button className="text-xs text-muted hover:text-ink" onClick={clearAll}>Clear</button>
            {canList && <button className="inline-flex items-center gap-1 text-xs text-accent" onClick={() => { const n = window.prompt("Name this search"); if (n?.trim()) saveSearch(n.trim(), "Private"); }}><BookmarkPlus size={12} />Save search</button>}
          </div>
        </div>
      )}

      {!presetsOff && !live.length && !text && !campaign && <PresetBanner onPick={applyPreset} onDismiss={() => setPresetsOff(true)} />}
      {noData.length > 0 && base.length >= 0 && <InsufficientData count={noData.length} labels={[...new Set(noData.flatMap((i) => i.noData))]} onInclude={() => setStrict(false)} />}

      {/* Results header */}
      <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        <p className="text-muted" aria-live="polite"><b className="text-ink">{tabItems.length} creator{tabItems.length === 1 ? "" : "s"}</b> · {groups.available} available · {groups.busy} engaged or contacted · {groups.other} other<span className="ml-2 text-xs text-faint">Scope: {scopeLabel}</span></p>
        <div className="ml-auto flex flex-wrap items-center gap-3">
          <label className="inline-flex items-center gap-1.5 text-xs text-muted"><input type="checkbox" className="size-4 accent-[#0f6b5c]" checked={hideUnavail} onChange={(e) => setHideUnavail(e.target.checked)} />Hide unavailable</label>
          <label className="inline-flex items-center gap-1.5 text-xs text-muted">Sort
            <Select className="h-8 w-48 text-[13px]" value={sortKey} onChange={(e) => setSort(e.target.value)}>{SORTS.filter((s) => (!s.needsCampaign || campaign) && (!s.needsRates || canRates)).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}</Select>
          </label>
          <div className="inline-flex overflow-hidden rounded-md border border-line text-xs" role="group" aria-label="View">
            {[["grid", "Grid"], ["list", "List"]].map(([k, l]) => <button key={k} aria-pressed={view === k} onClick={() => setView(k)} className={cn("px-2.5 py-1", view === k ? "bg-ink text-white" : "text-muted")}>{l}</button>)}
          </div>
        </div>
      </div>

      {/* Results */}
      <ErrorBoundary key={retry} onRetry={() => setRetry((r) => r + 1)}>
        {loading ? <SkeletonCards /> : sorted.length === 0 ? (
          base.length === 0 && (live.length || text || excludes.length || advCount(adv))
            ? <NoMatch blocker={blocker} label={blockerLabel} strict={strict} onClear={clearAll} onFlexible={() => setStrict(false)} onRelax={() => blocker && toggleMode(blocker.f.id)} />
            : <NoMatch blocker={null} strict={false} onClear={() => { clearAll(); setTab("recommended"); }} />
        ) : (
          <>
            <div className={cn("grid gap-4", cols)}>
              {shown.map((it, i) => (
                <BlurFade key={it.c.id} delay={Math.min(i, 8) * 0.03}>
                  <CreatorCard item={it} chip={chips[it.c.id]} fit={fitChecklist(it.c, campaign)} x={x} view={view} selected={picked.includes(it.c.id)} onSelect={() => togglePick(it.c.id)}
                    canInvite={canInvite} canRates={canRates} delegated={!!campaign && canSendOutreach(state, it.c.id, p, campaign.id)} listCount={lists.filter((l) => l.ids.includes(it.c.id)).length}
                    onKit={() => openKit(it.c.id)} onInvite={() => setInviteId(it.c.id)} onContact={(mode) => setBlocked({ creatorId: it.c.id, mode })} />
                </BlurFade>
              ))}
            </div>
            {sorted.length > shown.length && depth < MAX_PAGES && !throttled && <div className="mt-5 text-center"><Button variant="secondary" onClick={() => setPage((n) => n + 1)}>Show more</Button></div>}
            {sorted.length > shown.length && (depth >= MAX_PAGES || throttled) && <p className="mt-5 text-center text-xs text-muted">Showing the first {shown.length}. Narrow your filters to see more.</p>}
          </>
        )}
      </ErrorBoundary>

      {/* Sticky bulk bar: selecting claims nothing */}
      {picked.length > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-white px-4 py-3 shadow-[0_-8px_24px_-16px_rgb(0_0_0/.3)] md:sticky md:bottom-4 md:mt-6 md:rounded-xl md:border" role="region" aria-label="Selection">
          <div className="flex flex-wrap items-center gap-3">
            <p className="text-sm"><b>{picked.length} selected</b> <span className="text-muted">· {pickedStates.free} available{pickedStates.conflicts ? ` · ${pickedStates.conflicts} conflict${pickedStates.conflicts === 1 ? "" : "s"}` : ""}{pickedStates.cooling ? ` · ${pickedStates.cooling} cooling down` : ""}</span></p>
            <div className="ml-auto flex flex-wrap items-center gap-2">
              <button className="text-xs text-muted hover:text-ink" onClick={() => setPicked([])}>Clear</button>
              {canList && <SaveToList lists={lists.filter((l) => l.ownerId === p.id)} onAdd={(id) => addToList(id, picked)} onCreate={(n) => { createList(n, picked); setNotice(`Saved ${picked.length} to "${n}". Lists are for planning and do not claim anyone.`); setPicked([]); }} />}
              <Button size="sm" variant="secondary" disabled={picked.length < 2 || picked.length > 4} title={picked.length < 2 || picked.length > 4 ? "Compare 2 to 4 creators" : ""} onClick={() => setCompare(true)}>Compare</Button>
              {canInvite && <Button size="sm" onClick={() => setReview(picked)}>Review invites</Button>}
            </div>
          </div>
        </div>
      )}

      <FiltersPanel open={panel} onClose={() => setPanel(false)} entries={entries} filters={filters} setFilter={setFilter} toggleMode={toggleMode} creators={CREATORS} x={x}
        count={sorted.length} excludes={excludes} setExcludes={setExcludes} adv={adv} setAdv={setAdv} onClear={clearAll} />

      <MediaKitDrawer creator={kitCreator} chip={kitCreator ? chips[kitCreator.id] : null} campaign={campaign} person={p} canInvite={canInvite} canRates={canRates}
        delegated={!!kitCreator && !!campaign && canSendOutreach(state, kitCreator.id, p, campaign.id)} onClose={() => setKitId(null)}
        onInvite={(id) => { setKitId(null); setInviteId(id); }} onContact={(id, mode) => { setKitId(null); setBlocked({ creatorId: id, mode }); }} />

      <InviteModal creatorId={inviteId} onClose={() => setInviteId(null)} presetKind={campaign?.kind} presetRef={campaign?.id} />
      <ReviewInvites creatorIds={review} campaign={campaign} onClose={(rest) => { setReview([]); setPicked(rest || []); }} />
      {compare && <CompareModal creators={picked.map((id) => CREATORS.find((c) => c.id === id))} x={x} chipOf={chipOf} canRates={canRates} onClose={() => setCompare(false)} />}
      <ListsModal open={listsOpen} onClose={() => setListsOpen(false)} lists={lists} person={p} canManage={canList} canExport={canExport}
        onVisibility={(l, v) => setAllLists((c) => c.map((i) => (i.id === l.id ? { ...i, visibility: v } : i)))}
        onRemove={(l, id) => setAllLists((c) => c.map((i) => (i.id === l.id ? { ...i, ids: i.ids.filter((n) => n !== id) } : i)))}
        onDelete={(l) => setAllLists((c) => c.filter((i) => i.id !== l.id))} onExport={exportList} />
      <Modal open={!!blocked} onClose={() => setBlocked(null)} wide title={blocked ? `Contact the owner of ${CREATORS.find((c) => c.id === blocked.creatorId).name}` : ""}>
        {blocked && <BlockedActions key={`${blocked.creatorId}-${blocked.mode}`} creatorId={blocked.creatorId} initialMode={blocked.mode} onDone={() => setBlocked(null)} />}
      </Modal>
    </>
  );
}
