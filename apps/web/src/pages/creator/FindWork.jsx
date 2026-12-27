// Find Work, creator side: a feed of open briefs and walk-in events with real search and filters.
// Data comes straight from the API (features/findwork/useFindWork.js); filters, tab and sort live in the URL.
import { Suspense, lazy, startTransition, useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { GitCompareArrows } from "lucide-react";
import { useApp } from "../../store.jsx";
import { authorize } from "../../lib/perms.js";
import { cn } from "../../lib/cn.js";
import { Button, Empty, Select } from "../../components/ui.jsx";
import FiltersPanel from "../../components/discover/FiltersPanel.jsx";
import { EventCardSkeleton, FeedCardSkeleton, NoMatch } from "../../components/discover/States.jsx";
import { findWorkApi, queued } from "../../features/findwork/api.js";
import { BriefCard, EventCard, StatusChip } from "../../features/findwork/cards.jsx";
import PinnedBlur from "../../components/PinnedBlur.jsx";
import { mergeChips, objectFrom } from "../../lib/aiSearch.js";
import { useInterpret } from "../../features/ai-search/useInterpret.js";
import { AppliedChips, LeftRail, QuickFilters, RightRail, SearchBox, Tabs } from "../../features/findwork/chrome.jsx";
import { useTabSwitch } from "../../components/useTabSwitch.js";
import { FMT, money } from "../../features/findwork/format.js";
import {
  FILTER_BY_ID, FIRST_VISIT_DEFAULTS, GROUPS, STATUS_LABEL, STATUS_TONE, advCount, advForKind, advSentence, apiQuery, blockerText, chipForServerId, chipLabel,
  compareRows, emptyAdv, filterObject, filtersFor, fromFilterObject, isEmptyValue, nicheSuggestion, parseSearchParams, timeline, toSearchParams,
} from "../../features/findwork/model.js";
import { FeedToast, haptic, useInView } from "../../features/findwork/parts.jsx";
import { invalidateAll, prefetchDetail, useFeed, useList } from "../../features/findwork/useFindWork.js";

const ApplySheet = lazy(() => import("../../features/findwork/ApplySheet.jsx"));
const BriefDetail = lazy(() => import("../../features/findwork/Detail.jsx").then((m) => ({ default: m.BriefDetail })));
const EventDetail = lazy(() => import("../../features/findwork/Detail.jsx").then((m) => ({ default: m.EventDetail })));
const CompareModal = lazy(() => import("../../components/discover/CompareModal.jsx"));

const VISITED = "cn.findwork.visited";
const NO_DATA_TEXT = { deadline: "don't give a deadline", genre: "don't list a genre", language: "don't say a language", format: "don't say the format",
  workload: "don't list deliverables", platform: "don't name a platform", location: "don't say where", rating: "have no reviews yet", first_due: "don't give due dates",
  city: "are online", my_city: "don't give a city", pays_rate: "can't be compared with your rates", eligible: "need follower counts you haven't added",
  my_platforms: "don't name a platform", no_clash: "have no dates to check", pays_on_time: "have no payment history", compensation: "don't say" };
const reduced = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

function useWide(query = "(min-width: 1280px)") {
  const [wide, setWide] = useState(() => window.matchMedia?.(query).matches ?? false);
  useEffect(() => {
    const m = window.matchMedia?.(query);
    if (!m) return undefined;
    const on = () => setWide(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, [query]);
  return wide;
}

export default function FindWork() {
  const { state, session } = useApp();
  const creatorId = session.creatorId;
  const nav = useNavigate();
  const loc = useLocation();
  const params = useParams();
  const [sp, setSp] = useSearchParams();
  const rootRef = useRef(null);
  const scroller = useRef(null);
  const wide = useWide();
  const [toast, setToast] = useState(null);
  const closeToast = useCallback(() => setToast(null), []);
  const say = useCallback((text, tone = "ok", undo) => setToast({ id: Date.now(), text, tone, undo }), []);

  // The app shell scrolls <main>; feed observers and the header use it as their root. A ref callback sets it before
  // any child effect runs.
  const attach = useCallback((node) => { rootRef.current = node; if (node) scroller.current = node.closest("main") || document.scrollingElement; }, []);

  // First visit: "My genres" on. Later visits keep whatever the URL says.
  useEffect(() => {
    let seen = false;
    try { seen = localStorage.getItem(VISITED) === "1"; localStorage.setItem(VISITED, "1"); } catch { seen = true; }
    if (!seen && ![...sp.keys()].length) setSp(toSearchParams(filterObject({ kind: "briefs", chips: FIRST_VISIT_DEFAULTS.briefs.map((id) => ({ id, value: true, mode: "mandatory" })) })), { replace: true });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const parsed = useMemo(() => parseSearchParams(sp), [sp]);
  const view = useMemo(() => fromFilterObject(parsed.object), [parsed]);
  const tab = parsed.tab;
  const tabRow = useTabSwitch(tab);
  const kind = tab === "events" ? "events" : tab === "briefs" ? "briefs" : view.kind;
  const sort = parsed.sort;

  // The advanced builder holds unfinished rows locally. The URL keeps the completed rule; while the panel is open the
  // URL (Back, a tab switch, a saved search) never overwrites what the user is still building.
  const [panel, setPanel] = useState(false);
  const [advDraft, setAdvDraft] = useState(view.adv);
  useEffect(() => { if (!panel) setAdvDraft(view.adv); }, [view.adv, panel]);

  // Search text: typed instantly, sent after 250 ms and through a deferred value, so typing never waits on the feed.
  const [text, setText] = useState(view.q);
  const deferred = useDeferredValue(text);
  useEffect(() => { setText(view.q); }, [view.q]);
  const write = useCallback((next, { replace = false, tab: t = tab, sort: s = sort } = {}) => {
    const target = next.kind ?? kind;
    // Brief-only and event-only conditions would be a 422 on the other tab.
    const chips = (next.chips ?? view.chips).filter((c) => FILTER_BY_ID[c.id]?.kinds.includes(target));
    const adv = advForKind(next.adv ?? advDraft, target);
    const object = filterObject({ kind: target, chips, q: next.q ?? view.q, strict: next.strict ?? view.strict, adv, showApplied: next.showApplied ?? view.showApplied });
    startTransition(() => setSp(toSearchParams(object, { tab: t, sort: s }), { replace }));
  }, [kind, view, tab, sort, setSp, advDraft]);
  const setAdv = useCallback((adv) => { setAdvDraft(adv); write({ adv }); }, [write]);
  useEffect(() => {
    if (deferred === view.q) return undefined;
    const t = setTimeout(() => write({ q: deferred }, { replace: true }), 250);
    return () => clearTimeout(t);
  }, [deferred]); // eslint-disable-line react-hooks/exhaustive-deps

  const object = useMemo(() => filterObject({ kind, chips: view.chips, q: view.q, strict: view.strict, adv: advForKind(advDraft, kind), showApplied: view.showApplied }), [kind, view, advDraft]);
  const query = useMemo(() => apiQuery(object, sort), [object, sort]);
  const isFeed = tab === "briefs" || tab === "events";
  const feed = useFeed(creatorId, query, { enabled: isFeed, scroller });
  const saved = useList(creatorId, "saved", tab === "saved");
  const apps = useList(creatorId, "applied", tab === "applied" || wide);
  const data = feed.data;
  const viewer = data?.viewer || {};

  // Options for the filter panel (lists from the database) merged with the live counts of this search.
  const [catalogOptions, setCatalogOptions] = useState(null);
  useEffect(() => { findWorkApi.options(creatorId).then(setCatalogOptions).catch(() => setCatalogOptions({ options: { briefs: {}, events: {} }, sorts: { briefs: [], events: [] }, limits: {} })); }, [creatorId]);
  const options = useMemo(() => {
    const base = catalogOptions?.options?.[kind] || {};
    const live = data?.options || {};
    const out = { ...base };
    for (const [id, values] of Object.entries(live)) {
      const counts = Object.fromEntries(values.map((v) => [v.value, v]));
      const known = (base[id] || []).map((o) => ({ ...o, count: counts[o.value]?.count ?? 0 }));
      const extra = values.filter((v) => !(base[id] || []).some((o) => o.value === v.value));
      out[id] = id === "genre" ? [...values, ...known.filter((o) => !counts[o.value])] : [...known, ...extra];
    }
    return out;
  }, [catalogOptions, data?.options, kind]);
  const sorts = catalogOptions?.sorts?.[kind] || [];

  // Permissions: the API re-checks every one; these keep the buttons honest and say why.
  const can = useMemo(() => {
    const a = (type) => authorize(state, session, { type });
    return { apply: a("APPLY"), save: a("FINDWORK_BRIEF_SAVE"), join: a("EVENT_JOIN"), leave: a("EVENT_LEAVE"), withdraw: a("APPLICATION_WITHDRAW") };
  }, [state, session]);

  // ---------------------------------------------------------------- filters
  const setChip = useCallback((id, value) => {
    const rest = view.chips.filter((c) => c.id !== id);
    const def = FILTER_BY_ID[id];
    const chips = value === undefined || isEmptyValue(def, value) ? rest : [...rest, { id, value, mode: view.chips.find((c) => c.id === id)?.mode || "mandatory" }];
    write({ chips });
  }, [view.chips, write]);
  const toggleMode = useCallback((id) => write({ chips: view.chips.map((c) => (c.id === id ? { ...c, mode: c.mode === "preferred" ? "mandatory" : "preferred" } : c)) }), [view.chips, write]);
  // Enter reads the typed text and writes the result into the same chips and search text the filter panel edits.
  const interpret = useInterpret(`/creators/${creatorId}/opportunities/interpret`, { kind });
  const submitText = useCallback(async () => {
    const answer = await interpret(text);
    if (!answer) return;
    const next = fromFilterObject(objectFrom(answer, { kind }));
    write({ chips: mergeChips(view.chips, next.chips), q: answer.q });
    setText(answer.q);
  }, [interpret, text, kind, view.chips, write]);
  const clearAll = useCallback(() => { setText(""); setAdvDraft(emptyAdv()); write({ chips: [], q: "", adv: emptyAdv(), strict: true }); }, [write]);
  const setTab = useCallback((t) => write({ kind: t === "events" ? "events" : t === "briefs" ? "briefs" : kind }, { tab: t, sort: t === tab ? sort : null }), [write, kind, tab, sort]);
  const chipCtx = { options, money: (n) => money(n, "INR"), kind };
  const entries = useMemo(() => filtersFor(kind).filter((d) => d.id !== "hide_applied" || kind === "briefs").map((def) => ({ def, locked: "" })), [kind]);
  const panelChips = view.chips.concat(kind === "briefs" && !view.showApplied && !view.chips.some((c) => c.id === "status") ? [{ id: "hide_applied", value: true, mode: "mandatory" }] : []);
  const panelSet = useCallback((id, v) => (id === "hide_applied" ? write({ showApplied: v !== true }) : setChip(id, v)), [setChip, write]);
  const catalog = useMemo(() => ({
    byId: Object.fromEntries(filtersFor(kind).map((d) => [d.id, d])), groups: GROUPS[kind], advCount,
    optionsFor: (def) => options[def.options || def.id] || def.choices || [], title: "All filters",
    help: "Values inside a filter are OR, filters are AND. Everything runs on the server, on every brief, not only the ones on screen.",
    modes: { mandatory: "Must", preferred: "Nice to have", tip: "Must removes what doesn't match. Nice to have only ranks matches higher." },
    advancedHelp: 'Combine conditions, for example "Food AND (Instagram OR YouTube)". Up to 4 levels and 25 conditions.',
    footnote: "", show: (n) => (n == null ? "Show results" : `Show ${n} ${kind === "events" ? "event" : "brief"}${n === 1 ? "" : "s"}`), maxDepth: 3,
    advancedTools: true, groupConditions: true, sentence: (adv) => advSentence(adv, chipCtx),
    templates: kind === "briefs" ? [
      { label: "Ready for me", rule: { op: "AND", items: [{ id: "eligible", value: true, mode: "mandatory" }, { id: "no_clash", value: true, mode: "mandatory" }] } },
      { label: "Pays my rate or a known brand", rule: { op: "OR", items: [{ id: "pays_rate", value: true, mode: "mandatory" }, { id: "worked_with", value: true, mode: "mandatory" }] } },
      { label: "Not YouTube", rule: { op: "AND", items: [{ id: "platform", value: ["youtube"], mode: "mandatory", negate: true }] } },
    ] : [
      { label: "I can join, no clash", rule: { op: "AND", items: [{ id: "can_join", value: true, mode: "mandatory" }, { id: "no_clash", value: true, mode: "mandatory" }] } },
      { label: "This week, instant join", rule: { op: "AND", items: [{ id: "date", value: { days: 7, from: "", to: "" }, mode: "mandatory" }, { id: "approval", value: "instant", mode: "mandatory" }] } },
    ],
  }), [kind, options, chipCtx]);

  // ---------------------------------------------------------------- actions (optimistic, rolled back on failure)
  const [busy, setBusy] = useState({});
  const [compare, setCompare] = useState([]);
  const [compareOpen, setCompareOpen] = useState(false);
  const [applying, setApplying] = useState(null);
  const withSaved = useCallback((id, on) => { feed.patch(id, { saved: on }); }, [feed]);
  const onSave = useCallback(async (item) => {
    const on = !item.saved;
    if (on) haptic();
    withSaved(item.id, on);
    if (tab === "saved") saved.patch((d) => d && { ...d, items: d.items?.filter((i) => on || i.id !== item.id), events: d.events?.filter((i) => on || i.id !== item.id) });
    try {
      const out = item.type === "event" ? await findWorkApi.saveEvent(creatorId, item.id, on) : await findWorkApi.saveBrief(creatorId, item.id, on);
      const q = queued(out);
      if (q) say(q, "warn");
    } catch (e) { withSaved(item.id, !on); if (tab === "saved") saved.reload(); say(e.message || "Could not save", "bad"); }
  }, [creatorId, withSaved, say, tab, saved]);

  const onApply = useCallback((item) => {
    if (!item.eligibility?.ok) { const r = item.eligibility?.reasons?.find((x) => !x.soft); say(r?.text || "You can't apply to this brief", "warn"); return; }
    if (!can.apply.ok) { say(can.apply.reason, "warn"); return; }
    setApplying(item);
  }, [can.apply, say]);
  const onSent = useCallback((app) => {
    if (!applying) return;
    if (app) { feed.patch(applying.id, { my_status: "applied", application: app, eligibility: { ok: false, reasons: [{ code: "applied", text: "You already applied" }] } }); apps.reload(); }
  }, [applying, feed, apps]);

  const eventAction = useCallback(async (item, action) => {
    const before = { my_status: item.my_status, spots_left: item.spots_left };
    const optimistic = action === "leave" ? { my_status: null, spots_left: item.my_status === "joined" ? item.spots_left + 1 : item.spots_left } : null;
    if (optimistic) feed.patch(item.id, optimistic);
    setBusy((b) => ({ ...b, [item.id]: true }));
    try {
      const out = action === "leave" ? await findWorkApi.leave(creatorId, item.id) : action === "waitlist" ? await findWorkApi.waitlist(creatorId, item.id) : await findWorkApi.join(creatorId, item.id);
      const q = queued(out);
      if (q) { if (optimistic) feed.patch(item.id, before); say(q, "warn"); return; }
      if (action === "join") feed.patch(item.id, { my_status: out.status === "confirmed" ? "joined" : "pending", spots_left: out.status === "confirmed" ? item.spots_left - 1 : item.spots_left });
      if (action === "waitlist") feed.patch(item.id, { my_status: "waitlisted" });
      say(action === "leave" ? "You left the event. The host is told." : action === "waitlist" ? `You're on the waitlist (number ${out.position}).` : out.status === "confirmed" ? "Spot confirmed. Chat is open in your Inbox." : "Request sent. The host approves or rejects.");
    } catch (e) { if (optimistic) feed.patch(item.id, before); say(e.message || "That did not work", "bad"); } finally { setBusy((b) => ({ ...b, [item.id]: false })); }
  }, [creatorId, feed, say]);
  const onJoin = useCallback((item) => eventAction(item, item.spots_left <= 0 || item.status === "full" ? "waitlist" : "join"), [eventAction]);
  const onLeave = useCallback((item) => eventAction(item, "leave"), [eventAction]);

  const hide = useCallback(async (item, how) => {
    const snapshot = feed.data;
    const test = how === "brand" ? (i) => i.brand?.id === item.brand?.id : (i) => i.id === item.id;
    feed.remove(test);
    const call = (on) => (how === "brand" ? findWorkApi.hideBrand(creatorId, item.brand.id, on) : findWorkApi.dismiss(creatorId, item.id, on));
    const undo = async () => { feed.restore(snapshot); try { await call(false); } catch (e) { say(e.message, "bad"); } };
    say(how === "brand" ? `${item.brand?.name} is hidden.` : "Got it. You won't see this brief.", "ok", undo);
    try { await call(true); invalidateAll(); } catch (e) { feed.restore(snapshot); say(e.message || "Could not hide", "bad"); }
  }, [creatorId, feed, say]);
  const onHide = useCallback((item) => hide(item, "brand"), [hide]);
  const onNotInterested = useCallback((item) => hide(item, "brief"), [hide]);
  const onShare = useCallback(async (item) => {
    const url = `${window.location.origin}/creator/find-work/${item.type === "event" ? "events" : "briefs"}/${item.id}`;
    try {
      if (navigator.share && window.matchMedia?.("(pointer: coarse)").matches) await navigator.share({ title: item.title, url });
      else { await navigator.clipboard.writeText(url); say("Link copied."); }
    } catch { /* the share sheet was closed */ }
  }, [say]);
  const onCompare = useCallback((item, on) => setCompare((c) => (on ? (c.length >= 3 ? c : [...c, item]) : c.filter((x) => x.id !== item.id))), []);
  const onPrefetch = useCallback((item) => prefetchDetail(creatorId, item), [creatorId]);

  // Opening a card: a shared-element transition (View Transitions API) from the card's cover and title to the panel.
  const detailPath = params["*"] || "";
  const [, detailType, detailId] = detailPath.match(/^(briefs|events)\/([0-9a-f-]{36})/) || [];
  const onOpen = useCallback((item, els = {}) => {
    const to = `/creator/find-work/${item.type === "event" ? "events" : "briefs"}/${item.id}${loc.search}`;
    const go = () => nav(to);
    if (!document.startViewTransition || reduced() || !els.cover) { go(); return; }
    els.cover.style.viewTransitionName = "fw-cover";
    if (els.title) els.title.style.viewTransitionName = "fw-title";
    const clear = () => { els.cover.style.viewTransitionName = ""; if (els.title) els.title.style.viewTransitionName = ""; };
    const t = document.startViewTransition(() => { clear(); flushSync(go); });
    t.finished.finally(clear);
  }, [nav, loc.search]);
  const closeDetail = useCallback(() => nav(`/creator/find-work${loc.search}`), [nav, loc.search]);

  // ---------------------------------------------------------------- saved searches, alerts, recent
  const [searches, setSearches] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [recent, setRecent] = useState([]);
  const loadSearches = useCallback(() => {
    findWorkApi.searches(creatorId).then((r) => setSearches(r.saved_searches)).catch(() => {});
    findWorkApi.alerts(creatorId).then((r) => setAlerts(r.alerts)).catch(() => {});
  }, [creatorId]);
  useEffect(() => { loadSearches(); findWorkApi.recent(creatorId).then((r) => setRecent(r.recent)).catch(() => {}); }, [creatorId, loadSearches]);
  const lastRecorded = useRef("");
  useEffect(() => {
    if (!data || !view.q || feed.pending) return undefined;
    const key = `${kind}|${query}`;
    if (lastRecorded.current === key) return undefined;
    const t = setTimeout(() => { lastRecorded.current = key; findWorkApi.addRecent(creatorId, view.q, object).then((r) => setRecent(r.recent)).catch(() => {}); }, 1500);
    return () => clearTimeout(t);
  }, [data, view.q, feed.pending, kind, query, creatorId, object]);
  const saveSearch = useCallback(async (alertsOn = false) => {
    const label = view.q || view.chips.map((c) => chipLabel(c, chipCtx)).join(", ") || (kind === "events" ? "All events" : "All briefs");
    try {
      await findWorkApi.createSearch(creatorId, { name: label.slice(0, 80), filters: object, ...(sort ? { sort } : {}), alerts_enabled: alertsOn });
      say(alertsOn ? "Saved. New matches show in Saved searches." : "Search saved.");
      loadSearches();
    } catch (e) { say(e.message, "bad"); }
  }, [view, chipCtx, kind, creatorId, object, sort, say, loadSearches]); // eslint-disable-line react-hooks/exhaustive-deps
  const openSearch = useCallback((s) => {
    const f = fromFilterObject(s.filters);
    setAdvDraft(f.adv);
    startTransition(() => setSp(toSearchParams(filterObject(f), { tab: f.kind, sort: s.sort })));
    if (s.id) findWorkApi.alertsSeen(creatorId, s.id).then(loadSearches).catch(() => {});
  }, [setSp, creatorId, loadSearches]);

  // ---------------------------------------------------------------- infinite scroll
  const sentinel = useInView(() => feed.loadMore(), { rootMargin: "800px", once: false, root: scroller, enabled: isFeed && data?.next_offset != null && !feed.more, refresh: data?.items?.length });

  // Rails (wide screens only). Left: profile boosts, saved searches, pipeline. Right: closing soon, events this week.
  const closingQ = useMemo(() => apiQuery({ kind: "briefs", hide_applied: true }, "deadline", 0, 3), []);
  const weekQ = useMemo(() => apiQuery({ kind: "events", date_days: 7 }, "soonest", 0, 3), []);
  const closing = useFeed(creatorId, closingQ, { enabled: wide });
  const week = useFeed(creatorId, weekQ, { enabled: wide });
  const boosts = useMemo(() => {
    const out = [];
    const plat = (data?.options?.platform || []).filter((o) => kind === "briefs" && viewer.platforms && !(o.value in viewer.platforms)).sort((a, b) => b.count - a.count)[0];
    if (plat) out.push({ text: `Connect ${plat.label[0].toUpperCase()}${plat.label.slice(1)} to unlock ${plat.count} brief${plat.count === 1 ? "" : "s"}`, to: "/creator/profile" });
    if (viewer.genres && !viewer.genres.length) out.push({ text: "Add genres to see briefs in your niche first", to: "/creator/profile" });
    if (viewer.verified === false) out.push({ text: "Get verified to join walk-in events", to: "/creator/profile" });
    return out;
  }, [data?.options, viewer, kind]);
  const appRows = apps.data?.applications || [];
  const pipeline = { saved: data?.tabs?.saved, applied: appRows.filter((a) => a.status === "applied").length, shortlisted: appRows.filter((a) => a.status === "applied" && a.shortlisted_at).length };

  const counts = data?.tabs || {};
  const activeCount = view.chips.length + advCount(view.adv);

  return (
    <div ref={attach} className="@container -mx-6 -my-8 min-h-full px-3 pb-16 sm:px-6">
      {/* Pinned while the feed scrolls: the search, the bar under it (tabs, quick filters, chips, sort) and both side rails.
          Rails only scroll inside themselves if the window is too short to show them whole. */}
      <div className="sticky top-0 z-40 h-0"><PinnedBlur side="top" height={16} /></div>
      <header className="sticky top-0 z-30 -mx-3 h-[60px] bg-surface/95 px-3 pt-3 backdrop-blur sm:-mx-6 sm:px-6">
        <div className="mx-auto max-w-[1280px]">
          <SearchBox value={text} onChange={setText} onSubmit={submitText} kind={kind} recent={recent} onPickRecent={(r) => openSearch({ filters: { ...r.filters, q: r.q }, id: null })} onClearRecent={() => findWorkApi.clearRecent(creatorId).then(() => setRecent([])).catch(() => {})} />
        </div>
        <div className="absolute inset-x-0 bottom-0 h-0.5 overflow-hidden" aria-hidden="true">{(feed.pending || feed.more) && isFeed && <div key={query} className="fw-progress h-full w-full bg-accent" />}</div>
      </header>

      <div className="mx-auto grid max-w-[1280px] gap-6 pt-1 @min-[960px]:grid-cols-[220px_minmax(0,1fr)_260px]">
        <aside className="hidden pt-3 @min-[960px]:block" aria-label="Shortcuts">
          <div className="space-y-5 sticky top-[72px] max-h-[calc(100dvh-12rem)] overflow-y-auto overscroll-contain pb-2">
            <LeftRail boosts={boosts}
              searches={searches} alerts={alerts} onOpenSearch={openSearch} pipeline={pipeline} onTab={setTab}
              onDeleteSearch={(s) => findWorkApi.deleteSearch(creatorId, s.id).then(loadSearches).catch((e) => say(e.message, "bad"))}
              onDuplicateSearch={(s) => findWorkApi.duplicateSearch(creatorId, s.id).then(loadSearches).catch((e) => say(e.message, "bad"))}
              onAlerts={(s) => findWorkApi.toggleAlerts(creatorId, s.id, !s.alerts_enabled).then(loadSearches).catch((e) => say(e.message, "bad"))} />
          </div>
        </aside>

        <section className="mx-auto w-full min-w-0 max-w-[680px]" aria-label={tab === "applied" ? "My applications" : tab === "saved" ? "Saved" : kind === "events" ? "Events" : "Briefs"}>
          <div ref={tabRow} className="sticky top-[60px] z-20 -mx-1 mb-6 space-y-2 bg-surface/95 px-1 pb-2 pt-2 backdrop-blur">
            <PinnedBlur />
            <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 top-full h-6 backdrop-blur-[5px] [mask-image:linear-gradient(to_bottom,black,transparent)] [-webkit-mask-image:linear-gradient(to_bottom,black,transparent)]" />
            <Tabs tab={tab} counts={counts} onChange={setTab} />
            {isFeed && <QuickFilters kind={kind} chips={view.chips} setChip={setChip} options={options} onAll={() => setPanel(true)} activeCount={activeCount} />}
            {isFeed && <AppliedChips chips={view.chips} ctx={chipCtx} onRemove={(id) => setChip(id, undefined)} onClear={clearAll} onToggleMode={toggleMode} />}
            {isFeed && (
              <div className="flex h-8 items-center gap-3 text-xs text-muted">
                <span aria-live="polite" className="min-w-0 flex-1 truncate">{data && data.kind === kind ? `${data.total} ${kind === "events" ? "event" : "brief"}${data.total === 1 ? "" : "s"}` : ""}</span>
                <label className="flex items-center gap-1.5" title="Flexible also shows items that miss one filter or don't say">
                  <input type="checkbox" className="accent-ink" checked={!view.strict} onChange={(e) => write({ strict: !e.target.checked })} />Flexible
                </label>
                <label className="flex items-center gap-1.5">Sort
                  <Select value={sort || sorts.find((s) => s.default)?.key || ""} disabled={!sorts.length} onChange={(e) => write({}, { sort: e.target.value })} className="h-8 w-40 rounded-lg border border-line bg-white px-2 text-xs text-ink">
                    {sorts.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                  </Select>
                </label>
              </div>
            )}
          </div>
          {isFeed ? (
            <FeedList kind={kind} feed={feed} viewer={viewer} creatorId={creatorId} can={can} busy={busy} compare={compare}
              handlers={{ onSave, onApply, onCompare, onOpen, onHide, onNotInterested, onShare, onPrefetch, onJoin, onLeave }}
              empty={<FeedEmpty kind={kind} data={data} view={view} chipCtx={chipCtx} options={options} viewer={viewer} write={write} setChip={setChip} clearAll={clearAll} saveSearch={saveSearch} />}
              banners={<Banners kind={kind} data={data} view={view} viewer={viewer} write={write} />}
              end={<p className="py-6 text-center text-sm text-muted">You're all caught up · <button type="button" onClick={() => saveSearch(false)} className="font-medium text-accent">Save this search</button></p>}
              sentinel={sentinel} />
          ) : tab === "saved" ? (
            <SavedTab list={saved} viewer={viewer} creatorId={creatorId} can={can} busy={busy} compare={compare}
              handlers={{ onSave, onApply, onCompare, onOpen, onHide, onNotInterested, onShare, onPrefetch, onJoin, onLeave }} />
          ) : (
            <ApplicationsTab list={apps} creatorId={creatorId} can={can} say={say} onOpen={onOpen} />
          )}
        </section>

        <aside className="hidden pt-3 @min-[960px]:block" aria-label="Highlights">
          <div className="sticky top-[72px] max-h-[calc(100dvh-12rem)] overflow-y-auto overscroll-contain pb-2">
            <RightRail closing={wide ? closing.data?.items ?? null : []} events={wide ? week.data?.items ?? null : []} onOpen={(i) => onOpen(i)} />
          </div>
        </aside>
      </div>

      {compare.length > 0 && (
        <div className="fixed inset-x-3 bottom-4 z-40 mx-auto flex max-w-md items-center gap-3 rounded-xl border border-line bg-white px-4 py-2.5 shadow-lg">
          <GitCompareArrows size={16} className="text-accent" /><span className="flex-1 text-sm">{compare.length} of 3 selected</span>
          <Button size="sm" variant="ghost" onClick={() => setCompare([])}>Clear</Button>
          <Button size="sm" disabled={compare.length < 2} onClick={() => setCompareOpen(true)}>Compare</Button>
          {compare.length < 2 && <span className="sr-only">Pick at least 2 briefs to compare.</span>}
        </div>
      )}
      {compareOpen && compare.length >= 2 && <CompareHost items={compare} onClose={() => setCompareOpen(false)} />}

      <FiltersPanel open={panel} onClose={() => setPanel(false)} entries={entries} filters={panelChips} setFilter={panelSet} toggleMode={toggleMode}
        search={{ options, limits: catalogOptions?.limits || {}, currency: "INR", can: { advanced: true } }} count={data?.total} pending={feed.pending}
        adv={advDraft} setAdv={setAdv} onClear={clearAll} catalog={catalog}
        strict={view.strict} />

      <Suspense fallback={null}>
        {applying && <ApplySheet creatorId={creatorId} brief={applying} onClose={() => setApplying(null)} onSent={onSent} />}
        {detailType === "briefs" && <BriefDetail creatorId={creatorId} id={detailId} viewer={viewer} onClose={closeDetail} onApply={onApply} onOpen={(i) => onOpen(i)} />}
        {detailType === "events" && <EventDetail creatorId={creatorId} id={detailId} onClose={closeDetail} onJoin={onJoin} onLeave={onLeave} can={can} />}
      </Suspense>
      <FeedToast toast={toast} onClose={closeToast} />
    </div>
  );
}

function CompareHost({ items, onClose }) {
  const rows = compareRows(items, FMT);
  return (
    <Suspense fallback={null}>
      <CompareModal title={`Compare ${items.length} briefs`} columns={items.map((b) => ({ id: b.id, name: b.title, sub: b.brand?.name }))} rows={rows} onClose={onClose}
        note="Pay per deliverable divides the pay per creator by the number of pieces. Fit uses your profile, rates and calendar." />
    </Suspense>
  );
}

function FeedList({ kind, feed, viewer, creatorId, can, busy, compare, handlers, empty, banners, end, sentinel }) {
  const data = feed.data;
  if (feed.status === "error" && !data) return <Empty title="The feed could not load" text={feed.error} action={<Button size="sm" onClick={feed.retry}>Try again</Button>} />;
  const Skeleton = kind === "events" ? EventCardSkeleton : FeedCardSkeleton;
  if (!data) return <div className="space-y-4" aria-busy="true" aria-label="Loading">{[0, 1, 2, 3].map((i) => <Skeleton key={i} />)}</div>;
  // While a new tab or filter loads, the old cards stay (dimmed), whatever their type.
  const items = data.items;
  return (
    <div className={cn("space-y-4", feed.pending && "fw-dim")} aria-busy={feed.pending}>
      {!feed.pending && banners}
      {data.kind === kind && items.length === 0 ? empty : items.map((item) => (item.type === "event"
        ? <EventCard key={item.id} item={item} creatorId={creatorId} can={can} busy={!!busy[item.id]} onJoin={handlers.onJoin} onLeave={handlers.onLeave} onSave={handlers.onSave} onOpen={handlers.onOpen} onPrefetch={handlers.onPrefetch} />
        : <BriefCard key={item.id} item={item} viewer={viewer} creatorId={creatorId} can={can} compared={compare.some((c) => c.id === item.id)} compareFull={compare.length >= 3}
          onSave={handlers.onSave} onApply={handlers.onApply} onCompare={handlers.onCompare} onOpen={handlers.onOpen} onHide={handlers.onHide} onNotInterested={handlers.onNotInterested} onShare={handlers.onShare} onPrefetch={handlers.onPrefetch} />))}
      {feed.more && [0, 1].map((i) => <Skeleton key={`more-${i}`} />)}
      {data.next_offset != null ? <div ref={sentinel} className="h-px" aria-hidden="true" /> : items.length > 0 && end}
      {feed.error && data && <p className="text-center text-xs text-bad">{feed.error} <button type="button" onClick={feed.retry} className="text-accent">Retry</button></p>}
    </div>
  );
}

function Banners({ kind, data, view, viewer, write }) {
  if (!data) return null;
  const out = [];
  if (data.ineligible?.count) {
    const p = data.ineligible.platform;
    out.push(<div key="inel" className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-white px-4 py-3 text-sm">
      <span className="flex-1">{data.ineligible.count} brief{data.ineligible.count === 1 ? "" : "s"} need {FMT.compact(data.ineligible.min_followers)}+ {p ? p[0].toUpperCase() + p.slice(1) : ""} followers.</span>
      <Link to="/creator/profile" className="font-medium text-accent">{p && !(p in (viewer.platforms || {})) ? `Connect ${p[0].toUpperCase() + p.slice(1)}` : "Update your platforms"}</Link></div>);
  }
  if (data.no_data?.count > 0 && data.no_data.filters.length) {
    const f = data.no_data.filters[0];
    const chip = chipForServerId(view.chips, f);
    const include = () => (chip?.id === "genre" ? write({ chips: view.chips.map((c) => (c.id === "genre" ? { ...c, value: { ...c.value, none: true } } : c)) }) : write({ strict: false }));
    out.push(<div key="nodata" className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-soft px-4 py-3 text-sm">
      <span className="flex-1">{data.no_data.count} {kind === "events" ? "event" : "brief"}{data.no_data.count === 1 ? "" : "s"} {NO_DATA_TEXT[f] || "don't say"}.</span>
      <button type="button" onClick={include} className="font-medium text-accent">Include them</button></div>);
  }
  return out.length ? <div className="space-y-2">{out}</div> : null;
}

function FeedEmpty({ kind, data, view, chipCtx, options, write, setChip, clearAll, saveSearch }) {
  const noun = kind === "events" ? "events" : "briefs";
  const niche = nicheSuggestion(view.chips, options);
  if (niche && data.total === 0) {
    const picked = (view.chips.find((c) => c.id === "genre")?.value?.include || []).map((g) => options.genre?.find((o) => o.value === g)?.label || g).join(", ");
    return <Empty title={`No ${picked} ${noun}`} text={`${niche.count} in ${niche.label}.`} action={<div className="flex flex-wrap justify-center gap-2">
      <Button size="sm" onClick={() => setChip("genre", { include: [niche.value], exclude: [], mode: "any", none: false })}>Show {niche.label}</Button>
      <Button size="sm" variant="secondary" onClick={() => saveSearch(true)}>Alert me</Button></div>} />;
  }
  if (data.blocker || view.chips.length) {
    const chip = data.blocker && chipForServerId(view.chips, data.blocker.id);
    return <NoMatch noun={noun} blocker={data.blocker} label={chip ? chipLabel(chip, chipCtx) : ""} strict={view.strict}
      text={data.blocker ? `${blockerText(data.blocker, view.chips, chipCtx)}.` : undefined} relaxLabel="Relax" flexibleLabel="Flexible"
      onRelax={() => chip && setChip(chip.id, undefined)} onFlexible={() => write({ strict: false })} onClear={clearAll} />;
  }
  return <Empty title={`No open ${noun} right now`} text="New ones show here as brands publish them." action={<Button size="sm" variant="secondary" onClick={() => saveSearch(true)}>Alert me</Button>} />;
}

function SavedTab({ list, viewer, creatorId, can, busy, compare, handlers }) {
  if (list.error && !list.data) return <Empty title="Saved items could not load" text={list.error} action={<Button size="sm" onClick={list.reload}>Try again</Button>} />;
  if (!list.data) return <div className="space-y-4">{[0, 1].map((i) => <FeedCardSkeleton key={i} />)}</div>;
  const briefs = list.data.items || [];
  const events = list.data.events || [];
  if (!briefs.length && !events.length) return <Empty title="Nothing saved yet" text="Tap the bookmark on a brief or an event to keep it here." />;
  return (
    <div className="space-y-4">
      {events.length > 0 && <h2 className="text-[13px] font-semibold text-muted">Events</h2>}
      {events.map((item) => <EventCard key={item.id} item={item} creatorId={creatorId} can={can} busy={!!busy[item.id]} onJoin={handlers.onJoin} onLeave={handlers.onLeave} onSave={handlers.onSave} onOpen={handlers.onOpen} onPrefetch={handlers.onPrefetch} />)}
      {briefs.length > 0 && events.length > 0 && <h2 className="pt-2 text-[13px] font-semibold text-muted">Briefs</h2>}
      {briefs.map((item) => <BriefCard key={item.id} item={item} viewer={viewer} creatorId={creatorId} can={can} compared={compare.some((c) => c.id === item.id)} compareFull={compare.length >= 3}
        onSave={handlers.onSave} onApply={handlers.onApply} onCompare={handlers.onCompare} onOpen={handlers.onOpen} onHide={handlers.onHide} onNotInterested={handlers.onNotInterested} onShare={handlers.onShare} onPrefetch={handlers.onPrefetch} />)}
    </div>
  );
}

function ApplicationsTab({ list, creatorId, can, say, onOpen }) {
  const [busy, setBusy] = useState(null);
  if (list.error && !list.data) return <Empty title="Applications could not load" text={list.error} action={<Button size="sm" onClick={list.reload}>Try again</Button>} />;
  if (!list.data) return <div className="space-y-3">{[0, 1, 2].map((i) => <div key={i} className="fw-shimmer h-28 rounded-2xl" />)}</div>;
  const rows = list.data.applications || [];
  if (!rows.length) return <Empty title="No applications yet" text="Apply to a brief and follow it here: Applied, Shortlisted, then Accepted or Not selected." />;
  const withdraw = async (a) => {
    setBusy(a.id);
    const before = a.status;
    list.patch((d) => ({ ...d, applications: d.applications.map((x) => (x.id === a.id ? { ...x, status: "withdrawn", withdrawn_at: new Date().toISOString() } : x)) }));
    try {
      const out = await findWorkApi.withdraw(creatorId, a.id);
      const q = queued(out);
      if (q) { list.patch((d) => ({ ...d, applications: d.applications.map((x) => (x.id === a.id ? { ...x, status: before, withdrawn_at: null } : x)) })); say(q, "warn"); }
      else { say("Application withdrawn.", "warn"); invalidateAll(); }
    } catch (e) {
      list.patch((d) => ({ ...d, applications: d.applications.map((x) => (x.id === a.id ? { ...x, status: before, withdrawn_at: null } : x)) }));
      say(e.message || "Could not withdraw", "bad");
    } finally { setBusy(null); }
  };
  return (
    <ul className="space-y-3">
      {rows.map((a) => {
        const st = a.status === "rejected" ? "not_selected" : a.status === "applied" && a.shortlisted_at ? "shortlisted" : a.status;
        return (
          <li key={a.id}>
            <article aria-labelledby={`app-${a.id}`} className="rounded-2xl border border-line bg-white p-4">
              <div className="flex items-start gap-3">
                <div className="min-w-0 flex-1">
                  <h3 id={`app-${a.id}`} className="text-[15px] font-semibold"><button type="button" onClick={() => a.brief && onOpen(a.brief)} className="text-left hover:underline">{a.brief_title}</button></h3>
                  <p className="text-xs text-muted">{a.organization_name}{a.proposed_rate ? ` · Your rate ${money(a.proposed_rate, a.currency)}` : ""}{a.brief ? ` · Pays ${money(a.brief.pay_per_creator, a.brief.currency)} per creator` : ""}</p>
                </div>
                <StatusChip tone={STATUS_TONE[st]}>{STATUS_LABEL[st]}</StatusChip>
              </div>
              <ol className="mt-3 flex items-center gap-2 text-[11px]" aria-label="Status timeline">
                {timeline(a).map((s, i, all) => (
                  <li key={s.key} className="flex flex-1 items-center gap-2">
                    <span className={cn("flex size-5 shrink-0 items-center justify-center rounded-full border text-[10px]", s.done ? (s.bad ? "border-bad bg-bad text-white" : "border-accent bg-accent text-white") : "border-line text-faint")}>{s.done ? "✓" : i + 1}</span>
                    <span className={cn("min-w-0", s.done ? "text-ink" : "text-faint", s.skipped && "line-through")}>{s.label}{s.at ? <span className="block text-faint">{new Date(s.at).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}</span> : null}</span>
                    {i < all.length - 1 && <span className="h-px flex-1 bg-line" />}
                  </li>
                ))}
              </ol>
              {a.status === "applied" && (
                <div className="mt-3 flex items-center gap-2 border-t border-line pt-3">
                  <Button size="sm" variant="secondary" disabled={!can.withdraw.ok || busy === a.id} onClick={() => withdraw(a)}>{busy === a.id ? "Withdrawing…" : "Withdraw"}</Button>
                  {!can.withdraw.ok && <span className="text-xs text-muted">{can.withdraw.reason}</span>}
                </div>
              )}
              {a.status === "accepted" && a.thread_id && <Link to={`/creator/inbox/${a.thread_id}`} className="mt-3 inline-block text-xs font-medium text-accent">Open chat →</Link>}
            </article>
          </li>
        );
      })}
    </ul>
  );
}
