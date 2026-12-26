import test from "node:test";
import assert from "node:assert/strict";
import {
  FILTERS, FILTER_BY_ID, apiQuery, blockerText, briefView, chipLabel, compareRows, eventView, filterObject, filtersFor, fromFilterObject,
  nicheSuggestion, parseSearchParams, rateFor, timeline, toSearchParams, advForKind, advSentence,
} from "../src/features/findwork/model.js";
import { ago, countdown, icsFor, money } from "../src/features/findwork/format.js";
import { createCache, patchItems, removeItems } from "../src/features/findwork/cache.js";

const FMT = { money, countdown: (iso) => countdown(iso, Date.parse("2027-01-01T00:00:00Z")), time: () => "6:00 pm" };

// A brief as GET /creators/{id}/opportunities returns it (the API shape, not the old store shape).
const brief = {
  id: "b1", type: "brief", title: "Winter Citrus Launch", genres: ["Food & Beverage", "Travel"], currency: "INR",
  pay_per_creator: "20000.00", required_creator_count: 5, spots_left: 3, deadline: "2027-01-07T00:00:00Z",
  deliverables: [{ position: 1, title: "Reel", quantity: 2, format: "reel", platform: "instagram" }, { position: 2, title: "Story", quantity: 1, format: "story" }],
  deliverables_summary: "2 Reels · 1 Story", my_status: null, saved: false,
  fit: { level: "good", reasons: [{ key: "genre", ok: true, text: "Genres match" }, { key: "rate", ok: false, text: "₹20,000 is below your usual rate" }] },
  eligibility: { ok: true, reasons: [] }, brand: { id: "o1", name: "Lumen", rating: "4.5", reviews: 2 },
};

test("every filter sends API parameters and none filters on the client", () => {
  for (const def of FILTERS) {
    assert.ok(def.params?.length, def.id);
    assert.ok(def.server?.length, def.id);
    assert.equal(def.test, undefined);
  }
  assert.deepEqual(filtersFor("events").map((f) => f.id).filter((id) => ["pay", "eligible"].includes(id)), []);
  assert.equal(filtersFor("events").find((f) => f.id === "has_spots").label, "Hide full");
});

test("the card renders all genres[] and the pay per creator from the API shape", () => {
  const v = briefView(brief, { genres: ["Food & Beverage"] }, FMT);
  assert.deepEqual(v.genres, [{ name: "Food & Beverage", mine: true }, { name: "Travel", mine: false }]);
  assert.equal(v.pay, "₹20,000 per creator");
  assert.equal(v.spots, "3 of 5 spots left");
  assert.equal(v.summary, "2 Reels · 1 Story");
  assert.equal(v.deadline.text, "Due in 6 days");
  assert.equal(v.fit.label, "Good fit");
  assert.ok(!JSON.stringify(v).includes("%"));
  assert.equal(v.action.type, "apply");
});

test("status replaces Apply, and a rejection never brings Apply back", () => {
  assert.deepEqual(briefView({ ...brief, my_status: "not_selected" }, {}, FMT).action.label, "Not selected");
  assert.equal(briefView({ ...brief, my_status: "shortlisted" }, {}, FMT).action.label, "Shortlisted");
  assert.equal(briefView({ ...brief, my_status: "invited" }, {}, FMT).action.link, "/creator/invites");
  const blocked = briefView({ ...brief, eligibility: { ok: false, reasons: [{ code: "followers", text: "Needs 20k Instagram followers", fix: { label: "Connect Instagram", to: "/creator/profile" } }] } }, {}, FMT);
  assert.equal(blocked.action.disabled, true);
  assert.equal(blocked.action.reason.text, "Needs 20k Instagram followers");  // shown inline, not only as a title
  assert.equal(briefView({ ...brief, my_status: "withdrawn" }, {}, FMT).action.label, "Apply again");
});

test("chips, the API object and the URL round-trip", () => {
  const chips = [
    { id: "my_genres", value: true, mode: "mandatory" },
    { id: "genre", value: { include: ["food", "travel"], exclude: ["beauty"], mode: "all", none: true }, mode: "mandatory" },
    { id: "pay", value: [15000, null], mode: "preferred" },
    { id: "deadline", value: { days: 7, from: "", to: "" }, mode: "mandatory" },
    { id: "platform", value: ["instagram"], mode: "mandatory" },
  ];
  const o = filterObject({ kind: "briefs", chips, q: " citrus ", strict: false });
  assert.deepEqual(o, {
    kind: "briefs", my_genres: true, genre: ["food", "travel"], genre_not: ["beauty"], genre_mode: "all", genre_none: true,
    pay_min: 15000, deadline_days: 7, platform: ["instagram"], hide_applied: true, q: "citrus", preferred: ["pay"], strict: false,
  });
  const sp = toSearchParams(o, { tab: "briefs", sort: "pay" });
  const back = parseSearchParams(new URLSearchParams(sp.toString()));
  assert.equal(back.tab, "briefs");
  assert.equal(back.sort, "pay");
  const view = fromFilterObject(back.object);
  assert.equal(view.strict, false);
  assert.deepEqual(filterObject(view), o);
  // hide applied is on by default; show_applied=1 turns it off
  assert.equal(parseSearchParams(new URLSearchParams("show_applied=1")).object.hide_applied, undefined);
  const q = new URLSearchParams(apiQuery(o, "pay"));
  assert.equal(q.get("kind"), "briefs");
  assert.equal(q.get("limit"), "12");
  assert.equal(q.get("hide_applied"), "true");
  assert.deepEqual(q.getAll("genre"), ["food", "travel"]);
  assert.equal(new URLSearchParams(apiQuery(o, null, 24)).get("offset"), "24");
});

test("advanced rules survive the URL, including NOT", () => {
  const adv = { op: "OR", items: [{ id: "platform", value: ["youtube"], mode: "mandatory" }, { op: "AND", items: [{ id: "genre", value: { include: ["travel"], exclude: [], mode: "any" } }] }] };
  const o = filterObject({ kind: "briefs", chips: [], adv });
  assert.deepEqual(o.advanced, { op: "OR", items: [{ platform: ["youtube"] }, { op: "AND", items: [{ genre: ["travel"] }] }] });
  const back = fromFilterObject(parseSearchParams(toSearchParams(o)).object);
  assert.deepEqual(filterObject(back).advanced, o.advanced);

  const negated = { op: "AND", negate: true, items: [
    { id: "eligible", value: true, mode: "mandatory", negate: true },
    { op: "OR", negate: true, items: [{ id: "platform", value: ["youtube"], mode: "mandatory" }, { id: "worked_with", value: true, mode: "mandatory", negate: true }] },
  ] };
  const out = filterObject({ kind: "briefs", chips: [], adv: negated }).advanced;
  assert.deepEqual(out, { op: "AND", negate: true, items: [
    { eligible: true, negate: true },
    { op: "OR", negate: true, items: [{ platform: ["youtube"] }, { worked_with: true, negate: true }] },
  ] });
  const back2 = fromFilterObject(parseSearchParams(toSearchParams({ kind: "briefs", advanced: out })).object);
  assert.deepEqual(filterObject(back2).advanced, out);
});

test("advForKind drops conditions of the other kind before they reach the URL", () => {
  const rule = { op: "AND", items: [
    { id: "eligible", value: true, mode: "mandatory" },
    { op: "OR", items: [{ id: "platform", value: ["youtube"], mode: "mandatory" }, { id: "can_join", value: true, mode: "mandatory" }] },
  ] };
  const events = advForKind(rule, "events");
  assert.deepEqual(events, { op: "AND", items: [{ op: "OR", items: [{ id: "platform", value: ["youtube"], mode: "mandatory" }, { id: "can_join", value: true, mode: "mandatory" }] }] });
  assert.deepEqual(advForKind({ op: "AND", items: [{ id: "eligible", value: true, mode: "mandatory" }] }, "events"), { op: "AND", items: [] });
  assert.deepEqual(advForKind(events, "briefs"), { op: "AND", items: [
    { op: "OR", items: [{ id: "platform", value: ["youtube"], mode: "mandatory" }] },
  ] });
  // The URL never carries a brief-only leaf in an event rule.
  const view = fromFilterObject({ kind: "events", advanced: { op: "AND", items: [{ eligible: true }, { platform: ["youtube"] }] } });
  assert.deepEqual(view.adv, { op: "AND", items: [{ id: "platform", value: ["youtube"], mode: "mandatory" }] });
});

test("advSentence reads the rule in plain language", () => {
  const ctx = { options: {}, money: (n) => money(n), kind: "briefs" };
  const rule = { op: "AND", items: [
    { id: "eligible", value: true, mode: "mandatory" },
    { op: "OR", items: [{ id: "pays_rate", value: true, mode: "mandatory" }, { id: "worked_with", value: true, mode: "mandatory" }] },
  ] };
  assert.equal(advSentence(rule, ctx), "Eligible for me and (Pays at least my rate or Brands I've worked with)");
  assert.equal(advSentence({ op: "AND", items: [{ id: "platform", value: ["youtube"], mode: "mandatory", negate: true }] }, ctx), "not Platform: youtube");
  assert.equal(advSentence({ op: "OR", negate: true, items: [{ id: "eligible", value: true }, { id: "no_clash", value: true }] }, ctx), "not (Eligible for me or No calendar clash)");
  assert.equal(advSentence({ op: "AND", items: [{ id: "pay", value: [null, null], mode: "mandatory" }] }, ctx), "");
});

test("chip labels, the blocker and the niche suggestion", () => {
  const options = { genre: [{ value: "baking", label: "Baking", count: 0 }, { value: "food", label: "Food", count: 14 }], deadline: [{ value: "7", label: "This week" }] };
  const ctx = { options, money: (n) => money(n), kind: "briefs" };
  const chips = [{ id: "pay", value: [50000, null], mode: "mandatory" }, { id: "genre", value: { include: ["baking"], exclude: [] }, mode: "mandatory" }];
  assert.equal(chipLabel(chips[0], ctx), "Pay per creator ≥ ₹50,000");
  assert.equal(chipLabel({ id: "deadline", value: { days: 7 } }, ctx), "Deadline: This week");
  assert.equal(blockerText({ id: "pay", gain: 12 }, chips, ctx), 'Removing "Pay per creator ≥ ₹50,000" shows 12 briefs');
  assert.deepEqual(nicheSuggestion(chips, options), { value: "food", label: "Food", count: 14 });
  assert.equal(FILTER_BY_ID.brand.server.includes("brand_not"), true);
});

test("event view: date block, spots, waitlist when full, clash", () => {
  const e = { id: "e1", type: "event", starts_at: "2027-06-12T12:30:00Z", ends_at: "2027-06-12T15:30:00Z", capacity: 40, spots_left: 28, city: "Mumbai",
    is_paid: false, requires_approval: true, my_status: null, eligibility: { ok: true, reasons: [] }, fit: { reasons: [{ key: "clash", ok: false, text: "Clashes with your calendar" }] } };
  const v = eventView(e, FMT);
  assert.equal(v.spots.text, "12 of 40 spots");
  assert.equal(v.approval, "Host approves");
  assert.equal(v.clash, "Clashes with your calendar");
  assert.equal(v.action.type, "join");
  const full = eventView({ ...e, spots_left: 0, eligibility: { ok: false, reasons: [{ code: "full", text: "Full" }] } }, FMT);
  assert.equal(full.action.type, "waitlist");
  assert.equal(full.action.disabled, false);
  assert.equal(eventView({ ...e, my_status: "joined" }, FMT).action.label, "Spot confirmed");
  const unverified = eventView({ ...e, eligibility: { ok: false, reasons: [{ code: "verification", text: "Verified creators only", fix: { label: "Get verified", to: "/x" } }] } }, FMT);
  assert.equal(unverified.eligibility.fix.label, "Get verified");
});

test("compare rows and the application timeline", () => {
  const rows = compareRows([brief, { ...brief, id: "b2", pay_per_creator: "9000", deliverables: [] }], FMT);
  assert.deepEqual(rows.map((r) => r.label), ["Pay per creator", "Pay per deliverable", "Workload", "Deadline", "Fit", "Brand rating", "Spots"]);
  assert.equal(rows[1].cells[0], "₹6,667");
  assert.equal(rows[1].cells[1], "No deliverables listed");
  const t = timeline({ status: "rejected", created_at: "x", decided_at: "y", shortlisted_at: null });
  assert.deepEqual(t.map((s) => s.label), ["Applied", "Shortlisted", "Not selected"]);
  assert.equal(t[1].skipped, true);
  assert.equal(t[2].bad, true);
});

test("rates prefill from the rate card and stay empty when there is none", () => {
  const rates = [{ platform: "instagram", deliverable_type: "reel", amount: "8000", currency: "INR" }, { platform: "instagram", deliverable_type: "story", amount: "2500", currency: "INR" }];
  assert.equal(rateFor(rates, { format: "reel", platform: "instagram" }, "INR"), 8000);
  assert.equal(rateFor(rates, { title: "Story set", platform: "instagram" }, "INR"), 2500);
  assert.equal(rateFor(rates, { format: "video", platform: "youtube" }, "INR"), "");
  assert.equal(rateFor([], { format: "reel" }, "INR"), ""); // no 30000 fallback
});

test("formatting", () => {
  assert.equal(money("20000.00", "INR"), "₹20,000");
  assert.equal(money(120000, "INR"), "₹1,20,000");
  const now = Date.parse("2027-01-01T00:00:00Z");
  assert.equal(ago("2026-12-30T00:00:00Z", now), "2d");
  assert.equal(countdown("2027-01-02T12:00:00Z", now).urgent, true);
  assert.equal(countdown("2027-01-10T00:00:00Z", now).urgent, false);
  assert.equal(countdown(null).text, "No deadline");
  const ics = icsFor({ id: "e1", title: "Launch, party", starts_at: "2027-06-12T12:30:00Z", ends_at: "2027-06-12T15:30:00Z", city: "Mumbai", venue_name: "Taproom" });
  assert.match(ics, /DTSTART:20270612T123000Z/);
  assert.match(ics, /SUMMARY:Launch\\, party/);
});

test("the cache serves fresh, then stale, and patches every page", () => {
  let t = 0;
  const cache = createCache({ ttl: 60000, now: () => t });
  cache.set("q1", { items: [{ id: "a", saved: false }, { id: "b" }], total: 2 });
  assert.equal(cache.get("q1").fresh, true);
  t = 61000;
  assert.equal(cache.get("q1").fresh, false);
  cache.update((d) => patchItems(d, "a", { saved: true }));
  const d = cache.get("q1").data;
  assert.equal(d.items[0].saved, true);
  const untouched = patchItems(d, "zzz", { saved: true });
  assert.equal(untouched, d); // no change keeps the same object, so memoised cards do not re-render
  assert.equal(removeItems(d, (i) => i.id === "b").total, 1);
  cache.scroll("q1", 420);
  assert.equal(cache.get("q1").scrollY, 420);
});
