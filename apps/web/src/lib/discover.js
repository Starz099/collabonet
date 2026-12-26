// Discover Creators: presentation helpers and the translation between the page's filter chips and the API's
// filter object. Filtering, sorting, paging and match alerts all run on the server (GET /organizations/{org}/creators);
// option lists, sort options, presets and limits come from GET /organizations/{org}/discover/filters.
// A filter appears here only when the database holds the data to run it.
import { TODAY } from "./data.js";

export const MIN_DEALS = 3; // completed deals before reliability indicators show
export const SOURCE = { C: "Platform-connected", D: "Creator-declared", V: "Verified", E: "Estimated", S: "CollaboNet" };

export const daysSince = (d) => Math.round((new Date(TODAY) - new Date(d)) / 86400000);
export const ago = (d) => {
  if (!d) return "";
  const n = daysSince(d);
  if (n <= 0) return "today";
  if (n === 1) return "yesterday";
  if (n < 14) return `${n} days ago`;
  if (n < 60) return `${Math.round(n / 7)} weeks ago`;
  return `${Math.round(n / 30)} months ago`;
};
export const fmtK = (n) => (n >= 1e6 ? `${(n / 1e6).toFixed(1).replace(/\.0$/, "")}M` : n >= 1000 ? `${Math.round(n / 1000)}k` : String(n));
export const shortDate = (s) => (s ? new Date(s + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : "");

// Discovery facts the API sends with each creator, keyed by creator id. Missing keys mean "Not shared".
export const PROFILES = {};
export const profileOf = (id) => PROFILES[id] || {};

export const totalFollowers = (c, plats) => c.platforms.filter(([n]) => !plats?.length || plats.includes(n)).reduce((s, [, v]) => s + v, 0);

// Relationship chip kinds (lib/outreach.js) to the words the cards use.
const KIND_TO_STATE = { available: "Available", contacted: "Being contacted", engaged: "Engaged", past: "Worked with before", cooldown: "Cooling down", unassigned: "Unassigned", manager: "Manager in contact" };
export const stateLabel = (kind) => KIND_TO_STATE[kind] || "Available";

// ---------------------------------------------------------------------------------------------
// Filter catalogue: how each filter is labeled and edited. The values a filter accepts come from the API.
// `params` are the API parameter names. needs: "advanced" (advanced search) or "rates" (rate permission).
// ---------------------------------------------------------------------------------------------
const multi = (id, label, group, o = {}) => ({ id, label, group, kind: "multi", params: [id], ...o });
const range = (id, label, group, params, o = {}) => ({ id, label, group, kind: "range", params, ...o });

export const GROUPS = [
  { key: "identity", label: "Identity and profile" },
  { key: "channels", label: "Platforms and channels" },
  { key: "audience", label: "Audience" },
  { key: "engagement", label: "Engagement and performance" },
  { key: "experience", label: "Brand collaboration experience" },
  { key: "pricing", label: "Pricing" },
  { key: "relationship", label: "Relationship and outreach (internal)" },
];

export const FILTERS = [
  // Quick filters
  multi("genre", "Genre", "quick"),
  multi("platform", "Platform", "quick"),
  multi("city", "Location", "quick"),
  range("followers", "Audience size", "quick", ["min_followers", "max_followers"], { unit: "followers", advancedParam: 1, note: "Applies to one platform: at least one of the selected platforms (or any platform) must fall in the range." }),
  multi("relationship", "Relationship", "quick"),

  // Identity
  multi("language", "Content language", "identity", { needs: "advanced" }),
  multi("verification", "Verification", "identity", { needs: "advanced" }),
  multi("representation", "Representation", "identity", { needs: "advanced" }),
  { id: "joined", label: "Joined CollaboNet", group: "identity", kind: "days", params: ["joined_within_days"], needs: "advanced" },

  // Channels
  multi("account", "Account status", "channels", { needs: "advanced", note: "Verified by the platform, connected (synced), or listed by hand." }),

  // Audience (audience-level only; never a creator's own age, gender or other protected attribute)
  multi("segment", "Audience tier", "audience", { needs: "advanced", note: "Follower bands. One platform has to fall in the band." }),
  multi("audience_geo", "Audience location", "audience", { needs: "advanced", limitKey: "audience_geo_min_share" }),
  multi("audience_age", "Audience age bracket", "audience", { needs: "advanced", limitKey: "audience_age_min_share", note: "Audience data, not the creator's own age." }),

  // Engagement
  range("er", "Engagement rate", "engagement", ["min_er", "max_er"], { unit: "%", needs: "advanced", note: "Average over the selected platforms, or all of the creator's platforms." }),
  range("views", "Average views per post", "engagement", ["min_views", "max_views"], { unit: "views", needs: "advanced", note: "A YouTube view and an Instagram view are not the same. Select one platform to compare like with like." }),

  // Experience
  range("completed", "Reviewed collaborations", "experience", ["min_completed", "max_completed"], { unit: "reviews", needs: "advanced", note: "Collaborations with a published brand review." }),

  // Pricing: the public rate card only. Rates are compared as bands, never as exact amounts.
  { id: "rate", label: "Starting-from rate (public band)", group: "pricing", kind: "rate", params: ["rate_max", "rate_format"], needs: "rates" },
  multi("format", "Deliverable on the public rate card", "pricing", { needs: "rates" }),

  // Relationship and outreach (internal, this company only)
  multi("ownership", "Ownership", "relationship", { needs: "advanced" }),
  multi("listed", "Saved", "relationship", { needs: "advanced" }),
  multi("deals", "Deals", "relationship", { needs: "advanced" }),
  multi("handoff", "Handoff", "relationship", { needs: "advanced" }),
];
export const FILTER_BY_ID = Object.fromEntries(FILTERS.map((f) => [f.id, f]));

const NEEDS = { advanced: "This filter needs advanced search permission.", rates: "This filter needs permission to see creator rates." };
// Why a filter is locked for this person, or "". `can` is the API's {advanced, rates}.
export const lockedFor = (def, can) => (def.needs && !can?.[def.needs] ? NEEDS[def.needs] : "");

// Filters the panel may show: those whose option list the database has (or that need none).
export function entriesFor(options, can) {
  return FILTERS.filter((def) => (def.kind !== "multi" && def.kind !== "days") || (options?.[def.id] || []).length)
    .map((def) => ({ def, locked: lockedFor(def, can) }));
}
export const optionsFor = (def, options) => options?.[def.kind === "rate" ? "format" : def.id] || [];
const labelIn = (list, value) => list?.find((o) => String(o.value) === String(value))?.label ?? String(value);

// ---------------------------------------------------------------------------------------------
// Chips <-> API filter object. A chip is { id, value, mode }; mode "preferred" only ranks.
// ---------------------------------------------------------------------------------------------
const num = (v) => (v == null || v === "" ? null : Number(v));

// API parameters for one chip.
export function paramsOf(def, value) {
  if (def.kind === "multi") return { [def.params[0]]: value };
  if (def.kind === "days") return { joined_within_days: Number(value) };
  if (def.kind === "range") {
    const [lo, hi] = value;
    return { ...(lo != null ? { [def.params[0]]: lo } : {}), ...(hi != null ? { [def.params[1]]: hi } : {}) };
  }
  if (def.kind === "rate") return { rate_max: value.max, ...(value.format && value.format !== "any" ? { rate_format: value.format } : {}) };
  return {};
}

export const emptyAdv = () => ({ op: "AND", items: [] });
const advLive = (i) => (i.items ? advCount(i) > 0 : !isEmptyValue(FILTER_BY_ID[i.id], i.value));
export const advCount = (n) => n.items.reduce((s, i) => s + (i.items ? advCount(i) : advLive(i) ? 1 : 0), 0);

function advToApi(node) {
  const items = node.items.filter(advLive).map((i) => (i.items ? advToApi(i) : paramsOf(FILTER_BY_ID[i.id], i.value)));
  return { op: node.op, items };
}

// The filter object the page sends and a saved search stores. One shape for both.
export function filterObject({ live = [], text = "", strict = true, excludes = [], hideUnavailable = false, adv = null }) {
  const out = {};
  for (const f of live) Object.assign(out, paramsOf(FILTER_BY_ID[f.id], f.value));
  const q = text.trim();
  if (q) out.q = q.slice(0, 120);
  const preferred = live.filter((f) => f.mode === "preferred").map((f) => f.id);
  if (preferred.length) out.preferred = preferred;
  if (!strict) out.strict = false;
  if (excludes.length) out.exclude = excludes;
  if (hideUnavailable) out.hide_unavailable = true;
  if (adv && advCount(adv) > 0) out.advanced = advToApi(adv);
  return out;
}

// Query string for GET /creators: lists repeat, `advanced` is JSON.
export function toQuery(object, { tab, sort, limit, offset } = {}) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries({ ...object, tab: tab && tab !== "recommended" ? tab : undefined, sort, limit, offset })) {
    if (value == null || value === "" || (Array.isArray(value) && !value.length)) continue;
    if (Array.isArray(value)) value.forEach((v) => query.append(key, String(v)));
    else query.set(key, key === "advanced" ? JSON.stringify(value) : String(value));
  }
  return query;
}

const list = (v) => (Array.isArray(v) ? v : v == null || v === "" ? [] : [v]);
function chipsFrom(obj) {
  const preferred = list(obj.preferred);
  const out = [];
  const add = (def, value) => out.push({ id: def.id, value, mode: preferred.includes(def.id) ? "preferred" : "mandatory" });
  const source = { ...obj, verification: [...list(obj.verification), ...(obj.verified_only === true ? ["verified"] : [])] };
  for (const def of FILTERS) {
    if (def.kind === "multi" && list(source[def.params[0]]).length) add(def, list(source[def.params[0]]));
    else if (def.kind === "days" && source.joined_within_days != null) add(def, Number(source.joined_within_days));
    else if (def.kind === "range") {
      const lo = num(source[def.params[0]]) || null, hi = num(source[def.params[1]]);
      if (lo != null || hi != null) add(def, [lo, hi]);
    } else if (def.kind === "rate" && source.rate_max != null) add(def, { format: source.rate_format || "any", max: Number(source.rate_max) });
  }
  return out;
}

function advFrom(node) {
  const items = node.items.map((i) => {
    if (i.items) return advFrom(i);
    const chips = chipsFrom(i).map((c) => ({ ...c, mode: "mandatory" }));
    return chips.length === 1 ? chips[0] : { op: "AND", items: chips };
  });
  return { op: node.op, items };
}

// The page state a stored filter object stands for. Old saved searches (single values, verified_only) are read too.
export function fromFilterObject(obj = {}) {
  return {
    filters: chipsFrom(obj), text: obj.q || "", strict: obj.strict !== false, excludes: list(obj.exclude),
    hideUnavailable: !!obj.hide_unavailable, adv: obj.advanced ? advFrom(obj.advanced) : emptyAdv(),
  };
}

// ---------------------------------------------------------------------------------------------
// Labels
// ---------------------------------------------------------------------------------------------
export function filterLabel(f, opts = {}) {
  const def = FILTER_BY_ID[f.id];
  const v = f.value;
  const options = opts.options?.[def.id];
  let text;
  if (def.kind === "range") {
    const [lo, hi] = v;
    const u = def.unit === "%" ? "%" : "";
    const n = (x) => (def.unit === "followers" || def.unit === "views" ? fmtK(x) : x);
    text = lo != null && hi != null ? `${n(lo)}–${n(hi)}${u}` : lo != null ? `${n(lo)}${u}+` : `up to ${n(hi)}${u}`;
  } else if (def.kind === "days") text = labelIn(options, v);
  else if (def.kind === "rate") text = `${v.format === "any" || !v.format ? "Any format" : v.format} up to ${opts.currency || ""} ${fmtK(v.max)}`.replace("  ", " ");
  else {
    const names = v.map((x) => labelIn(options, x));
    text = names.length > 2 ? `${names.slice(0, 2).join(", ")} +${names.length - 2}` : names.join(", ");
  }
  return opts.short ? text : `${def.label}: ${text}`;
}
export const isEmptyValue = (def, v) => v == null || (Array.isArray(v) && !v.length) || (def.kind === "range" && v[0] == null && v[1] == null) || (def.kind === "rate" && !v.max);

// ---------------------------------------------------------------------------------------------
// Campaign context ("Searching for")
// ---------------------------------------------------------------------------------------------
const cityOfVenue = (v) => (v || "").split(",").pop().trim();
export function campaignOf(state, key) {
  if (!key) return null;
  const [kind, id] = key.split(":");
  if (kind === "brief") {
    const b = state.briefs.find((x) => x.id === id);
    if (!b) return null;
    const d = b.deliverables.toLowerCase();
    const formats = [...(/reel|short/.test(d) ? ["Short video"] : []), ...(/long|episode|review/.test(d) ? ["Long video"] : [])];
    return { key, kind, id, title: b.title, branch: b.branch, genre: b.genre, platforms: b.platforms, city: b.branch, formats, per: Math.round(b.budget / Math.max(1, b.needed)), budget: b.budget, by: b.deadline, byLabel: "Applications close" };
  }
  const e = state.events.find((x) => x.id === id);
  if (!e) return null;
  return { key, kind, id, title: e.title, branch: e.branch, genre: null, platforms: [], city: cityOfVenue(e.venue), formats: [], per: null, budget: null, by: e.date, byLabel: "Event date" };
}

// The option value whose label or value equals `name`, or `name` itself.
const valueOf = (options, name) => options?.find((o) => String(o.value).toLowerCase() === String(name).toLowerCase() || o.label.toLowerCase() === String(name).toLowerCase())?.value ?? name;

// Requirements become visible, editable chips marked Preferred. Only filters the database can run are added.
export function campaignFilters(cp, options) {
  if (!cp) return [];
  const out = [];
  if (cp.genre) out.push({ id: "genre", value: [valueOf(options?.genre, cp.genre)], mode: "preferred", from: "campaign" });
  if (cp.platforms.length) out.push({ id: "platform", value: cp.platforms.map((p) => valueOf(options?.platform, p)), mode: "preferred", from: "campaign" });
  if (cp.city) out.push({ id: "city", value: [cp.city], mode: "preferred", from: "campaign" });
  return out;
}

// Fit is explained, not scored: criteria that are Met, Not met or Not shared.
const anyOf = (have, want) => Array.isArray(have) && want.some((w) => have.includes(w));
export function fitChecklist(c, cp) {
  if (!cp) return null;
  const p = profileOf(c.id);
  const row = (key, label, state, note) => ({ key, label, state, note });
  const rows = [];
  rows.push(cp.genre ? row("genre", "Genre", c.genres.includes(cp.genre) ? "met" : "not", `${cp.genre}: creator covers ${c.genres.join(", ")}`) : row("genre", "Genre", "na", "Not set for events"));
  rows.push(cp.city ? row("geo", "Geography", c.city === cp.city ? "met" : "not", `Based in ${c.city}`) : row("geo", "Geography", "na"));
  rows.push(cp.platforms.length ? row("platform", "Platform", cp.platforms.every((pl) => c.platforms.some((i) => i[0] === pl)) ? "met" : "not", `Needs ${cp.platforms.join(" and ")}`) : row("platform", "Platform", "na"));
  rows.push(cp.formats.length ? row("format", "Format", !p.formats ? "unknown" : anyOf(p.formats, cp.formats) ? "met" : "not", `Needs ${cp.formats.join(" or ")}`) : row("format", "Format", "na"));
  const scored = rows.filter((r) => r.state !== "na");
  return { rows, met: scored.filter((r) => r.state === "met").length, total: scored.length };
}

// ---------------------------------------------------------------------------------------------
// Natural-language search. The sentence is translated into chips for review. Nothing is applied silently.
// Everything it can recognise comes from the option lists the API sent.
// ---------------------------------------------------------------------------------------------
const words = (s) => String(s).toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length > 2);
export function parseQuery(text, options = {}, can = {}) {
  const t = text.toLowerCase();
  const found = [];
  const has = (w) => new RegExp(`\\b${w}\\b`).test(t);
  const pick = (id, test) => { const hit = (options[id] || []).filter(test).map((o) => o.value); if (hit.length) found.push({ id, value: hit }); };
  pick("city", (o) => has(o.label.toLowerCase()));
  pick("genre", (o) => has(String(o.value).toLowerCase()) || words(o.label).some(has));
  pick("platform", (o) => has(o.label.toLowerCase()) || has(String(o.value)));
  pick("language", (o) => has(o.label.toLowerCase()));
  if (has("verified") && (options.verification || []).some((o) => o.value === "verified")) found.push({ id: "verification", value: ["verified"] });
  if (can.rates) {
    const m = t.match(/(?:under|below|less than|up to|within)\s*(?:₹|rs\.?|inr)?\s*([\d.]+)\s*(lakhs?|lacs?|k|thousand)?/);
    if (m) { const n = parseFloat(m[1]) * (/^la/.test(m[2] || "") ? 100000 : /^(k|th)/.test(m[2] || "") ? 1000 : 1); if (n >= 1000) found.push({ id: "rate", value: { format: "any", max: n } }); }
  }
  const sz = t.match(/(\d+)\s*k\s*(?:-|to|–)\s*(\d+)\s*k/);
  if (sz) found.push({ id: "followers", value: [+sz[1] * 1000, +sz[2] * 1000] });
  // Phrases we could not turn into a filter are listed, never guessed.
  const unmatched = (t.match(/[a-z-]+-friendly(?: audience)?|car[a-z -]*audience/g) || []).map((u) => u.trim());
  return { chips: found.map((f) => ({ ...f, mode: "preferred", pending: true })), unmatched: [...new Set(unmatched)] };
}
