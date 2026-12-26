import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BookmarkPlus, Lock, Search, Sparkles, X } from "lucide-react";
import { useApp } from "../../store.jsx";
import { CREATORS, ORG } from "../../lib/data.js";
import { canSendOutreach, outreachChip } from "../../lib/outreach.js";
import { brandMay, canAny } from "../../lib/perms.js";
import { brandScope } from "../../lib/scope.js";
import {
  FILTER_BY_ID, advCount, campaignFilters, campaignOf, emptyAdv, entriesFor, filterLabel, filterObject, fitChecklist,
  fromFilterObject, isEmptyValue, optionsFor, parseQuery,
} from "../../lib/discover.js";
import { Button, Chip, Empty, Input, Modal, PageHeader, Select } from "../../components/ui.jsx";
import { BlockedActions, InviteModal } from "../../components/InviteFlow.jsx";
import HandoffInbox from "../../features/collisions/HandoffInbox.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";
import { FilterEditor, Popover } from "../../components/discover/FilterControls.jsx";
import FiltersPanel from "../../components/discover/FiltersPanel.jsx";
import CreatorCard from "../../components/discover/CreatorCard.jsx";
import MediaKitDrawer from "../../components/discover/MediaKitDrawer.jsx";
import ReviewInvites from "../../components/discover/ReviewInvites.jsx";
import CompareModal from "../../components/discover/CompareModal.jsx";
import { ListsModal, SaveToList, SavedSearchMenu } from "../../components/discover/SavedMenus.jsx";
import { ErrorBoundary, InsufficientData, NoMatch, PresetBanner, SkeletonCards } from "../../components/discover/States.jsx";
import { useLocal } from "../../components/discover/storage.js";
import useDiscoverStore from "../../features/company-side/useDiscoverStore.js";
import { useDiscoverOptions, useDiscoverResults } from "../../features/company-side/useDiscoverSearch.js";
import AlertsBanner from "../../features/company-side/AlertsBanner.jsx";
import { cn } from "../../lib/cn.js";

const QUICK = ["genre", "platform", "city", "followers", "relationship"];
const PAGE = 12;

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
  // ---- saved things ----
  const store = useDiscoverStore(session.orgId); // shortlists and saved searches live in the database
  const searches = store.searches, allLists = store.lists;
  const [history, setHistory] = useLocal(`collabonet-discover-history-${p.id}`, []);
  const [presetsOff, setPresetsOff] = useLocal("collabonet-discover-presets-off", false);

  // ---- scope: briefs and events of the member's branch (org roles see all, or the branch they pick) ----
  const sc = brandScope(state, session);
  const campaignOptions = [
    ...sc.briefs.filter((b) => b.status === "open").map((b) => ({ key: `brief:${b.id}`, label: `${b.title} · ${b.branch} brief`, group: "Briefs" })),
    ...sc.events.filter((e) => ["published", "full"].includes(e.status)).map((e) => ({ key: `event:${e.id}`, label: `${e.title} · ${e.branch} event`, group: "Events" })),
  ];
  const campaign = campaignOptions.some((o) => o.key === campaignKey) ? campaignOf(state, campaignKey) : null;
  const scopeLabel = session.branch && session.branch !== "All branches" ? `${session.branch} branch` : "All branches";

  const chipOf = useCallback((id) => outreachChip(state, id, p), [state, p]);
  const lists = allLists; // the server already returns only what this person may see
  const platformSel = filters.find((f) => f.id === "platform")?.value || [];
  const x = useMemo(() => ({ platforms: platformSel, campaign, person: p }), [platformSel.join(","), campaign, p]); // eslint-disable-line react-hooks/exhaustive-deps

  // ---- the catalogue and the search both come from the API ----
  const cat = useDiscoverOptions(session.orgId);
  const labels = { options: cat.options, currency: cat.currency };
  // Only filters the database can answer; locked ones stay visible with the reason.
  const entries = useMemo(() => entriesFor(cat.options, cat.can), [cat.options, cat.can]);
  const usable = useMemo(() => new Set(entries.filter((e) => !e.locked).map((e) => e.def.id)), [entries]);
  const live = useMemo(() => filters.filter((f) => usable.has(f.id) && !isEmptyValue(FILTER_BY_ID[f.id], f.value)), [filters, usable]);
  const object = useMemo(() => filterObject({ live, text: smart ? "" : text, strict, excludes: cat.can.advanced ? excludes : [], hideUnavailable: hideUnavail, adv: cat.can.advanced ? adv : null }),
    [live, smart, text, strict, excludes, hideUnavail, adv, cat.can.advanced]);
  const sorts = cat.sorts.filter((s) => s.allowed);
  const defaultSort = cat.sorts.find((s) => s.is_default)?.key || "relevant";
  const sortKey = sorts.some((s) => s.key === sort) ? sort : defaultSort;
  const result = useDiscoverResults(session.orgId, { object, tab, sort: sortKey === defaultSort ? undefined : sortKey, enabled: cat.ready });
  const { items, total } = result;
  const tabs = (cat.options.tab || []).length ? cat.options.tab : [{ value: "recommended", label: "Recommended" }];
  const blockerLabel = result.blocker ? FILTER_BY_ID[result.blocker.id]?.label || "" : "";
  const blocker = result.blocker && live.some((f) => f.mode === "mandatory") ? { f: { id: result.blocker.id }, gain: result.blocker.gain } : null;
  const shown = items.length;

  // ---- history, and a guard against harvesting (rate-limit and log unusual volume) ----
  const stamps = useRef([]);
  useEffect(() => {
    const now = Date.now();
    stamps.current = [...stamps.current.filter((t) => now - t < 60000), now];
    if (stamps.current.length > 40 && !throttled) { setThrottled(true); act("AUDIT_NOTE", { text: "Unusual Discover search volume. Results were limited to the first page." }); }
    if (!live.length && !text) return;
    const t = setTimeout(() => setHistory((h) => [{ label: `${text || "Filters"} · ${live.length} filter${live.length === 1 ? "" : "s"}`, text, filters: live, strict, campaignKey }, ...h.filter((i) => JSON.stringify(i.filters) + i.text !== JSON.stringify(live) + text)].slice(0, 20)), 1500);
    return () => clearTimeout(t);
  }, [result.query]); // eslint-disable-line react-hooks/exhaustive-deps

  // ---- filter helpers ----
  const setFilter = (id, value) => setFilters((cur) => {
    if (value === undefined || isEmptyValue(FILTER_BY_ID[id], value)) return cur.filter((f) => f.id !== id);
    return cur.some((f) => f.id === id) ? cur.map((f) => (f.id === id ? { ...f, value } : f)) : [...cur, { id, value, mode: "mandatory" }];
  });
  const toggleMode = (id) => setFilters((cur) => cur.map((f) => (f.id === id ? { ...f, mode: f.mode === "mandatory" ? "preferred" : "mandatory" } : f)));
  const clearAll = () => { setFilters([]); setExcludes([]); setAdv(emptyAdv()); setText(""); setNl(null); setTab("recommended"); };
  const pickCampaign = (key) => {
    setCampaignKey(key);
    setSort("");
    const cp = key ? campaignOf(state, key) : null;
    setFilters((cur) => { const mine = cur.filter((f) => f.from !== "campaign"); const add = campaignFilters(cp, cat.options).filter((f) => !mine.some((m) => m.id === f.id)); return [...mine, ...add]; });
  };
  const applyPreset = (preset) => {
    const chips = fromFilterObject(preset.filters).filters.map((f) => ({ ...f, mode: "preferred" }));
    setFilters((cur) => [...cur.filter((f) => !chips.some((c) => c.id === f.id)), ...chips]);
    setPresetsOff(true);
  };
  const runSmart = () => { if (text.trim()) setNl(parseQuery(text, cat.options, cat.can)); };
  const applyNl = () => {
    setFilters((cur) => [...cur.filter((f) => !nl.chips.some((c) => c.id === f.id)), ...nl.chips.map(({ id, value, mode }) => ({ id, value, mode }))]);
    setNl(null); setText(""); setSmart(false);
  };

  // ---- saved searches and lists ----
  const visibleSearches = searches;
  const openSearch = (s) => {
    setFilters(s.filters); setStrict(s.strict); setText(s.text || ""); setSmart(false); setCampaignKey(s.campaignKey || "");
    setExcludes(s.excludes || []); setHideUnavail(!!s.hideUnavailable); setAdv(s.adv || emptyAdv()); setPanel(false);
  };
  const fail = (e) => setNotice(e.message || "That did not work.");
  const saveSearch = (name, visibility) => store.saveSearch(name, visibility, object, campaignKey).catch(fail);
  const createList = (name, ids) => store.createList(name, ids).catch(fail);
  const addToList = (listId, ids) => store.addToList(listId, ids).then(() => { setNotice(`Saved ${ids.length} to the list. Lists are for planning and do not claim anyone.`); setPicked([]); }).catch(fail);
  // Export is counted against the daily limit stored in the database and needs a fresh verification.
  const exportList = (l) => store.exportList(l).then((out) => setNotice(`Exported ${out.rows.length} creators: names, handles, cities and genres. Contact details and rates are never included. The export is logged. ${out.export.remaining} left today.`)).catch(fail);

  // ---- actions ----
  const openKit = (id) => { setKitId(id); store.logKitOpen(id); act("AUDIT_NOTE", { text: `Opened the Media Kit of ${CREATORS.find((c) => c.id === id)?.name || "a creator"}` }); };
  const pickedStates = picked.reduce((a, id) => { const c = chipOf(id); if (c.kind === "cooldown") a.cooling++; else if (["contacted", "engaged"].includes(c.kind) && !c.mine) a.conflicts++; else if (c.kind === "unassigned" || (c.kind === "manager" && !c.canClaim)) a.conflicts++; else a.free++; return a; }, { free: 0, conflicts: 0, cooling: 0 });
  const togglePick = (id) => setPicked((cur) => (cur.includes(id) ? cur.filter((i) => i !== id) : [...cur, id]));
  const kitCreator = CREATORS.find((c) => c.id === kitId) || null;
  const filterCount = live.length + (advCount(adv) ? 1 : 0) + excludes.length;
  const cols = view === "list" ? "grid-cols-1" : "md:grid-cols-2 xl:grid-cols-3";
  const filtered = live.length || text || excludes.length || advCount(adv);

  return (
    <>
      <PageHeader title="Discover Creators" sub="Find the right creator, see why they fit, and take the safe next step: invite, ask the owner, or wait."
        actions={<>
          <SavedSearchMenu searches={visibleSearches} history={history} person={p} canSave={canList} canSaveNow={live.length > 0 || !!text.trim() || !!campaign}
            onSave={saveSearch} onOpen={openSearch} onOpenHistory={openSearch}
            onDelete={(s) => store.deleteSearch(s.id).catch(fail)}
            onDuplicate={(s) => store.duplicateSearch(s.id).catch(fail)}
            onRename={(s, name) => store.renameSearch(s.id, name).catch(fail)}
            onAlerts={(s) => store.setAlerts(s.id, !s.alerts).catch(fail)} visibilities={store.visibilities} />
          <Button variant="secondary" size="sm" onClick={() => setListsOpen(true)}>Lists{lists.length ? ` (${lists.length})` : ""}</Button>
        </>} />
      <HandoffInbox />

      {!canList && !canRates && !canInvite && <p className="mb-4 flex items-center gap-2 rounded-lg bg-soft px-3 py-2 text-xs text-muted"><Lock size={12} />Read-only access. You can search, open Media Kits and compare. Rates, lists and invites need more permissions.</p>}
      {notice && <p className="mb-4 flex items-start justify-between gap-3 rounded-lg border border-line bg-white px-3 py-2 text-xs text-muted" role="status">{notice}<button onClick={() => setNotice("")} aria-label="Dismiss"><X size={13} /></button></p>}
      <AlertsBanner alerts={store.alerts} onSeen={(id) => store.markSeen(id).catch(fail)} onOpenCreator={openKit} />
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
            placeholder={smart ? "Describe who you need, e.g. Hindi food creators in Delhi on Instagram" : "Search name, handle, city or genre"} />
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
            {nl.chips.map((c, i) => <span key={i} className="inline-flex items-center gap-1 rounded-full border border-dashed border-accent bg-white px-2.5 py-1 text-xs">{filterLabel(c, labels)}<button aria-label="Remove" onClick={() => setNl({ ...nl, chips: nl.chips.filter((_, j) => j !== i) })}><X size={11} /></button></span>)}
            {nl.chips.length === 0 && <span className="text-xs text-muted">Nothing recognised. Try a city, genre, platform or language.</span>}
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
            <Popover key={id} label={e.def.label} active={!!f} summary={f ? filterLabel(f, { ...labels, short: true }) : ""}
              footer={<><span>{total} creator{total === 1 ? "" : "s"}</span>{f && <button className="text-accent" onClick={() => setFilter(id, undefined)}>Clear</button>}</>}>
              <p className="mb-2 text-xs font-medium text-muted">{e.def.label}</p>
              <FilterEditor def={e.def} value={f?.value ?? filters.find((i) => i.id === id)?.value} onChange={(v) => setFilter(id, v)} options={optionsFor(e.def, cat.options)} limits={cat.limits} currency={cat.currency} advancedLocked={!cat.can.advanced} />
            </Popover>
          );
        })}
        <Button variant="secondary" className="shrink-0" onClick={() => setPanel(true)}>All filters{filterCount ? ` (${filterCount})` : ""}</Button>
      </div>

      {/* Collections */}
      <div className="mb-3 flex gap-1 overflow-x-auto border-b border-line" role="tablist">
        {tabs.map((t) => (
          <button key={t.value} role="tab" aria-selected={tab === t.value} onClick={() => setTab(t.value)} className={cn("-mb-px flex items-center gap-1.5 whitespace-nowrap border-b-2 px-3 py-2 text-sm", tab === t.value ? "border-ink font-medium" : "border-transparent text-muted hover:text-ink")}>{t.label}<span className="rounded-full bg-soft px-1.5 text-xs text-muted">{result.tabs[t.value] ?? 0}</span></button>
        ))}
      </div>

      {/* Active chips */}
      {(live.length > 0 || excludes.length > 0 || advCount(adv) > 0 || (text && !smart)) && (
        <div className="mb-3 flex flex-wrap items-center gap-2" aria-label="Active filters">
          <span className="text-xs text-muted">Active:</span>
          {text && !smart && <span className="inline-flex items-center gap-1 rounded-full bg-ink px-2.5 py-1 text-xs text-white">"{text}"<button aria-label="Clear search text" onClick={() => setText("")}><X size={11} /></button></span>}
          {live.map((f) => (
            <span key={f.id} className={cn("inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs", f.mode === "mandatory" ? "border-ink bg-ink text-white" : "border-ink/50 bg-white text-ink")}>
              <button onClick={() => toggleMode(f.id)} title={f.mode === "mandatory" ? "Mandatory. Click to make it Preferred." : "Preferred, only ranks. Click to make it Mandatory."}>{f.mode === "preferred" && <span className="mr-1 opacity-60">Prefer</span>}{filterLabel(f, labels)}{f.from === "campaign" && <span className="ml-1 opacity-60">· brief</span>}</button>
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

      {!presetsOff && !live.length && !text && !campaign && cat.presets.length > 0 && <PresetBanner presets={cat.presets} onPick={applyPreset} onDismiss={() => setPresetsOff(true)} />}
      {result.noData.count > 0 && <InsufficientData count={result.noData.count} labels={result.noData.filters.map((id) => FILTER_BY_ID[id]?.label || id)} onInclude={() => setStrict(false)} />}

      {/* Results header */}
      <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        <p className="text-muted" aria-live="polite"><b className="text-ink">{total} creator{total === 1 ? "" : "s"}</b> · {result.groups.available} available · {result.groups.busy} engaged or contacted · {result.groups.other} other<span className="ml-2 text-xs text-faint">Scope: {scopeLabel}</span></p>
        <div className="ml-auto flex flex-wrap items-center gap-3">
          <label className="inline-flex items-center gap-1.5 text-xs text-muted"><input type="checkbox" className="size-4 accent-[#0f6b5c]" checked={hideUnavail} onChange={(e) => setHideUnavail(e.target.checked)} />Hide unavailable</label>
          <label className="inline-flex items-center gap-1.5 text-xs text-muted">Sort
            <Select className="h-8 w-48 text-[13px]" value={sortKey} onChange={(e) => setSort(e.target.value)}>{sorts.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}</Select>
          </label>
          <div className="inline-flex overflow-hidden rounded-md border border-line text-xs" role="group" aria-label="View">
            {[["grid", "Grid"], ["list", "List"]].map(([k, l]) => <button key={k} aria-pressed={view === k} onClick={() => setView(k)} className={cn("px-2.5 py-1", view === k ? "bg-ink text-white" : "text-muted")}>{l}</button>)}
          </div>
        </div>
      </div>

      {/* Results */}
      <ErrorBoundary onRetry={result.retry}>
        {result.error ? (
          <Empty title="The results could not load" text={result.error.message || "Your filters are kept. Try again."} action={<Button size="sm" onClick={result.retry}>Retry</Button>} />
        ) : result.loading && !items.length ? <SkeletonCards /> : !items.length ? (
          filtered
            ? <NoMatch blocker={blocker} label={blockerLabel} strict={strict} onClear={clearAll} onFlexible={() => setStrict(false)} onRelax={() => blocker && toggleMode(blocker.f.id)} />
            : <NoMatch blocker={null} strict={false} onClear={() => { clearAll(); setTab("recommended"); }} />
        ) : (
          <>
            <div className={cn("grid gap-4", cols)}>
              {items.map((it, i) => (
                <BlurFade key={it.c.id} delay={Math.min(i % PAGE, 8) * 0.03}>
                  <CreatorCard item={it} chip={chipOf(it.c.id)} fit={fitChecklist(it.c, campaign)} x={x} view={view} selected={picked.includes(it.c.id)} onSelect={() => togglePick(it.c.id)}
                    canInvite={canInvite} canRates={canRates} delegated={!!campaign && canSendOutreach(state, it.c.id, p, campaign.id)} listCount={lists.filter((l) => l.ids.includes(it.c.id)).length}
                    onKit={() => openKit(it.c.id)} onInvite={() => setInviteId(it.c.id)} onContact={(mode) => setBlocked({ creatorId: it.c.id, mode })} />
                </BlurFade>
              ))}
            </div>
            {result.next != null && !throttled && <div className="mt-5 text-center"><Button variant="secondary" onClick={() => result.more().catch(fail)}>Show more</Button></div>}
            {total > shown && (result.next == null || throttled) && <p className="mt-5 text-center text-xs text-muted">Showing the first {shown} of {total}. Narrow your filters to see more.</p>}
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
              <Button size="sm" variant="secondary" disabled={picked.length < (store.limits.compare_min_creators ?? 2) || picked.length > (store.limits.compare_max_creators ?? 4)} title={picked.length < (store.limits.compare_min_creators ?? 2) || picked.length > (store.limits.compare_max_creators ?? 4) ? `Compare ${store.limits.compare_min_creators ?? 2} to ${store.limits.compare_max_creators ?? 4} creators` : ""} onClick={() => setCompare(true)}>Compare</Button>
              {canInvite && <Button size="sm" onClick={() => setReview(picked)}>Review invites</Button>}
            </div>
          </div>
        </div>
      )}

      <FiltersPanel open={panel} onClose={() => setPanel(false)} entries={entries} filters={filters} setFilter={setFilter} toggleMode={toggleMode} search={cat} platforms={platformSel}
        count={total} excludes={excludes} setExcludes={setExcludes} adv={adv} setAdv={setAdv} onClear={clearAll} />

      <MediaKitDrawer creator={kitCreator} chip={kitCreator ? chipOf(kitCreator.id) : null} campaign={campaign} person={p} canInvite={canInvite} canRates={canRates}
        delegated={!!kitCreator && !!campaign && canSendOutreach(state, kitCreator.id, p, campaign.id)} onClose={() => setKitId(null)}
        onInvite={(id) => { setKitId(null); setInviteId(id); }} onContact={(id, mode) => { setKitId(null); setBlocked({ creatorId: id, mode }); }} />

      <InviteModal creatorId={inviteId} onClose={() => setInviteId(null)} presetKind={campaign?.kind} presetRef={campaign?.id} />
      <ReviewInvites creatorIds={review} campaign={campaign} onClose={(rest) => { setReview([]); setPicked(rest || []); }} />
      {compare && <CompareModal creators={picked.map((id) => CREATORS.find((c) => c.id === id)).filter(Boolean)} x={x} chipOf={chipOf} canRates={canRates} onClose={() => setCompare(false)} />}
      <ListsModal open={listsOpen} onClose={() => setListsOpen(false)} lists={lists} person={p} canManage={canList} canExport={canExport}
        onVisibility={(l, v) => store.setListVisibility(l.id, v).catch(fail)}
        onRemove={(l, id) => store.removeFromList(l.id, id).catch(fail)}
        onDelete={(l) => store.deleteList(l.id).catch(fail)} onExport={exportList} visibilities={store.visibilities} exportQuota={store.exportQuota} />
      <Modal open={!!blocked} onClose={() => setBlocked(null)} wide title={blocked ? `Contact the owner of ${CREATORS.find((c) => c.id === blocked.creatorId)?.name || "this creator"}` : ""}>
        {blocked && <BlockedActions key={`${blocked.creatorId}-${blocked.mode}`} creatorId={blocked.creatorId} initialMode={blocked.mode} onDone={() => setBlocked(null)} />}
      </Modal>
    </>
  );
}
