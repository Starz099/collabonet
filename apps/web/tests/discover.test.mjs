import test from "node:test";
import assert from "node:assert/strict";
import {
  FILTERS, FILTER_BY_ID, entriesFor, filterLabel, filterObject, fromFilterObject, lockedFor, parseQuery, paramsOf, toQuery, campaignFilters,
} from "../src/lib/discover.js";

const options = {
  genre: [{ value: "food", label: "Food & Beverage" }, { value: "travel", label: "Travel" }],
  platform: [{ value: "instagram", label: "Instagram" }, { value: "youtube", label: "YouTube" }],
  city: [{ value: "Mumbai", label: "Mumbai" }],
  language: [{ value: "hi", label: "Hindi" }],
  verification: [{ value: "verified", label: "Verified identity" }],
  joined: [{ value: "30", label: "Last 30 days" }],
  format: [{ value: "reel", label: "reel" }],
};

test("every filter sends an API parameter and has no client-side test function", () => {
  assert.ok(FILTERS.length >= 20);
  for (const def of FILTERS) {
    assert.ok(def.params?.length, def.id);
    assert.equal(def.get, undefined);
    assert.equal(def.test, undefined);
  }
});

test("chips become one filter object and come back the same", () => {
  const live = [
    { id: "genre", value: ["food", "travel"], mode: "mandatory" },
    { id: "platform", value: ["instagram"], mode: "preferred" },
    { id: "followers", value: [10000, null], mode: "mandatory" },
    { id: "joined", value: 30, mode: "mandatory" },
    { id: "er", value: [4.5, 6], mode: "mandatory" },
    { id: "rate", value: { format: "reel", max: 5000 }, mode: "mandatory" },
  ];
  const object = filterObject({ live, text: " coffee ", strict: false, excludes: ["busy"], hideUnavailable: true });
  assert.deepEqual(object, {
    genre: ["food", "travel"], platform: ["instagram"], min_followers: 10000, min_er: 4.5, max_er: 6, joined_within_days: 30,
    rate_max: 5000, rate_format: "reel", q: "coffee", preferred: ["platform"], strict: false, exclude: ["busy"], hide_unavailable: true,
  });
  const page = fromFilterObject(JSON.parse(JSON.stringify(object)));
  assert.deepEqual(page.filters, live);
  assert.equal(page.text, "coffee");
  assert.equal(page.strict, false);
  assert.deepEqual(page.excludes, ["busy"]);
  assert.equal(page.hideUnavailable, true);
});

test("the query string repeats lists and carries the advanced rule as JSON", () => {
  const adv = { op: "OR", items: [{ id: "city", value: ["Mumbai"] }, { op: "AND", items: [{ id: "genre", value: ["travel"] }, { id: "platform", value: [] }] }] };
  const object = filterObject({ live: [{ id: "genre", value: ["food", "travel"], mode: "mandatory" }], adv });
  const query = toQuery(object, { tab: "available", sort: "er", limit: 12 });
  assert.deepEqual(query.getAll("genre"), ["food", "travel"]);
  assert.equal(query.get("tab"), "available");
  assert.equal(query.get("sort"), "er");
  assert.equal(query.get("limit"), "12");
  assert.deepEqual(JSON.parse(query.get("advanced")), { op: "OR", items: [{ city: ["Mumbai"] }, { op: "AND", items: [{ genre: ["travel"] }] }] });
  assert.equal(toQuery({}, { tab: "recommended" }).toString(), "");
});

test("a saved search from before the filter object still opens", () => {
  const page = fromFilterObject({ q: "", genre: "food", platform: null, city: "Pune", min_followers: 0, max_followers: null, language: "", verified_only: true });
  assert.deepEqual(page.filters.map((f) => [f.id, f.value]), [["genre", ["food"]], ["city", ["Pune"]], ["verification", ["verified"]]]);
});

test("advanced and rate filters are locked without their permission", () => {
  assert.match(lockedFor(FILTER_BY_ID.rate, { advanced: true, rates: false }), /rates/);
  assert.match(lockedFor(FILTER_BY_ID.er, { advanced: false, rates: true }), /advanced/);
  assert.equal(lockedFor(FILTER_BY_ID.genre, { advanced: false, rates: false }), "");
  const entries = entriesFor(options, { advanced: true, rates: false });
  assert.match(entries.find((e) => e.def.id === "rate").locked, /rates/);
  assert.ok(!entries.some((e) => e.def.id === "ownership"), "filters without database options are not offered");
});

test("labels use the option labels from the API", () => {
  const opts = { options, currency: "INR" };
  assert.equal(filterLabel({ id: "genre", value: ["food"] }, opts), "Genre: Food & Beverage");
  assert.equal(filterLabel({ id: "joined", value: 30 }, { ...opts, short: true }), "Last 30 days");
  assert.equal(filterLabel({ id: "er", value: [4, null] }, opts), "Engagement rate: 4%+");
  assert.equal(filterLabel({ id: "rate", value: { format: "any", max: 5000 } }, opts), "Starting-from rate (public band): Any format up to INR 5k");
  assert.deepEqual(paramsOf(FILTER_BY_ID.followers, [null, 500]), { max_followers: 500 });
});

test("a sentence becomes chips only from the option lists the API sent", () => {
  const found = parseQuery("Hindi food creators in Mumbai on Instagram, verified, under 2 lakh, 10k to 50k", options, { rates: true });
  const byId = Object.fromEntries(found.chips.map((c) => [c.id, c.value]));
  assert.deepEqual(byId.city, ["Mumbai"]);
  assert.deepEqual(byId.genre, ["food"]);
  assert.deepEqual(byId.platform, ["instagram"]);
  assert.deepEqual(byId.language, ["hi"]);
  assert.deepEqual(byId.verification, ["verified"]);
  assert.deepEqual(byId.rate, { format: "any", max: 200000 });
  assert.deepEqual(byId.followers, [10000, 50000]);
  assert.ok(found.chips.every((c) => c.mode === "preferred" && c.pending));
  assert.ok(!parseQuery("under 2 lakh", options, { rates: false }).chips.some((c) => c.id === "rate"));
  assert.deepEqual(parseQuery("family-friendly audience", options).unmatched, ["family-friendly audience"]);
});

test("campaign requirements map to option values and skip filters the database cannot run", () => {
  const chips = campaignFilters({ genre: "Food & Beverage", platforms: ["Instagram"], city: "Mumbai", per: 5000, by: "2030-01-01" }, options);
  assert.deepEqual(chips.map((c) => [c.id, c.value, c.mode]), [["genre", ["food"], "preferred"], ["platform", ["instagram"], "preferred"], ["city", ["Mumbai"], "preferred"]]);
});
