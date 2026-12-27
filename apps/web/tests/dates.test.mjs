import test from "node:test";
import assert from "node:assert/strict";
import { dayFromNow, isPastDay, isPastMoment, laterLocal, nowLocal, today, toLocalInput } from "../src/lib/dates.js";

const now = new Date(2026, 11, 27, 17, 38, 45);

test("today and dayFromNow use the local calendar day", () => {
  assert.equal(today(now), "2026-12-27");
  assert.equal(dayFromNow(1, now), "2026-12-28");
  assert.equal(dayFromNow(5, now), "2027-01-01");
});

test("a day before today is past, today and later are not, empty is not", () => {
  assert.equal(isPastDay("2026-12-26", now), true);
  assert.equal(isPastDay("2026-12-27", now), false);
  assert.equal(isPastDay("2027-01-01", now), false);
  assert.equal(isPastDay("", now), false);
});

test("a moment is past once its minute is over", () => {
  assert.equal(nowLocal(now), "2026-12-27T17:38");
  assert.equal(isPastMoment("2026-12-27T17:37", now), true);
  assert.equal(isPastMoment("2026-12-27T17:38", now), false);
  assert.equal(isPastMoment("2026-12-27T18:00", now), false);
  assert.equal(isPastMoment("", now), false);
});

test("datetime-local helpers", () => {
  assert.equal(toLocalInput(""), "");
  assert.equal(toLocalInput("not a date"), "");
  assert.equal(laterLocal("2026-12-27T10:00", "2026-12-28T09:00"), "2026-12-28T09:00");
  assert.equal(laterLocal("2026-12-27T10:00", ""), "2026-12-27T10:00");
});
