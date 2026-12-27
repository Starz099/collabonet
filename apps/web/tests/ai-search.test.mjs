import assert from "node:assert/strict";
import test from "node:test";
import { mergeChips, objectFrom, readAnswer } from "../src/lib/aiSearch.js";
import { fromFilterObject } from "../src/lib/discover.js";
import { fromFilterObject as fromFindWork } from "../src/features/findwork/model.js";

const keyword = (q) => ({ q, filters: {}, preferred: [] });

test("anything but a well-formed answer is a keyword search of the typed text", () => {
  for (const bad of [null, undefined, 7, "x", [], {}, { q: 1, filters: {} }, { q: "a", filters: [] }, { q: "a" }]) {
    assert.deepEqual(readAnswer(bad, "  food creators  "), keyword("food creators"));
  }
  assert.equal(readAnswer(null, "x".repeat(300)).q.length, 120);
  assert.deepEqual(readAnswer(null, undefined), keyword(""));
});

test("a good answer keeps its search text and filters; ranking ids need filters", () => {
  const answer = { q: " riya ", filters: { genre: ["fitness"] }, preferred: ["genre", 3, null], intent: "hybrid", unmatched: ["x"] };
  assert.deepEqual(readAnswer(answer, "riya fitness"), { q: "riya", filters: { genre: ["fitness"] }, preferred: ["genre"] });
  assert.deepEqual(readAnswer({ q: "riya", filters: {}, preferred: ["genre"] }, "riya"), keyword("riya"));
});

test("the answer never carries a word about how the text was read", () => {
  const out = readAnswer({ q: "", filters: { city: ["Mumbai"] }, preferred: [], intent: "filters", model: "m", unmatched: ["z"] }, "t");
  assert.deepEqual(Object.keys(out).sort(), ["filters", "preferred", "q"]);
});

test("interpreted filters become ordinary Discover chips, the same as filters set by hand", () => {
  const answer = readAnswer({ q: "", filters: { genre: ["food"], city: ["Mumbai"], min_followers: 50000, max_followers: 200000 }, preferred: [] }, "t");
  const read = fromFilterObject(objectFrom(answer));
  const byHand = fromFilterObject({ genre: ["food"], city: ["Mumbai"], min_followers: 50000, max_followers: 200000 });
  assert.deepEqual(read, byHand);
  assert.deepEqual(read.filters.find((c) => c.id === "followers"), { id: "followers", value: [50000, 200000], mode: "mandatory" });
  for (const chip of read.filters) assert.deepEqual(Object.keys(chip).sort(), ["id", "mode", "value"]);
});

test("a hybrid answer sets the name as search text and the description as preferred chips", () => {
  const answer = readAnswer({ q: "riya sharma", filters: { genre: ["fitness"], min_followers: 1000 }, preferred: ["genre", "followers"] }, "t");
  const read = fromFilterObject(objectFrom(answer));
  assert.equal(read.text, "riya sharma");
  assert.deepEqual(read.filters.map((c) => [c.id, c.mode]), [["genre", "preferred"], ["followers", "preferred"]]);
});

test("a name searched as typed sets no chip", () => {
  const read = fromFilterObject(objectFrom(readAnswer({ q: "Mumbai Fashion Week", filters: {}, preferred: [] }, "t")));
  assert.deepEqual(read.filters, []);
  assert.equal(read.text, "Mumbai Fashion Week");
});

test("merging replaces the chip of the same filter and keeps the rest; removing one chip removes only it", () => {
  let seed = 11;
  const next = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
  const ids = ["genre", "platform", "city", "followers", "language", "verification"];
  for (let round = 0; round < 200; round++) {
    const pick = () => ids.filter(() => next() < 0.5).map((id) => ({ id, value: [String(next())], mode: next() < 0.5 ? "preferred" : "mandatory" }));
    const current = pick(), incoming = pick();
    const merged = mergeChips(current, incoming);
    assert.deepEqual(merged.map((c) => c.id).sort(), [...new Set([...current, ...incoming].map((c) => c.id))].sort());
    for (const c of incoming) assert.deepEqual(merged.find((m) => m.id === c.id), c);
    for (const c of current) if (!incoming.some((n) => n.id === c.id)) assert.deepEqual(merged.find((m) => m.id === c.id), c);
    if (merged.length) {
      const gone = merged[Math.floor(next() * merged.length)];
      const rest = merged.filter((c) => c.id !== gone.id);
      assert.equal(rest.length, merged.length - 1);
      assert.deepEqual(rest, merged.filter((c) => c !== gone));
    }
  }
});

test("Find Work reads an answer into its chips and search text", () => {
  const answer = readAnswer({ q: "Mumbai Fashion Week", filters: { paid: "paid", online: true }, preferred: ["paid", "online"] }, "t");
  const read = fromFindWork(objectFrom(answer, { kind: "events" }));
  assert.equal(read.kind, "events");
  assert.equal(read.q, "Mumbai Fashion Week");
  assert.ok(read.chips.length >= 2 && read.chips.every((c) => c.mode === "preferred"));
  const filtersOnly = fromFindWork(objectFrom(readAnswer({ q: "", filters: { paid: "paid" }, preferred: [] }, "t"), { kind: "events" }));
  assert.equal(filtersOnly.q, "");
  assert.ok(filtersOnly.chips.every((c) => c.mode === "mandatory"));
});
