// Discover Creators: discovery profiles, the filter catalogue, and the search engine.
// Spec: "Final Filter Specification and Page Design". The data model covers the full catalogue.
// A filter is exposed only when its phase is live and enough creators have the data (section 11).
import { TODAY, day } from "./data.js";

export const LIVE_PHASE = 4; // P1 core, P2 performance and commercial, P3 trust, P4 intelligent
export const MIN_COVERAGE = 0.3; // hide a filter below this share of creators
export const SHOW_COVERAGE_BELOW = 0.8; // show the coverage next to a filter below this share
export const MIN_DEALS = 3; // completed deals before reliability indicators show
export const BRAND_CATEGORY = "Beverages"; // Lumen Beverages; used by avoid and exclusivity checks
export const SOURCE = { C: "Platform-connected", D: "Creator-declared", V: "Verified", E: "Estimated", S: "CollaboNet" };

const A = (n) => day(-n);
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

// ---------------------------------------------------------------------------------------------
// Discovery profiles. Missing keys mean "Not shared". Rates: `band` is the public starting-from
// band, `CREATORS[].rates` are shared after acceptance, `CREATORS[].floor` is private and never read here.
// ---------------------------------------------------------------------------------------------
export const PROFILES = {
  c1: {
    manager: true, roles: ["Reviewer", "Host"], langs: ["English", "Hindi", "Marathi"], region: "National", joined: A(540),
    accounts: { Instagram: "verified", YouTube: "connected" }, sync: A(2), freq: "Several weekly",
    avail: { status: "Limited", from: day(7) }, openTo: ["Paid", "Event", "Product review", "Long-term"],
    formats: ["Short video", "Photo", "Live", "UGC"], presence: ["On-camera", "Voice-over"], caps: ["Product placement", "Custom content", "Multilingual"],
    skills: ["Videography", "Hosting", "Scriptwriting"],
    metrics: { Instagram: { er: 5.4, views: 61000, growth: 6.2, at: A(2) }, YouTube: { er: 3.1, views: 22000, growth: 2.4, retention: 41, at: A(2) } },
    trend: "Growing", consistency: "Consistent", segment: "Established",
    aud: { geo: { Mumbai: 44, Pune: 12, Delhi: 9 }, age: { "18-24": 28, "25-34": 47, "35-44": 16 }, lang: ["English", "Hindi"], auth: [90, 95], at: A(3) },
    collabs: { completed: 14, paid: 12, barter: 2, cats: ["Food", "Beverages", "Dairy"], similar: true },
    band: { Reel: 35000, Story: 12000, Event: 25000 }, commercial: ["Retainer", "Bundle"], negotiable: true,
    travel: "Domestic", onsite: ["On-site", "Remote"], eventCaps: ["Attend", "Host"], avoid: [], tone: ["Family-friendly", "Educational"], exclusivity: null,
    rel: { onTime: 96, response: "Within a day" }, testimonials: true,
    portfolio: ["Monsoon street food reel", "Bandra chai trail", "Winter soups series"],
  },
  c2: {
    manager: false, roles: ["Reviewer", "Educator"], langs: ["English", "Hindi"], region: "National", joined: A(700),
    accounts: { YouTube: "verified", Instagram: "connected" }, sync: A(1), freq: "Weekly",
    avail: { status: "Accepting briefs", from: TODAY }, openTo: ["Paid", "Product review", "Affiliate", "One-time"],
    formats: ["Long video", "Short video", "Podcast"], presence: ["On-camera"], caps: ["Product placement", "Custom content"],
    skills: ["Videography", "Video editing", "Creative direction"],
    metrics: { YouTube: { er: 4.2, views: 150000, growth: 3.1, retention: 46, at: A(1) }, Instagram: { er: 2.8, views: 32000, growth: 1.2, at: A(1) } },
    trend: "Stable", consistency: "Consistent", segment: "Mature",
    aud: { geo: { Delhi: 31, Mumbai: 14, Bengaluru: 12 }, age: { "18-24": 22, "25-34": 52, "35-44": 18 }, lang: ["English", "Hindi"], auth: [85, 92], at: A(1) },
    collabs: { completed: 22, paid: 22, barter: 0, cats: ["Tech", "Beverages", "Gadgets"], similar: true },
    band: { Video: 90000, Short: 20000, Event: 30000 }, commercial: ["Affiliate", "Bundle"], negotiable: true,
    travel: "International", onsite: ["Remote", "On-site"], eventCaps: ["Attend", "Appear"], avoid: ["Gambling"], tone: ["Professional", "Humorous"], exclusivity: "Beverages",
    rel: { onTime: 91, response: "Within 3 days" }, testimonials: true,
    portfolio: ["Sparkling water blind test", "Home bar essentials", "Tech desk setup 2026"],
  },
  c3: {
    manager: false, roles: ["Educator", "Entertainer"], langs: ["Hindi", "English"], region: "Regional", joined: A(300),
    accounts: { Instagram: "manual" }, sync: A(40), freq: "Daily",
    avail: { status: "Accepting briefs", from: TODAY }, openTo: ["Paid", "Barter", "UGC-only", "Event"],
    formats: ["Short video", "Photo", "UGC"], presence: ["On-camera"], caps: ["Custom content"],
    skills: ["Photography", "Hosting"],
    trend: "Growing", consistency: "Variable", segment: "Emerging",
    aud: { geo: { Delhi: 58, Noida: 10, Gurugram: 8 }, age: { "18-24": 36, "25-34": 41, "35-44": 14 }, lang: ["Hindi"], at: A(40) },
    collabs: { completed: 8, paid: 5, barter: 3, cats: ["Food", "Kitchenware"], similar: false },
    band: { Reel: 25000, Post: 12000, Event: 15000 }, commercial: ["Product-only", "Bundle"], negotiable: true,
    travel: "Domestic", onsite: ["On-site"], eventCaps: ["Attend"], avoid: ["Alcohol"], tone: ["Family-friendly"], exclusivity: null,
    rel: { onTime: 100, response: "Within a day" }, testimonials: false,
    portfolio: ["Chandni Chowk breakfast trail", "Winter parathas"],
  },
  c4: {
    manager: false, roles: ["Athlete", "Educator"], langs: ["English", "Hindi"], region: "National", joined: A(410),
    accounts: { Instagram: "connected", YouTube: "connected" }, sync: A(3), freq: "Several weekly",
    avail: { status: "Booked", from: day(20) }, openTo: ["Paid", "Ambassador", "Long-term"],
    formats: ["Short video", "Long video", "Live"], presence: ["On-camera"], caps: ["Product placement"],
    skills: ["Videography", "Modelling"],
    metrics: { Instagram: { er: 4.1, views: 52000, growth: 4.4, at: A(3) }, YouTube: { er: 2.6, views: 14000, growth: 1.8, retention: 38, at: A(3) } },
    trend: "Stable", consistency: "Consistent", segment: "Established",
    aud: { geo: { Pune: 30, Mumbai: 22, Bengaluru: 10 }, age: { "18-24": 41, "25-34": 38, "35-44": 11 }, lang: ["English", "Hindi"], auth: [87, 93], at: A(3) },
    collabs: { completed: 11, paid: 10, barter: 1, cats: ["Fitness", "Beverages", "Supplements"], similar: true },
    commercial: ["Retainer", "Product-only"], travel: "Domestic", onsite: ["On-site", "Remote"], eventCaps: ["Attend", "Perform"],
    avoid: ["Carbonated drinks"], tone: ["Professional"], exclusivity: null,
    rel: { onTime: 94, response: "Within 3 days" }, testimonials: true,
    portfolio: ["30 day lean block", "What is in the bottle"],
  },
  c5: {
    manager: false, roles: ["Influencer", "Artist"], langs: ["English"], region: "International", joined: A(800),
    accounts: { Instagram: "verified" }, sync: A(1), freq: "Several weekly",
    avail: { status: "Accepting briefs", from: TODAY }, openTo: ["Paid", "Ambassador", "Event", "Long-term"],
    formats: ["Photo", "Short video", "Graphics"], presence: ["On-camera", "Faceless"], caps: ["Custom content", "Multilingual"],
    skills: ["Photography", "Creative direction", "Modelling"],
    metrics: { Instagram: { er: 3.6, views: 74000, growth: 8.9, at: A(1) } },
    trend: "Growing", consistency: "Consistent", segment: "Established",
    aud: { geo: { Mumbai: 36, Delhi: 14, Bengaluru: 12 }, age: { "18-24": 20, "25-34": 55, "35-44": 17 }, lang: ["English"], auth: [92, 96], at: A(1) },
    collabs: { completed: 19, paid: 19, barter: 0, cats: ["Travel", "Fashion", "Hospitality"], similar: false },
    band: { Reel: 48000, Post: 25000, Event: 40000 }, commercial: ["Retainer"], negotiable: false,
    travel: "International", onsite: ["On-site"], eventCaps: ["Attend", "Appear"], avoid: ["Alcohol", "Gambling"], tone: ["Professional", "Family-friendly"], exclusivity: null,
    rel: { onTime: 98, response: "Within a day" }, testimonials: true,
    portfolio: ["Slow travel Kerala", "Everyday design objects"],
  },
  c6: {
    manager: false, roles: ["Reviewer"], langs: ["English"], region: "Local", joined: A(90),
    accounts: { YouTube: "connected", Instagram: "manual" }, sync: A(5), freq: "Weekly",
    avail: { status: "Accepting briefs", from: TODAY }, openTo: ["Paid", "Barter", "Product review", "Affiliate"],
    formats: ["Long video", "Short video", "Photo"], presence: ["On-camera", "Voice-over"], caps: ["Product placement", "Custom content"],
    skills: ["Videography", "Video editing", "Copywriting"],
    metrics: { YouTube: { er: 3.3, views: 19000, growth: 7.9, retention: 36, at: A(5) } },
    trend: "Growing", consistency: "Variable", segment: "Emerging",
    collabs: { completed: 2, paid: 1, barter: 1, cats: ["Beverages", "Food"], similar: true },
    band: { Video: 50000, Short: 12000, Event: 15000 }, commercial: ["Affiliate"], negotiable: true,
    travel: "Domestic", onsite: ["Remote", "On-site"], eventCaps: ["Attend"], avoid: ["Energy drinks"], tone: ["Humorous", "Edgy"], exclusivity: null,
    testimonials: false, portfolio: ["Craft gin alternatives", "Home bar under 5,000"],
  },
  c7: {
    manager: true, roles: ["Host", "Entertainer"], langs: ["Hindi", "English", "Punjabi"], region: "National", joined: A(620),
    accounts: { YouTube: "verified", Instagram: "connected" }, sync: A(2), freq: "Weekly",
    avail: { status: "Limited", from: day(14) }, openTo: ["Paid", "Event", "Long-term", "Ambassador"],
    formats: ["Long video", "Short video", "Live"], presence: ["On-camera"], caps: ["Product placement", "Custom content", "Multilingual"],
    skills: ["Hosting", "Videography", "Scriptwriting"],
    metrics: { YouTube: { er: 4.8, views: 98000, growth: 5.1, retention: 48, at: A(2) }, Instagram: { er: 3.9, views: 41000, growth: 3.0, at: A(2) } },
    trend: "Growing", consistency: "Consistent", segment: "Established",
    aud: { geo: { Delhi: 40, Mumbai: 11, Lucknow: 10 }, age: { "18-24": 24, "25-34": 49, "35-44": 20 }, lang: ["Hindi", "English"], auth: [91, 95], at: A(2) },
    collabs: { completed: 17, paid: 17, barter: 0, cats: ["Food", "Travel", "Hospitality"], similar: true },
    band: { Video: 75000, Reel: 22000, Event: 25000 }, commercial: ["Bundle"], negotiable: true,
    travel: "Domestic", onsite: ["On-site"], eventCaps: ["Host", "Attend"], avoid: [], tone: ["Family-friendly", "Humorous"], exclusivity: null,
    rel: { onTime: 97, response: "Within a day" }, testimonials: true,
    portfolio: ["Old Delhi food walk", "Amritsar in 24 hours"],
  },
};
export const profileOf = (id) => PROFILES[id] || {};

// ---------------------------------------------------------------------------------------------
// Taxonomy (industry > niche). Admin-configurable in production. Genre, brand industry, content format
// and campaign objective stay separate dimensions.
// ---------------------------------------------------------------------------------------------
export const TAXONOMY = [
  { industry: "Food and beverages", niches: ["Food", "Beverages", "Recipes", "Restaurants"] },
  { industry: "Fashion and lifestyle", niches: ["Lifestyle", "Fashion", "Home"] },
  { industry: "Technology", niches: ["Tech", "Gadgets", "SaaS"] },
  { industry: "Fitness and wellness", niches: ["Fitness", "Nutrition", "Yoga"] },
  { industry: "Travel and tourism", niches: ["Travel", "Stays", "Hospitality"] },
  { industry: "Gaming and esports", niches: ["Gaming", "Esports"] },
  { industry: "Beauty and personal care", niches: ["Beauty", "Skincare"] },
  { industry: "Education", niches: ["Career", "Languages"] },
];

export const PLATFORMS = ["Instagram", "YouTube", "TikTok", "Facebook", "X", "LinkedIn", "Twitch", "Snapchat", "Pinterest", "Reddit", "Discord", "Spotify", "Podcast", "Blog", "Newsletter"];
export const REL_STATES = ["Available", "Being contacted", "Engaged", "Worked with before", "Cooling down", "Saved"];
const KIND_TO_STATE = { available: "Available", contacted: "Being contacted", engaged: "Engaged", past: "Worked with before", cooldown: "Cooling down", unassigned: "Unassigned" };
export const stateLabel = (kind) => KIND_TO_STATE[kind] || "Available";
// Grouping for the results header.
export const stateGroup = (kind) => (["available", "past"].includes(kind) ? "available" : ["contacted", "engaged"].includes(kind) ? "busy" : kind === "cooldown" ? "cooling" : "other");

export const PRESETS = [
  { key: "food", label: "Food and beverage", filters: { genre: ["Food", "Beverages", "Recipes", "Restaurants"], platform: ["Instagram", "YouTube"] } },
  { key: "auto", label: "Automotive", filters: { genre: ["Gadgets"], platform: ["YouTube"] } },
  { key: "gaming", label: "Gaming", filters: { genre: ["Gaming", "Esports"], platform: ["YouTube", "Twitch"], formats: ["Live"] } },
  { key: "fashion", label: "Fashion", filters: { genre: ["Fashion", "Lifestyle"], platform: ["Instagram"], formats: ["UGC"] } },
  { key: "tech", label: "Technology and SaaS", filters: { genre: ["Tech", "Gadgets", "SaaS"], platform: ["YouTube", "LinkedIn"] } },
  { key: "beauty", label: "Beauty and personal care", filters: { genre: ["Beauty", "Skincare"], platform: ["Instagram", "YouTube"] } },
  { key: "travel", label: "Travel and hospitality", filters: { genre: ["Travel", "Stays", "Hospitality"], eventCaps: ["Attend", "Host"] } },
  { key: "edu", label: "Education", filters: { genre: ["Career", "Languages"], langs: ["English", "Hindi"] } },
];

// ---------------------------------------------------------------------------------------------
// Filter catalogue. get(c, p, x) returns the creator's value, or undefined when it is not shared.
// kinds: tree, multi, range, bool, date, rate, days. `needs: "rates"` locks the filter for roles that cannot see rates.
// ---------------------------------------------------------------------------------------------
const has = (v) => v !== undefined && v !== null;
const anyOf = (have, want) => Array.isArray(have) && want.some((w) => have.includes(w));
const inRange = (v, [lo, hi]) => (lo == null || v >= lo) && (hi == null || v <= hi);
const considered = (c, x) => (x.platforms.length ? x.platforms : [...c.platforms].sort((a, b) => b[1] - a[1]).slice(0, 2).map((i) => i[0]));
const avgMetric = (key) => (c, p, x) => {
  const vals = considered(c, x).map((pl) => p.metrics?.[pl]?.[key]).filter(has);
  return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : undefined;
};
export const totalFollowers = (c, plats) => c.platforms.filter(([n]) => !plats?.length || plats.includes(n)).reduce((s, [, v]) => s + v, 0);
const reliable = (p) => p.collabs && p.collabs.completed >= MIN_DEALS;
const F = (id, label, group, phase, src, kind, o = {}) => ({ id, label, group, phase, src, kind, ...o });

export const GROUPS = [
  { key: "identity", label: "Identity and profile" },
  { key: "channels", label: "Platforms and channels" },
  { key: "audience", label: "Audience" },
  { key: "engagement", label: "Engagement and performance" },
  { key: "growth", label: "Growth and momentum" },
  { key: "content", label: "Content and capabilities" },
  { key: "experience", label: "Brand collaboration experience" },
  { key: "prefs", label: "Collaboration preferences and availability" },
  { key: "pricing", label: "Pricing and commercial fit" },
  { key: "logistics", label: "Location, logistics and events" },
  { key: "skills", label: "Skills and services" },
  { key: "trust", label: "Trust and reliability" },
  { key: "safety", label: "Brand safety and suitability" },
  { key: "relationship", label: "Relationship and outreach (internal)" },
];

export const FILTERS = [
  // Quick filters
  F("genre", "Genre", "quick", 1, "D", "tree", { get: (c) => c.genres, test: anyOf }),
  F("platform", "Platform", "quick", 1, "C", "multi", { options: PLATFORMS.slice(0, 7), get: (c) => c.platforms.map((i) => i[0]), test: anyOf }),
  F("location", "Location", "quick", 1, "D", "multi", { options: "cities", get: (c) => [c.city], test: anyOf }),
  F("audSize", "Audience size", "quick", 1, "C", "range", { unit: "k followers", scale: 1000, get: (c, p, x) => totalFollowers(c, x.platforms) / 1000, test: inRange, note: "Total across platforms may include duplicates." }),
  F("availability", "Availability", "quick", 1, "D", "multi", { options: ["Accepting briefs", "Limited", "Booked"], get: (c, p) => (p.avail ? [p.avail.status] : undefined), test: anyOf }),
  F("relationship", "Relationship", "quick", 1, "S", "multi", { options: REL_STATES, get: (c, p, x) => [stateLabel(x.chipOf(c.id).kind), ...(x.saved.has(c.id) ? ["Saved"] : [])], test: anyOf }),

  // 6.1 Identity
  F("roles", "Professional role", "identity", 1, "D", "multi", { options: ["Influencer", "Educator", "Reviewer", "Entertainer", "Journalist", "Artist", "Host", "Performer", "Athlete", "Founder", "Expert"], get: (c, p) => p.roles, test: anyOf }),
  F("langs", "Content language", "identity", 1, "D", "multi", { options: ["English", "Hindi", "Marathi", "Punjabi", "Tamil", "Bengali"], get: (c, p) => p.langs, test: anyOf }),
  F("verified", "Verification", "identity", 1, "V", "multi", { options: ["Verified identity", "Not verified"], get: (c) => [c.verified ? "Verified identity" : "Not verified"], test: anyOf }),
  F("representation", "Representation", "identity", 1, "S", "multi", { options: ["Independent", "Has manager (Authorized by creator)"], get: (c, p) => (has(p.manager) ? [p.manager ? "Has manager (Authorized by creator)" : "Independent"] : undefined), test: anyOf }),
  F("region", "Operating region", "identity", 1, "D", "multi", { options: ["Local", "Regional", "National", "International"], get: (c, p) => (p.region ? [p.region] : undefined), test: anyOf }),
  F("joined", "Joined CollaboNet", "identity", 1, "S", "days", { options: [[30, "Last 30 days"], [90, "Last 90 days"], [180, "Last 180 days"], [365, "Last year"]], get: (c, p) => (p.joined ? daysSince(p.joined) : undefined), test: (v, max) => v <= max }),

  // 6.3 Channels
  F("accounts", "Account status", "channels", 1, "S", "multi", { options: ["Verified", "Connected", "Manually listed"], get: (c, p, x) => (p.accounts ? considered(c, x).map((pl) => ({ verified: "Verified", connected: "Connected", manual: "Manually listed" })[p.accounts[pl]]).filter(Boolean) : undefined), test: anyOf }),
  F("freq", "Posting frequency", "channels", 2, "C", "multi", { options: ["Daily", "Several weekly", "Weekly", "Monthly", "Irregular"], get: (c, p) => (p.freq ? [p.freq] : undefined), test: anyOf }),

  // 6.4 Audience (audience-level only; never a creator's own age, gender or other protected attribute)
  F("audGeo", "Audience location (20%+ of audience)", "audience", 2, "C", "multi", { options: "audCities", get: (c, p) => (p.aud ? Object.entries(p.aud.geo).filter(([, s]) => s >= 20).map(([k]) => k) : undefined), test: anyOf }),
  F("audAge", "Audience age bracket (40%+ of audience)", "audience", 2, "C", "multi", { options: ["18-24", "25-34", "35-44"], get: (c, p) => (p.aud ? Object.entries(p.aud.age).filter(([, s]) => s >= 40).map(([k]) => k) : undefined), test: anyOf, note: "Audience data, not the creator's own age." }),
  F("audLang", "Audience language", "audience", 2, "C", "multi", { options: ["English", "Hindi", "Marathi", "Punjabi"], get: (c, p) => p.aud?.lang, test: anyOf }),
  F("auth", "Audience authenticity (est., minimum %)", "audience", 2, "E", "range", { unit: "%", get: (c, p) => p.aud?.auth?.[0], test: inRange, note: "Estimated. Uses the low end of the range." }),

  // 6.5 Engagement
  F("er", "Engagement rate", "engagement", 2, "C", "range", { unit: "%", get: avgMetric("er"), test: inRange, note: "Average over the selected platforms, or the creator's top two. Last 90 days." }),
  F("views", "Average views per post", "engagement", 2, "C", "range", { unit: "k", scale: 1000, get: (c, p, x) => { const v = avgMetric("views")(c, p, x); return v === undefined ? v : v / 1000; }, test: inRange, note: "A YouTube view and an Instagram view are not the same. Select one platform to compare like with like." }),
  F("retention", "YouTube watch-time retention", "engagement", 2, "C", "range", { unit: "%", when: (x) => x.platforms.includes("YouTube"), get: (c, p) => p.metrics?.YouTube?.retention, test: inRange }),
  F("consistency", "Consistency", "engagement", 2, "C", "multi", { options: ["Consistent", "Variable", "Declining"], get: (c, p) => (p.consistency ? [p.consistency] : undefined), test: anyOf }),
  F("trend", "Trend", "engagement", 2, "C", "multi", { options: ["Growing", "Stable", "Declining"], get: (c, p) => (p.trend ? [p.trend] : undefined), test: anyOf }),

  // 6.6 Growth
  F("growth", "Follower growth, last 90 days", "growth", 2, "C", "range", { unit: "%", get: avgMetric("growth"), test: inRange }),
  F("segment", "Segment", "growth", 2, "S", "multi", { options: ["Emerging", "Established", "Mature"], get: (c, p) => (p.segment ? [p.segment] : undefined), test: anyOf }),

  // 6.7 Content
  F("formats", "Formats", "content", 1, "D", "multi", { options: ["Short video", "Long video", "Live", "Photo", "Podcast", "Written", "Graphics", "UGC", "Testimonial", "Affiliate"], get: (c, p) => p.formats, test: anyOf }),
  F("presence", "On camera, faceless, voice-over", "content", 1, "D", "multi", { options: ["On-camera", "Faceless", "Voice-over"], get: (c, p) => p.presence, test: anyOf }),
  F("caps", "Capabilities", "content", 2, "D", "multi", { options: ["Product placement", "Custom content", "Multilingual"], get: (c, p) => p.caps, test: anyOf }),

  // 6.8 Experience
  F("completed", "Collaborations completed", "experience", 2, "S", "range", { unit: "deals", get: (c, p) => p.collabs?.completed, test: inRange }),
  F("cats", "Brand categories worked with", "experience", 2, "S", "multi", { options: ["Food", "Beverages", "Tech", "Fitness", "Travel", "Fashion", "Hospitality"], get: (c, p) => p.collabs?.cats, test: anyOf }),
  F("similar", "Has worked on similar products", "experience", 2, "D", "bool", { get: (c, p) => p.collabs?.similar, test: (v) => v === true }),

  // 6.9 Preferences and availability
  F("openTo", "Open to", "prefs", 1, "D", "multi", { options: ["Paid", "Barter", "Affiliate", "Long-term", "One-time", "Event", "Product review", "Ambassador", "UGC-only"], get: (c, p) => p.openTo, test: anyOf }),
  F("freeBy", "Free to start by", "prefs", 2, "D", "date", { get: (c, p) => p.avail, test: (v, date) => v.from <= date }),
  F("avoid", "Does not avoid my category", "prefs", 2, "D", "bool", { get: (c, p) => p.avoid, test: (v) => !v.includes("Carbonated drinks") && !v.includes(BRAND_CATEGORY) }),

  // 6.10 Pricing: public band only. The private floor is never read.
  F("rate", "Starting-from rate (public band)", "pricing", 2, "D", "rate", { needs: "rates", get: (c, p) => p.band, test: (band, v) => (v.format === "Any" ? Math.min(...Object.values(band)) <= v.max : has(band[v.format]) && band[v.format] <= v.max) }),
  F("budget", "Budget compatibility with selected brief", "pricing", 2, "S", "multi", {
    needs: "rates", options: ["Within", "Near", "Above"], when: (x) => !!x.campaign?.per,
    get: (c, p, x) => { if (!p.band) return undefined; const min = Math.min(...Object.values(p.band)); const per = x.campaign.per; return [min <= per ? "Within" : min <= per * 1.2 ? "Near" : "Above"]; },
    test: anyOf,
  }),
  F("commercial", "Commercial models", "pricing", 2, "D", "multi", { needs: "rates", options: ["Retainer", "Bundle", "Affiliate", "Product-only"], get: (c, p) => p.commercial, test: anyOf }),
  F("negotiable", "Negotiable", "pricing", 3, "D", "bool", { needs: "rates", get: (c, p) => p.negotiable, test: (v) => v === true }),

  // 6.12 Logistics
  F("travel", "Travel willingness", "logistics", 2, "D", "multi", { options: ["Domestic", "International"], get: (c, p) => (p.travel ? (p.travel === "International" ? ["Domestic", "International"] : [p.travel]) : undefined), test: anyOf }),
  F("onsite", "On-site or remote", "logistics", 2, "D", "multi", { options: ["On-site", "Remote"], get: (c, p) => p.onsite, test: anyOf }),
  F("eventCaps", "Event capabilities", "logistics", 2, "D", "multi", { options: ["Attend", "Host", "Perform", "Appear"], get: (c, p) => p.eventCaps, test: anyOf }),

  // 6.15 Skills
  F("skills", "Skills and services", "skills", 2, "D", "multi", { options: ["Videography", "Video editing", "Photography", "Graphic design", "Scriptwriting", "Copywriting", "Hosting", "Modelling", "Creative direction"], get: (c, p) => p.skills, test: anyOf }),

  // 6.13 Trust: indicators need MIN_DEALS completed deals, otherwise "Not enough history". There is no dispute filter.
  F("onTime", "On-time delivery rate (minimum %)", "trust", 3, "S", "range", { unit: "%", get: (c, p) => (reliable(p) ? p.rel?.onTime : undefined), test: inRange, note: `Needs ${MIN_DEALS}+ completed deals. Shows its basis and can be appealed.` }),
  F("response", "Response time", "trust", 3, "S", "multi", { options: ["Within a day", "Within 3 days"], get: (c, p) => (reliable(p) && p.rel?.response ? [p.rel.response] : undefined), test: anyOf }),
  F("testimonials", "Has brand testimonials", "trust", 3, "S", "bool", { get: (c, p) => (reliable(p) ? p.testimonials : undefined), test: (v) => v === true }),

  // 6.14 Brand safety (creator-declared)
  F("tone", "Content tone", "safety", 3, "D", "multi", { options: ["Professional", "Humorous", "Educational", "Edgy", "Family-friendly"], get: (c, p) => p.tone, test: anyOf }),
  F("exclusivity", "Has category exclusivity in", "safety", 3, "D", "multi", { options: ["Beverages", "Snacks", "Fashion", "Tech"], get: (c, p) => (p.exclusivity ? [p.exclusivity] : []), test: anyOf, note: "Never reveals the third-party brand or terms." }),

  // 6.16 Relationship and outreach (internal)
  F("ownership", "Ownership", "relationship", 1, "S", "multi", {
    options: ["Owned by me", "My branch", "Another branch"],
    get: (c, p, x) => { const ch = x.chipOf(c.id); if (!ch.ownerName) return []; const mine = !!ch.mine; const same = !x.person.branch || ch.branch === x.person.branch; return [...(mine ? ["Owned by me"] : []), ...(same ? ["My branch"] : ["Another branch"])]; },
    test: anyOf,
  }),
  F("listed", "Saved", "relationship", 1, "S", "multi", { options: ["In any list", "In a list I made"], get: (c, p, x) => [...(x.saved.has(c.id) ? ["In any list"] : []), ...(x.mySaved.has(c.id) ? ["In a list I made"] : [])], test: anyOf }),
  F("deals", "Deals", "relationship", 1, "S", "multi", {
    options: ["Deal in progress", "Previous campaign", "Previous event participant"],
    get: (c, p, x) => [...x.state.deals.filter((d) => d.creatorId === c.id).map((d) => (d.status === "completed" ? "Previous campaign" : "Deal in progress")), ...(x.state.events.some((e) => e.attendees.some((a) => a.creatorId === c.id && a.status === "confirmed")) ? ["Previous event participant"] : [])],
    test: anyOf,
  }),
  F("handoff", "Handoff", "relationship", 1, "S", "multi", {
    options: ["Awaiting handoff", "Delegation available"],
    get: (c, p, x) => [...(x.state.approvals.some((a) => a.type === "handoff" && a.status === "pending" && a.creatorId === c.id) ? ["Awaiting handoff"] : []), ...((x.state.claims[c.id]?.delegations || []).length ? ["Delegation available"] : [])],
    test: anyOf,
  }),
];
export const FILTER_BY_ID = Object.fromEntries(FILTERS.map((f) => [f.id, f]));

// Preset helper: some presets use filters (eventCaps, formats) that exist in the catalogue.
export const lockedFor = (def, person) => (def.needs === "rates" && person.role === "viewer" ? "This filter needs permission to see creator rates." : "");

export function optionsOf(def, creators) {
  if (def.options === "cities") return [...new Set(creators.map((c) => c.city))].sort();
  if (def.options === "audCities") return [...new Set(creators.flatMap((c) => Object.keys(profileOf(c.id).aud?.geo || {})))].sort();
  return def.options || [];
}

// Share of creators that have data for the filter. Used to hide thin filters or show the coverage.
export function coverage(def, creators, x) {
  if (!creators.length) return 1;
  const n = creators.filter((c) => has(def.get(c, profileOf(c.id), x))).length;
  return n / creators.length;
}

// Which filters the UI may show: phase is live, the filter's condition holds, and coverage is enough.
export function exposed(creators, x, person) {
  return FILTERS.filter((f) => f.phase <= LIVE_PHASE && (!f.when || f.when(x))).map((f) => ({ def: f, cov: coverage(f, creators, x), locked: lockedFor(f, person) })).filter((e) => e.cov >= MIN_COVERAGE || e.def.group === "quick" || e.def.group === "relationship");
}

// ---------------------------------------------------------------------------------------------
// Exclusions (section 6.17)
// ---------------------------------------------------------------------------------------------
export const EXCLUDES = [
  { id: "inList", label: "Already in a list", phase: 1, test: (c, x) => x.saved.has(c.id) },
  { id: "invited", label: "Already invited", phase: 1, test: (c, x) => x.state.invites.some((i) => i.creatorId === c.id && i.status === "invited") },
  { id: "busy", label: "Active engagement or unresolved conflict", phase: 1, test: (c, x) => ["engaged", "contacted", "unassigned"].includes(x.chipOf(c.id).kind) },
  { id: "cooling", label: "In cooling-down", phase: 1, test: (c, x) => x.chipOf(c.id).kind === "cooldown" },
  { id: "exclusivity", label: "Category-exclusivity conflict", phase: 3, test: (c) => profileOf(c.id).exclusivity === BRAND_CATEGORY },
  { id: "avoids", label: "Declared brand-safety mismatch", phase: 3, test: (c) => { const a = profileOf(c.id).avoid || []; return a.includes(BRAND_CATEGORY) || a.includes("Carbonated drinks"); } },
  { id: "thin", label: "Insufficient verified data", phase: 3, test: (c) => !c.verified || !reliable(profileOf(c.id)) },
];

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

// Requirements become visible, editable chips marked Preferred.
export function campaignFilters(cp) {
  if (!cp) return [];
  const out = [];
  if (cp.genre) out.push({ id: "genre", value: [cp.genre], mode: "preferred", from: "campaign" });
  if (cp.platforms.length) out.push({ id: "platform", value: [...cp.platforms], mode: "preferred", from: "campaign" });
  if (cp.city) out.push({ id: "location", value: [cp.city], mode: "preferred", from: "campaign" });
  if (cp.by) out.push({ id: "freeBy", value: cp.by, mode: "preferred", from: "campaign" });
  if (cp.per) out.push({ id: "budget", value: ["Within", "Near"], mode: "preferred", from: "campaign" });
  return out;
}

// Fit is explained, not scored: eight criteria, each Met, Not met or Not shared.
export function fitChecklist(c, cp) {
  if (!cp) return null;
  const p = profileOf(c.id);
  const row = (key, label, state, note) => ({ key, label, state, note });
  const rows = [];
  rows.push(cp.genre ? row("genre", "Genre", c.genres.includes(cp.genre) ? "met" : "not", `${cp.genre}: creator covers ${c.genres.join(", ")}`) : row("genre", "Genre", "na", "Not set for events"));
  rows.push(cp.city ? row("geo", "Geography", c.city === cp.city ? "met" : p.aud?.geo?.[cp.city] >= 20 ? "met" : "not", c.city === cp.city ? `Based in ${c.city}` : p.aud?.geo?.[cp.city] >= 20 ? `${p.aud.geo[cp.city]}% of audience in ${cp.city}` : `Based in ${c.city}`) : row("geo", "Geography", "na"));
  rows.push(cp.platforms.length ? row("platform", "Platform", cp.platforms.every((pl) => c.platforms.some((i) => i[0] === pl)) ? "met" : "not", `Needs ${cp.platforms.join(" and ")}`) : row("platform", "Platform", "na"));
  rows.push(cp.formats.length ? row("format", "Format", !p.formats ? "unknown" : anyOf(p.formats, cp.formats) ? "met" : "not", `Needs ${cp.formats.join(" or ")}`) : row("format", "Format", "na"));
  rows.push(cp.city ? row("audience", "Audience", !p.aud ? "unknown" : (p.aud.geo[cp.city] || 0) >= 20 ? "met" : "not", p.aud ? `${p.aud.geo[cp.city] || 0}% of audience in ${cp.city}` : "Audience data not shared") : row("audience", "Audience", "na"));
  rows.push(cp.genre ? row("experience", "Experience", !p.collabs ? "unknown" : p.collabs.cats.includes(cp.genre) || p.collabs.similar ? "met" : "not", p.collabs ? `${p.collabs.completed} collaborations, ${p.collabs.cats.join(", ")}` : "") : row("experience", "Experience", "na"));
  rows.push(cp.by ? row("availability", "Availability", !p.avail ? "unknown" : p.avail.from <= cp.by ? "met" : "not", p.avail ? `${p.avail.status}, free from ${shortDate(p.avail.from)}` : "") : row("availability", "Availability", "na"));
  rows.push(cp.per ? row("commercial", "Commercial fit", !p.band ? "unknown" : Math.min(...Object.values(p.band)) <= cp.per ? "met" : "not", p.band ? `Starts from ₹${Math.min(...Object.values(p.band)).toLocaleString("en-IN")} against ₹${cp.per.toLocaleString("en-IN")} per creator` : "Rate not shared") : row("commercial", "Commercial fit", "na"));
  const scored = rows.filter((r) => r.state !== "na");
  return { rows, met: scored.filter((r) => r.state === "met").length, total: scored.length };
}

// ---------------------------------------------------------------------------------------------
// Search engine
// OR inside a filter, AND across filters. Mandatory removes, Preferred only ranks.
// Strict returns creators meeting every mandatory filter. Flexible adds close matches (one miss) and "Data not shared" creators.
// ---------------------------------------------------------------------------------------------
export function evalFilter(c, f, x) {
  const def = FILTER_BY_ID[f.id];
  if (!def) return { state: "met" };
  const v = def.get(c, profileOf(c.id), x);
  if (!has(v)) return { state: "unknown" };
  return { state: def.test(v, f.value, x) ? "met" : "not" };
}

export function filterLabel(f, opts = {}) {
  const def = FILTER_BY_ID[f.id];
  const v = f.value;
  let text;
  if (def.kind === "range") { const [lo, hi] = v; text = lo != null && hi != null ? `${lo}–${hi}${def.unit?.startsWith("k") ? "k" : def.unit === "%" ? "%" : ""}` : lo != null ? `${lo}${def.unit === "%" ? "%" : def.unit?.startsWith("k") ? "k" : ""}+` : `up to ${hi}${def.unit === "%" ? "%" : def.unit?.startsWith("k") ? "k" : ""}`; if (def.id === "audSize") text = lo != null && hi != null ? `${lo}k–${hi}k` : lo != null ? `${lo}k+` : `up to ${hi}k`; }
  else if (def.kind === "bool") text = def.label;
  else if (def.kind === "date") text = shortDate(v);
  else if (def.kind === "days") text = def.options.find((o) => o[0] === v)?.[1] || String(v);
  else if (def.kind === "rate") text = `${v.format === "Any" ? "Any format" : v.format} up to ₹${fmtK(v.max)}`;
  else text = v.length > 2 ? `${v.slice(0, 2).join(", ")} +${v.length - 2}` : v.join(", ");
  if (def.kind === "bool") return opts.short ? def.label : def.label;
  return opts.short ? text : `${def.label}: ${text}`;
}
export const isEmptyValue = (def, v) => v == null || (Array.isArray(v) && !v.length) || (def.kind === "range" && v[0] == null && v[1] == null) || (def.kind === "rate" && !v.max);

export function runSearch(creators, { filters, strict, text, excludes, hideUnavailable }, x) {
  const tokens = text.toLowerCase().split(/\s+/).filter(Boolean);
  const out = [];
  for (const c of creators) {
    const p = profileOf(c.id);
    const hay = [c.name, c.handle, c.city, ...c.genres, ...(p.skills || []), ...(p.langs || []), ...(p.roles || []), ...(p.formats || [])].join(" ").toLowerCase();
    if (!tokens.every((t) => hay.includes(t))) continue;
    if (excludes.some((id) => EXCLUDES.find((e) => e.id === id)?.test(c, x))) continue;
    const kind = x.chipOf(c.id).kind;
    if (hideUnavailable && !["available", "past"].includes(kind) && !(kind === "cooldown" && x.chipOf(c.id).scope === "brief")) continue;

    const res = filters.map((f) => ({ f, ...evalFilter(c, f, x) }));
    const mand = res.filter((r) => r.f.mode === "mandatory");
    const notMet = mand.filter((r) => r.state === "not");
    const unknown = mand.filter((r) => r.state === "unknown");
    const missing = [...notMet, ...unknown];
    let status = "match";
    if (missing.length) {
      if (strict) continue;
      if (notMet.length > 1) continue;
      status = notMet.length ? "close" : "nodata";
    }
    const met = res.filter((r) => r.state === "met").length;
    out.push({ c, status, met, total: res.length, missing: notMet.map((r) => FILTER_BY_ID[r.f.id].label), noData: unknown.map((r) => FILTER_BY_ID[r.f.id].label), results: res });
  }
  return out;
}

// For the no-match state: which mandatory filter removed the most creators.
export function biggestBlocker(creators, filters, x) {
  const mand = filters.filter((f) => f.mode === "mandatory");
  if (!mand.length) return null;
  let best = null;
  for (const f of mand) {
    const rest = filters.filter((g) => g !== f);
    const n = runSearch(creators, { filters: rest, strict: true, text: "", excludes: [], hideUnavailable: false }, x).length;
    if (!best || n > best.gain) best = { f, gain: n };
  }
  return best;
}

export const SORTS = [
  { key: "fit", label: "Best fit", needsCampaign: true },
  { key: "relevant", label: "Most relevant" },
  { key: "er", label: "Engagement rate" },
  { key: "views", label: "Average views" },
  { key: "size", label: "Audience size" },
  { key: "growth", label: "Fastest growth" },
  { key: "experience", label: "Most completed collaborations" },
  { key: "rate", label: "Lowest shared rate", needsRates: true },
  { key: "active", label: "Recently active" },
  { key: "joined", label: "Recently joined" },
  { key: "soonest", label: "Available soonest" },
];

export function sortItems(items, key, x) {
  const num = (fn, dir = -1) => (a, b) => { const va = fn(a.c); const vb = fn(b.c); if (va === undefined && vb === undefined) return 0; if (va === undefined) return 1; if (vb === undefined) return -1; return dir * (va - vb); };
  const p = (c) => profileOf(c.id);
  const fitOf = (c) => { const f = fitChecklist(c, x.campaign); return f ? f.met : 0; };
  const base = (a, b) => b.met - a.met || b.c.rating - a.c.rating;
  const by = {
    fit: (a, b) => fitOf(b.c) - fitOf(a.c) || base(a, b),
    relevant: base,
    er: num((c) => avgMetric("er")(c, p(c), x)),
    views: num((c) => avgMetric("views")(c, p(c), x)),
    size: num((c) => totalFollowers(c, x.platforms)),
    growth: num((c) => avgMetric("growth")(c, p(c), x)),
    experience: num((c) => p(c).collabs?.completed),
    rate: num((c) => (p(c).band ? Math.min(...Object.values(p(c).band)) : undefined), 1),
    active: num((c) => (p(c).sync ? -daysSince(p(c).sync) : undefined)),
    joined: num((c) => (p(c).joined ? -daysSince(p(c).joined) : undefined)),
    soonest: num((c) => (p(c).avail ? daysSince(p(c).avail.from) : undefined)),
  }[key] || base;
  return [...items].sort(by);
}

// ---------------------------------------------------------------------------------------------
// Natural-language search. The sentence is translated into chips for review. Nothing is applied silently.
// ---------------------------------------------------------------------------------------------
export function parseQuery(text, creators) {
  const t = text.toLowerCase();
  const found = [];
  const rest = new Set();
  const cities = optionsOf(FILTER_BY_ID.location, creators);
  const hit = (list, extra = {}) => list.filter((o) => new RegExp(`\\b${(extra[o] || o).toLowerCase()}\\b`).test(t));
  const loc = hit(cities); if (loc.length) found.push({ id: "location", value: loc });
  const niches = TAXONOMY.flatMap((i) => i.niches);
  const syn = { Beverages: "beverages?|drinks?", Food: "food|foodie|cooking|recipes?", Tech: "tech|gadgets?", Fitness: "fitness|gym", Travel: "travel" };
  const g = niches.filter((n) => new RegExp(`\\b(${syn[n] || n.toLowerCase()})\\b`).test(t)); if (g.length) found.push({ id: "genre", value: g });
  const pl = [...(/instagram|\breels?\b/.test(t) ? ["Instagram"] : []), ...(/youtube|shorts/.test(t) ? ["YouTube"] : [])]; if (pl.length) found.push({ id: "platform", value: pl });
  const lg = ["English", "Hindi", "Marathi", "Punjabi"].filter((l) => t.includes(l.toLowerCase())); if (lg.length) found.push({ id: "langs", value: lg });
  if (/\breels?\b|shorts/.test(t)) found.push({ id: "formats", value: ["Short video"] });
  if (/\bavailable\b|accepting/.test(t)) found.push({ id: "availability", value: ["Accepting briefs"] });
  if (/\bverified\b/.test(t)) found.push({ id: "verified", value: ["Verified identity"] });
  const seg = ["Emerging", "Established", "Mature"].filter((s) => t.includes(s.toLowerCase())); if (seg.length) found.push({ id: "segment", value: seg });
  const m = t.match(/(?:under|below|less than|up to|within)\s*(?:₹|rs\.?|inr)?\s*([\d.]+)\s*(lakhs?|lacs?|k|thousand)?/);
  if (m) { const n = parseFloat(m[1]) * (/^la/.test(m[2] || "") ? 100000 : /^(k|th)/.test(m[2] || "") ? 1000 : 1); if (n >= 1000) found.push({ id: "rate", value: { format: "Any", max: n } }); }
  const sz = t.match(/(\d+)\s*k\s*(?:-|to|–)\s*(\d+)\s*k/); if (sz) found.push({ id: "audSize", value: [+sz[1], +sz[2]] });
  // Phrases we could not turn into a filter are listed, never guessed.
  const unmatched = (t.match(/[a-z-]+-friendly(?: audience)?|car[a-z -]*audience/g) || []);
  unmatched.forEach((u) => rest.add(u.trim()));
  return { chips: found.map((f) => ({ ...f, mode: "preferred", pending: true })), unmatched: [...rest] };
}

// Advanced builder: nested groups with AND or OR. A creator with no data for a condition does not satisfy it.
export const emptyAdv = () => ({ op: "AND", items: [] });
const advLive = (i) => (i.items ? advCount(i) > 0 : !isEmptyValue(FILTER_BY_ID[i.id], i.value));
export const advCount = (n) => n.items.reduce((s, i) => s + (i.items ? advCount(i) : advLive(i) ? 1 : 0), 0);
export function evalAdv(node, c, x) {
  const one = (i) => (i.items ? evalAdv(i, c, x) : evalFilter(c, i, x).state === "met");
  const live = node.items.filter(advLive);
  if (!live.length) return true;
  return node.op === "AND" ? live.every(one) : live.some(one);
}
