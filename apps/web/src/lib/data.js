// Shared lookups for the workspace pages. Nothing here is demo data: the store fills these registries
// from the API (seeded Postgres in local demo mode) every time the workspace loads.

const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const TODAY = isoDay(new Date());
export const day = (n) => {
  const d = new Date(TODAY + "T00:00:00");
  d.setDate(d.getDate() + n);
  return isoDay(d);
};
export const inr = (n) => (n === Infinity ? "No limit" : "₹" + Intl.NumberFormat("en-IN").format(Math.round(Number(n) || 0)));
export const fmtDate = (s) => (s ? new Date(s + (s.length === 10 ? "T00:00:00" : "")).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : "–");

export const ROLE_LABEL = {
  owner: "Owner", brand_manager: "Brand Manager", branch_manager: "Branch Manager", marketing: "Marketing", finance: "Finance", viewer: "Viewer",
};
// Names match the genres reference table (apps/api/db/migrations/0002_reference_genres.sql).
export const GENRES = ["Beauty & Skincare", "Fashion", "Food & Beverage", "Travel", "Fitness & Wellness", "Tech & Gadgets", "Gaming", "Lifestyle", "Parenting & Family", "Finance & Business", "Education", "Entertainment & Comedy", "Music", "Sports", "Automotive", "Home & Decor"];

// ---- registries, mutated in place by the store so every importer sees the current workspace ----
// The organization of the active brand workspace (or the brand on the other side for creators).
export const ORG = { id: null, name: "", branches: [], branchIds: {}, splitDutyAbove: 200000, claimMinutes: 30, cooldownDays: 30 };
// Brand members of the active organization, keyed by member id.
export const PEOPLE = {};
export const PEOPLE_LIST = [];
// Creator managers of the active creator, keyed by manager id.
export const MANAGER_PEOPLE = {};
// Every creator the current workspace can see.
export const CREATORS = [];
// The creator workspace being viewed (creator side only).
export let CREATOR_ME = null;

const stub = (id) => ({ id, name: "Creator", handle: "", city: "", genres: [], platforms: [], rates: {}, floor: 0, rating: 0, deals: 0, verified: false, bio: "" });
export const creatorById = (id) => CREATORS.find((c) => c.id === id) || stub(id);

function replace(target, value) {
  for (const key of Object.keys(target)) delete target[key];
  Object.assign(target, value);
}
export function setRegistries({ org, people = [], managers = [], creators = [], creatorMe = null }) {
  replace(ORG, { id: null, name: "", branches: [], branchIds: {}, splitDutyAbove: 200000, claimMinutes: 30, cooldownDays: 30, ...org });
  replace(PEOPLE, Object.fromEntries(people.map((p) => [p.id, p])));
  PEOPLE_LIST.splice(0, PEOPLE_LIST.length, ...people);
  replace(MANAGER_PEOPLE, Object.fromEntries(managers.map((m) => [m.key, m])));
  CREATORS.splice(0, CREATORS.length, ...creators);
  CREATOR_ME = creatorMe;
}
