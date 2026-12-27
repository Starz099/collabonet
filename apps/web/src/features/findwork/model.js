// Find Work (creator side): the filter catalogue, chips <-> the API filter object, the URL, and the view models the
// cards render. Filtering, sorting and paging run on the server (GET /creators/{id}/opportunities with parameters);
// option lists, sorts and limits come from GET /creators/{id}/opportunities/options. Nothing here filters items.

export const TABS = ["briefs", "events", "saved", "applied"];
export const PAGE_SIZE = 12;

export const GROUPS = {
  briefs: [
    { key: "genre", label: "Genres" },
    { key: "fit", label: "Fit for me" },
    { key: "status", label: "My status" },
    { key: "pay", label: "Pay" },
    { key: "work", label: "The work" },
    { key: "time", label: "Dates" },
    { key: "requirements", label: "Requirements" },
    { key: "brand", label: "Brand" },
  ],
  events: [
    { key: "genre", label: "Genres" },
    { key: "fit", label: "Fit for me" },
    { key: "status", label: "My status" },
    { key: "time", label: "Date and time" },
    { key: "place", label: "Place" },
    { key: "terms", label: "Terms" },
    { key: "brand", label: "Brand" },
  ],
};

// kind: toggle (one boolean param), multi (a list), tri (include / exclude / any-all), range (two numbers),
// number (one number), single (one of the options), window (preset days or a date range), days (preset days).
// `server` is the registry id the API reports in blocker / no_data / missing and accepts in `preferred`.
const def = (id, label, group, kind, params, o = {}) => ({ id, label, group, kind, params, server: [id], ...o });
const BOTH = ["briefs", "events"];
const B = ["briefs"];
const E = ["events"];

export const FILTERS = [
  def("my_genres", "My genres", "genre", "toggle", ["my_genres"], { kinds: BOTH, server: ["genre"], note: "Uses the genres on your profile." }),
  def("genre", "Genre", "genre", "tri", ["genre", "genre_not", "genre_mode", "genre_none"], { kinds: BOTH, server: ["genre", "genre_not"] }),
  def("eligible", "Eligible for me", "fit", "toggle", ["eligible"], { kinds: B, note: "Follower minimum met, spots left, deadline not passed." }),
  def("can_join", "I can join", "fit", "toggle", ["can_join"], { kinds: E }),
  def("my_platforms", "My connected platforms", "fit", "toggle", ["my_platforms"], { kinds: B }),
  def("pays_rate", "Pays at least my rate", "fit", "toggle", ["pays_rate"], { kinds: B, note: "Approximate: your rate card times the deliverables." }),
  def("no_clash", "No calendar clash", "fit", "toggle", ["no_clash"], { kinds: BOTH, note: "Checks your calendar and deal due dates." }),
  def("worked_with", "Brands I've worked with", "fit", "toggle", ["worked_with"], { kinds: B }),
  def("hide_applied", "Hide applied and not selected", "status", "toggle", ["hide_applied"], { kinds: B }),
  def("status", "Status", "status", "multi", ["status"], { kinds: BOTH }),
  def("pay", "Pay per creator", "pay", "range", ["pay_min", "pay_max"], { kinds: B, unit: "currency" }),
  def("budget", "Total budget", "pay", "range", ["budget_min", "budget_max"], { kinds: B, unit: "currency" }),
  def("currency", "Currency", "pay", "multi", ["currency"], { kinds: B }),
  def("compensation", "Paid or barter", "pay", "multi", ["compensation"], { kinds: B }),
  def("platform", "Platform", "work", "multi", ["platform"], { kinds: BOTH, groupFor: { events: "terms" } }),
  def("format", "Format", "work", "multi", ["format"], { kinds: B }),
  def("workload", "Workload", "work", "multi", ["workload"], { kinds: B }),
  def("has_criteria", "Has acceptance criteria", "work", "toggle", ["has_criteria"], { kinds: B }),
  def("has_attachments", "Has attachments", "work", "toggle", ["has_attachments"], { kinds: B }),
  def("language", "Language", "work", "multi", ["language"], { kinds: B }),
  def("deadline", "Deadline", "time", "window", ["deadline_days", "deadline_from", "deadline_to"], { kinds: B, options: "deadline" }),
  def("posted", "Posted within", "time", "days", ["posted_days"], { kinds: B, options: "posted" }),
  def("first_due", "First deliverable due", "time", "days", ["first_due_days"], { kinds: B, options: "first_due" }),
  def("date", "Date", "time", "window", ["date_days", "date_from", "date_to"], { kinds: E, options: "date" }),
  def("time_of_day", "Time of day", "time", "multi", ["time_of_day"], { kinds: E }),
  def("duration", "Duration", "time", "multi", ["duration"], { kinds: E }),
  def("followers", "Follower minimum at most", "requirements", "number", ["max_required_followers"], { kinds: B, unit: "followers" }),
  def("has_spots", "Has spots", "requirements", "toggle", ["has_spots"], { kinds: BOTH, groupFor: { events: "terms" }, labelFor: { events: "Hide full" } }),
  def("city", "City", "place", "multi", ["city"], { kinds: E }),
  def("my_city", "In my city", "place", "toggle", ["my_city"], { kinds: E }),
  def("online", "Online", "place", "toggle", ["online"], { kinds: E }),
  def("paid", "Paid", "terms", "single", ["paid"], { kinds: E, choices: [{ value: "paid", label: "Paid" }, { value: "unpaid", label: "Unpaid" }] }),
  def("approval", "Joining", "terms", "single", ["approval"], { kinds: E, choices: [{ value: "instant", label: "Instant join" }, { value: "host", label: "Host approves" }] }),
  def("brand", "Brand", "brand", "tri", ["brand", "brand_not"], { kinds: BOTH, server: ["brand", "brand_not"], noMode: true }),
  def("rating", "Brand rating at least", "brand", "number", ["min_rating"], { kinds: BOTH, unit: "stars", max: 5, step: 0.5 }),
  def("pays_on_time", "Pays on time", "brand", "toggle", ["pays_on_time"], { kinds: B }),
  def("location", "Location or remote", "brand", "multi", ["location"], { kinds: B }),
];
export const FILTER_BY_ID = Object.fromEntries(FILTERS.map((f) => [f.id, f]));
export const filtersFor = (kind) => FILTERS.filter((f) => f.kinds.includes(kind)).map((f) => ({
  ...f, group: f.groupFor?.[kind] || f.group, label: f.labelFor?.[kind] || f.label,
}));

export const QUICK = {
  briefs: ["my_genres", "genre", "eligible", "platform", "pay", "deadline"],
  events: ["can_join", "genre", "date", "city", "paid", "has_spots"],
};
// First visit: "My genres" is on. Hide applied is on by default on every visit (turn it off with show_applied).
export const FIRST_VISIT_DEFAULTS = { briefs: ["my_genres"], events: [] };

// ---------------------------------------------------------------------------------------------
// value <-> API parameters
// ---------------------------------------------------------------------------------------------
const num = (v) => (v == null || v === "" ? null : Number(v));
const list = (v) => (v == null ? [] : Array.isArray(v) ? v : [v]);

export function isEmptyValue(d, v) {
  if (v == null) return true;
  if (d.kind === "toggle") return v !== true;
  if (d.kind === "multi") return !list(v).length;
  if (d.kind === "tri") return !list(v.include).length && !list(v.exclude).length;
  if (d.kind === "range") return v[0] == null && v[1] == null;
  if (d.kind === "window") return v.days == null && !v.from && !v.to;
  return v === "" || v == null;
}

export function paramsOf(d, v) {
  if (isEmptyValue(d, v)) return {};
  switch (d.kind) {
    case "toggle": return { [d.params[0]]: true };
    case "multi": return { [d.params[0]]: list(v) };
    case "number": case "days": return { [d.params[0]]: Number(v) };
    case "single": return { [d.params[0]]: v };
    case "range": return { ...(v[0] != null ? { [d.params[0]]: v[0] } : {}), ...(v[1] != null ? { [d.params[1]]: v[1] } : {}) };
    case "window": return { ...(v.days != null ? { [d.params[0]]: Number(v.days) } : {}), ...(v.from ? { [d.params[1]]: v.from } : {}), ...(v.to ? { [d.params[2]]: v.to } : {}) };
    case "tri": {
      const out = {};
      if (list(v.include).length) out[d.params[0]] = list(v.include);
      if (list(v.exclude).length) out[d.params[1]] = list(v.exclude);
      if (!d.noMode && v.mode === "all" && list(v.include).length > 1) out[d.params[2]] = "all";
      if (!d.noMode && v.none) out[d.params[3]] = true;
      return out;
    }
    default: return {};
  }
}

function valueFrom(d, o) {
  const p = d.params;
  switch (d.kind) {
    case "toggle": return o[p[0]] === true || o[p[0]] === "true" ? true : undefined;
    case "multi": return list(o[p[0]]).length ? list(o[p[0]]) : undefined;
    case "number": case "days": return o[p[0]] != null && o[p[0]] !== "" ? Number(o[p[0]]) : undefined;
    case "single": return o[p[0]] || undefined;
    case "range": { const v = [num(o[p[0]]), num(o[p[1]])]; return v[0] == null && v[1] == null ? undefined : v; }
    case "window": { const v = { days: num(o[p[0]]), from: o[p[1]] || "", to: o[p[2]] || "" }; return isEmptyValue(d, v) ? undefined : v; }
    case "tri": {
      const v = { include: list(o[p[0]]), exclude: list(o[p[1]]), mode: o[p[2]] === "all" ? "all" : "any", none: o[p[3]] === true || o[p[3]] === "true" };
      return isEmptyValue(d, v) ? undefined : v;
    }
    default: return undefined;
  }
}

// Chips are { id, value, mode }; mode "preferred" only ranks. One shape for the page, saved searches and the URL.
export const emptyAdv = () => ({ op: "AND", items: [] });
const advLive = (i) => (i.items ? advCount(i) > 0 : !isEmptyValue(FILTER_BY_ID[i.id], i.value));
export const advCount = (n) => (n?.items || []).reduce((s, i) => s + (i.items ? advCount(i) : advLive(i) ? 1 : 0), 0);

// The API rule: a leaf is its parameter object (plus `negate`), a group is { op, items, negate? }. Unfinished rows stay
// on the page and are left out of the rule the server runs.
export function advToApi(node) {
  const out = {
    op: node.op === "OR" ? "OR" : "AND",
    items: (node.items || []).filter(advLive).map((i) => (i.items ? advToApi(i) : { ...paramsOf(FILTER_BY_ID[i.id], i.value), ...(i.negate ? { negate: true } : {}) })),
  };
  if (node.negate) out.negate = true;
  return out;
}

export function advFromApi(node) {
  const negate = node.negate === true || node.negate === "true";
  return {
    op: node.op === "OR" ? "OR" : "AND",
    ...(negate ? { negate: true } : {}),
    items: (node.items || []).flatMap((i) => (i.items ? [advFromApi(i)] : chipsOf(i, null).map(({ id, value }) => ({ id, value, mode: "mandatory", ...(i.negate ? { negate: true } : {}) })))),
  };
}

// Conditions of the other kind would be a 422 from the API. Drop them (and groups left empty) before they reach the URL.
export function advForKind(node, kind) {
  if (!node || !Array.isArray(node.items)) return emptyAdv();
  const items = [];
  for (const i of node.items) {
    if (i.items) {
      const group = advForKind(i, kind);
      if (group.items.length) items.push(group);
    } else if (FILTER_BY_ID[i.id]?.kinds.includes(kind)) {
      items.push(i);
    }
  }
  return { op: node.op === "OR" ? "OR" : "AND", ...(node.negate ? { negate: true } : {}), items };
}

// A plain-language sentence for a rule: completed conditions only. Nested multi-part groups are parenthesised;
// negated groups are "not (...)" and negated conditions "not <condition>".
function advParts(node) {
  return (node.items || []).reduce((n, i) => n + (i.items ? (advParts(i) ? 1 : 0)
    : FILTER_BY_ID[i.id] && !isEmptyValue(FILTER_BY_ID[i.id], i.value) ? 1 : 0), 0);
}
export function advSentence(node, ctx = {}) {
  const parts = [];
  for (const i of node?.items || []) {
    if (i.items) {
      const inner = advSentence(i, ctx);
      if (!inner) continue;
      parts.push(!i.negate && advParts(i) > 1 ? `(${inner})` : inner);
    } else {
      const d = FILTER_BY_ID[i.id];
      if (!d || isEmptyValue(d, i.value)) continue;
      const label = chipLabel({ id: i.id, value: i.value, mode: i.mode }, ctx);
      parts.push(i.negate ? `not ${label}` : label);
    }
  }
  const text = parts.join(node?.op === "OR" ? " or " : " and ");
  if (!text) return "";
  return node?.negate ? `not (${text})` : text;
}

export function filterObject({ kind = "briefs", chips = [], q = "", strict = true, adv = null, showApplied = false }) {
  const out = { kind };
  for (const c of chips) if (FILTER_BY_ID[c.id]) Object.assign(out, paramsOf(FILTER_BY_ID[c.id], c.value));
  if (kind === "briefs" && !showApplied && !out.status) out.hide_applied = true;
  const text = q.trim();
  if (text) out.q = text.slice(0, 120);
  const preferred = [...new Set(chips.filter((c) => c.mode === "preferred").flatMap((c) => FILTER_BY_ID[c.id]?.server || []))];
  if (preferred.length) out.preferred = preferred;
  if (!strict) out.strict = false;
  if (adv && advCount(adv) > 0) out.advanced = advToApi(adv);
  return out;
}

export function chipsOf(o, kind) {
  const preferred = new Set(list(o.preferred));
  return (kind ? filtersFor(kind) : FILTERS)
    .filter((d) => d.id !== "hide_applied")
    .map((d) => ({ id: d.id, value: valueFrom(d, o), mode: d.server.some((s) => preferred.has(s)) ? "preferred" : "mandatory" }))
    .filter((c) => c.value !== undefined);
}

export function fromFilterObject(o) {
  const kind = o.kind === "events" ? "events" : "briefs";
  let adv = emptyAdv();
  if (o.advanced) { try { adv = advFromApi(typeof o.advanced === "string" ? JSON.parse(o.advanced) : o.advanced); } catch { adv = emptyAdv(); } }
  const chips = chipsOf(o, kind).filter((c) => FILTER_BY_ID[c.id]?.kinds.includes(kind));
  return { kind, chips, q: o.q || "", strict: !(o.strict === false || o.strict === "false"), adv: advForKind(adv, kind), showApplied: kind === "briefs" && !o.hide_applied };
}

// ---------------------------------------------------------------------------------------------
// URL: the API query string plus the tab. Back, refresh and shared links keep the filters.
// ---------------------------------------------------------------------------------------------
export function toSearchParams(object, { tab, sort } = {}) {
  const sp = new URLSearchParams();
  if (tab && tab !== object.kind) sp.set("tab", tab);
  for (const [key, value] of Object.entries(object)) {
    if (key === "kind") { if (value !== "briefs") sp.set("kind", value); continue; }
    if (key === "hide_applied") continue; // default on; show_applied=1 turns it off
    if (key === "advanced") { sp.set("advanced", JSON.stringify(value)); continue; }
    for (const v of list(value)) sp.append(key, String(v));
  }
  if (object.kind === "briefs" && !object.hide_applied && !object.status) sp.set("show_applied", "1");
  if (sort) sp.set("sort", sort);
  return sp;
}

const LIST_PARAMS = new Set(FILTERS.flatMap((f) => (f.kind === "multi" || f.kind === "tri" ? f.params.slice(0, f.kind === "tri" ? 2 : 1) : []))
  .concat(["preferred"]));

export function parseSearchParams(sp) {
  const o = {};
  for (const [key, value] of sp.entries()) {
    if (["tab", "sort", "show_applied"].includes(key)) continue;
    if (LIST_PARAMS.has(key)) (o[key] ||= []).push(value);
    else o[key] = value;
  }
  if (o.advanced) { try { o.advanced = JSON.parse(o.advanced); } catch { delete o.advanced; } }
  o.kind = o.kind === "events" ? "events" : "briefs";
  if (o.kind === "briefs" && sp.get("show_applied") !== "1") o.hide_applied = true;
  const tab = TABS.includes(sp.get("tab")) ? sp.get("tab") : o.kind;
  return { object: o, tab, sort: sp.get("sort") || null };
}

// The API query for one page: the filter object, the sort and the page window.
export function apiQuery(object, sort, offset = 0, limit = PAGE_SIZE) {
  const sp = toSearchParams(object, { sort });
  sp.delete("show_applied");
  sp.delete("tab");
  sp.set("kind", object.kind);
  if (object.hide_applied) sp.set("hide_applied", "true");
  sp.set("limit", String(limit));
  if (offset) sp.set("offset", String(offset));
  return sp.toString();
}

// ---------------------------------------------------------------------------------------------
// Chip labels and the blocker text
// ---------------------------------------------------------------------------------------------
const labelIn = (opts, v) => opts?.find((o) => String(o.value) === String(v))?.label ?? String(v);

export function chipLabel(chip, { options = {}, money = (n) => String(n), kind = "briefs" } = {}) {
  const d = filtersFor(kind).find((f) => f.id === chip.id) || FILTER_BY_ID[chip.id];
  const v = chip.value;
  const opts = options[d.options || d.id] || d.choices;
  switch (d.kind) {
    case "toggle": return d.label;
    case "multi": return `${d.label}: ${list(v).map((x) => labelIn(opts, x)).join(", ")}`;
    case "single": return labelIn(opts, v);
    case "days": return `${d.label}: ${labelIn(opts, v)}`;
    case "number": return `${d.label} ${d.unit === "stars" ? `${v}★` : Number(v).toLocaleString("en-IN")}`;
    case "range": {
      const f = d.unit === "currency" ? money : (n) => n;
      return v[0] != null && v[1] != null ? `${d.label}: ${f(v[0])}–${f(v[1])}` : v[0] != null ? `${d.label} ≥ ${f(v[0])}` : `${d.label} ≤ ${f(v[1])}`;
    }
    case "window": return `${d.label}: ${v.days != null ? labelIn(opts, v.days) : [v.from, v.to].filter(Boolean).join(" to ")}`;
    case "tri": {
      const inc = list(v.include).map((x) => labelIn(opts, x));
      const exc = list(v.exclude).map((x) => labelIn(opts, x));
      return [inc.length && `${inc.join(v.mode === "all" ? " + " : " or ")}`, exc.length && `not ${exc.join(", ")}`].filter(Boolean).join(", ")
        + (v.none ? " (or none given)" : "");
    }
    default: return d.label;
  }
}

// The chip behind a registry id the API names (blocker, no_data).
export const chipForServerId = (chips, id) => chips.find((c) => FILTER_BY_ID[c.id]?.server.includes(id));

export function blockerText(blocker, chips, ctx) {
  const chip = blocker && chipForServerId(chips, blocker.id);
  if (!chip) return "";
  const noun = ctx.kind === "events" ? "event" : "brief";
  return `Removing "${chipLabel(chip, ctx)}" shows ${blocker.gain} ${noun}${blocker.gain === 1 ? "" : "s"}`;
}

// "No Baking briefs. 14 in Food." The genre facet counts ignore the genre filter itself.
export function nicheSuggestion(chips, options) {
  const g = chips.find((c) => c.id === "genre");
  const picked = new Set(list(g?.value?.include));
  if (!picked.size) return null;
  const other = (options?.genre || []).filter((o) => !picked.has(o.value) && o.count > 0).sort((a, b) => b.count - a.count)[0];
  return other ? { value: other.value, label: other.label, count: other.count } : null;
}

// ---------------------------------------------------------------------------------------------
// Card view models
// ---------------------------------------------------------------------------------------------
export const STATUS_LABEL = {
  applied: "Applied", shortlisted: "Shortlisted", accepted: "Accepted", not_selected: "Not selected", withdrawn: "Withdrawn",
  invited: "Invited", joined: "Spot confirmed", pending: "Waiting for host", waitlisted: "On the waitlist",
};
export const STATUS_TONE = { applied: "info", shortlisted: "info", accepted: "ok", not_selected: "bad", withdrawn: "muted", invited: "info", joined: "ok", pending: "warn", waitlisted: "warn" };
export const FIT_LABEL = { strong: "Strong fit", good: "Good fit", stretch: "Stretch" };

export function briefView(item, viewer = {}, fmt) {
  const mine = new Set((viewer.genres || []).map((g) => g.toLowerCase()));
  const required = item.required_creator_count || 1;
  const left = item.spots_left ?? required;
  const action = item.my_status && item.my_status !== "withdrawn"
    ? { type: "status", status: item.my_status, label: STATUS_LABEL[item.my_status], tone: STATUS_TONE[item.my_status], link: item.my_status === "invited" ? "/creator/invites" : null }
    : { type: "apply", label: item.my_status === "withdrawn" ? "Apply again" : "Apply", disabled: !item.eligibility?.ok, reason: blockingReason(item.eligibility) };
  return {
    genres: (item.genres || []).map((name) => ({ name, mine: mine.has(name.toLowerCase()) })),
    pay: `${fmt.money(item.pay_per_creator, item.currency)} per creator`,
    spots: `${left} of ${required} spot${required === 1 ? "" : "s"} left`,
    deadline: fmt.countdown(item.deadline),
    summary: item.deliverables_summary || "",
    fit: { level: item.fit?.level, label: FIT_LABEL[item.fit?.level] || "", reasons: item.fit?.reasons || [] },
    action,
  };
}

export function blockingReason(eligibility) {
  const r = (eligibility?.reasons || []).find((x) => !x.soft);
  return r ? { text: r.text, fix: r.fix || null } : null;
}

export function eventView(item, fmt) {
  const start = new Date(item.starts_at);
  const end = new Date(item.ends_at);
  const confirmed = item.confirmed_count ?? (item.capacity - (item.spots_left ?? item.capacity));
  const full = (item.spots_left ?? 1) <= 0 || item.status === "full";
  const st = item.my_status;
  let action;
  if (["joined", "pending", "waitlisted"].includes(st)) action = { type: "status", status: st, label: STATUS_LABEL[st], tone: STATUS_TONE[st], leave: true };
  else if (full) action = { type: "waitlist", label: "Join waitlist", full: true, disabled: !item.eligibility?.reasons?.every((r) => r.code === "full"), reason: blockingReason({ reasons: (item.eligibility?.reasons || []).filter((r) => r.code !== "full") }) };
  else action = { type: "join", label: "Join", disabled: !item.eligibility?.ok, reason: blockingReason(item.eligibility) };
  const clash = (item.fit?.reasons || []).find((r) => r.key === "clash" && r.ok === false);
  return {
    day: start.toLocaleDateString("en-IN", { weekday: "short" }).toUpperCase(),
    date: start.getDate(),
    month: start.toLocaleDateString("en-IN", { month: "short" }).toUpperCase(),
    time: `${fmt.time(start)}–${fmt.time(end)}`,
    place: item.is_online ? "Online" : item.city || item.venue_name || "",
    spots: { text: `${confirmed} of ${item.capacity} spots`, ratio: Math.min(1, confirmed / Math.max(1, item.capacity)) },
    paid: item.is_paid ? "Paid" : "Unpaid",
    approval: item.requires_approval ? "Host approves" : "Instant join",
    eligibility: item.eligibility?.ok || ["joined", "pending", "waitlisted"].includes(st) ? { ok: true, text: "You can join" } : { ok: false, ...blockingReason(item.eligibility) },
    clash: clash ? clash.text : null,
    full,
    action,
  };
}

// Compare rows (2 or 3 briefs). Pay per deliverable divides pay per creator by the number of pieces.
export function compareRows(items, fmt) {
  const pieces = (b) => (b.deliverables || []).reduce((s, d) => s + (d.quantity || 1), 0);
  return [
    ["Pay per creator", (b) => fmt.money(b.pay_per_creator, b.currency)],
    ["Pay per deliverable", (b) => (pieces(b) ? fmt.money(Number(b.pay_per_creator) / pieces(b), b.currency) : "No deliverables listed")],
    ["Workload", (b) => (pieces(b) ? `${pieces(b)} piece${pieces(b) === 1 ? "" : "s"}${b.deliverables_summary ? ` (${b.deliverables_summary})` : ""}` : "Not given")],
    ["Deadline", (b) => fmt.countdown(b.deadline).text],
    ["Fit", (b) => `${FIT_LABEL[b.fit?.level] || ""}: ${(b.fit?.reasons || []).map((r) => `${r.ok === true ? "✓" : r.ok === false ? "✗" : "?"} ${r.text}`).join(" · ")}`],
    ["Brand rating", (b) => (b.brand?.rating != null ? `${b.brand.rating}★ (${b.brand.reviews})` : "No reviews yet")],
    ["Spots", (b) => `${b.spots_left} of ${b.required_creator_count} left`],
  ].map(([label, fn]) => ({ label, cells: items.map(fn) }));
}

// Status timeline: Applied -> Shortlisted -> Accepted or Not selected.
export function timeline(app) {
  const steps = [{ key: "applied", label: "Applied", at: app.created_at, done: true }];
  const decided = app.status === "accepted" || app.status === "rejected";
  steps.push({ key: "shortlisted", label: "Shortlisted", at: app.shortlisted_at, done: !!app.shortlisted_at, skipped: decided && !app.shortlisted_at });
  if (app.status === "withdrawn") steps.push({ key: "withdrawn", label: "Withdrawn", at: app.withdrawn_at, done: true });
  else steps.push({ key: "decision", label: app.status === "rejected" ? "Not selected" : "Accepted", at: app.decided_at, done: decided, bad: app.status === "rejected" });
  return steps;
}

// The creator's own rate for one deliverable: format first, then platform. Empty when there is none (no made-up default).
export function rateFor(rates, d, currency) {
  const same = (rates || []).filter((r) => r.currency === currency);
  const byFormat = d.format ? same.filter((r) => r.deliverable_type?.toLowerCase() === d.format) : [];
  const byPlatform = same.filter((r) => !d.platform || !r.platform || r.platform === d.platform);
  const pick = (byFormat.find((r) => !d.platform || !r.platform || r.platform === d.platform) || byFormat[0]
    || byPlatform.find((r) => d.title && r.deliverable_type && d.title.toLowerCase().includes(r.deliverable_type.toLowerCase())));
  return pick ? Number(pick.amount) : "";
}

