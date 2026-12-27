// Small pure helpers shared by the three dashboard pages. All inputs come from the API-backed store.
import { inr, fmtDate, creatorById } from "../../lib/data.js";
import { routeDecision } from "../account/access.js";
import { dealTotal, fundingStatus, heldAmount, releasedAmount } from "../../lib/deal.js";

export const short = (n) => {
  const v = Number(n) || 0;
  if (v >= 1e7) return `₹${+(v / 1e7).toFixed(1)}Cr`;
  if (v >= 1e5) return `₹${+(v / 1e5).toFixed(1)}L`;
  if (v >= 1e3) return `₹${+(v / 1e3).toFixed(1)}k`;
  return inr(v);
};
export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const sum = (list, pick) => list.reduce((n, x) => n + (Number(pick(x)) || 0), 0);
export const timeOf = (ts) => (ts ? new Date(ts).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" }) : "");

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
// Deals grouped by the weekday they were created, for the mini bar chart.
export function weekBars(deals, showMoney = true) {
  const items = DAYS.map((day, i) => {
    const list = deals.filter((d) => d.createdAt && (new Date(d.createdAt).getDay() + 6) % 7 === i);
    return { key: day, value: list.length, info: `${day} · ${plural(list.length, "deal")}${showMoney && list.length ? ` · ${short(sum(list, dealTotal))}` : ""}` };
  });
  return { type: "bars", label: "Deals by weekday started", items };
}

// Counts per group as segments of one bar, largest first.
export function segments(rows, keyOf, nameOf, label) {
  const groups = new Map();
  for (const r of rows) {
    const key = keyOf(r);
    const g = groups.get(key) || { key, name: nameOf(r), value: 0 };
    g.value += 1;
    groups.set(key, g);
  }
  const items = [...groups.values()].sort((a, b) => b.value - a.value).map((g) => ({ ...g, info: `${g.name}: ${g.value}` }));
  return { type: "segments", label, items };
}

export const dealRow = (side, showMoney) => (d) => ({
  id: d.id, to: `/${side}/deals/${d.id}`, title: d.title, status: d.status,
  name: side === "creator" ? d.orgName || "Brand" : creatorById(d.creatorId).name,
  sub: (side === "creator" ? [d.orgName, d.branch, d.ownerName && `owner ${d.ownerName}`] : [creatorById(d.creatorId).name, d.branch, d.ownerName && `owner ${d.ownerName}`]).filter(Boolean).join(" · "),
  money: showMoney ? `${inr(dealTotal(d))} · ${fundingStatus(d).replaceAll("_", " ")}` : null,
  hint: `Deal #${d.number ?? ""} · open the deal room`,
});

// Rows for a dialog that lists deals.
export const dealDetail = (title, deals, side, { pick = dealTotal, showMoney = true, empty } = {}) => ({
  title, to: `/${side}/deals`, empty,
  load: () => deals.map((d) => ({ id: d.id, title: d.title, to: `/${side}/deals/${d.id}`, chip: d.status, meta: [side === "creator" ? d.orgName : creatorById(d.creatorId).name, showMoney ? inr(pick(d)) : null, `Funding ${fundingStatus(d).replaceAll("_", " ")}`] })),
});

export function finance(deals, side, scope, { showAmounts = true } = {}) {
  const active = deals.filter((d) => d.status === "active");
  const held = sum(deals, heldAmount);
  const released = sum(deals, releasedAmount);
  const open = deals.filter((d) => !["cancelled", "completed"].includes(d.status));
  const pool = Math.max(sum(deals.filter((d) => d.status !== "cancelled"), dealTotal), held + released);
  const rest = Math.max(0, pool - held - released);
  const money = (n) => (showAmounts ? inr(n) : "Hidden");
  const holding = deals.filter((d) => heldAmount(d) > 0);
  const paid = deals.filter((d) => releasedAmount(d) > 0);
  return {
    sub: "Active deals & protected funds",
    label: "Value in active deals", value: money(sum(active, dealTotal)), badge: `${active.length} active`, scope,
    hint: "Click to see every open deal and its value",
    detail: dealDetail("Open deals by value", open, side, { showMoney: showAmounts, empty: "No open deals." }),
    segments: showAmounts ? [
      { label: "Held in escrow", value: held, text: inr(held), fill: "bg-accent-lime" },
      { label: "Released", value: released, text: inr(released), fill: "bg-periwinkle-container" },
      { label: "Not yet funded", value: rest, text: inr(rest), fill: "bg-primary" },
    ] : [],
    poolLabel: "Total pool", pool: money(pool),
    cards: [
      { label: "Held in escrow", value: money(held), sub: side === "creator" ? "Waiting for you" : "For creators", fill: "bg-accent-lime", hint: `${plural(holding.length, "deal")} with funds held`, detail: dealDetail("Held in escrow", holding, side, { pick: heldAmount, showMoney: showAmounts, empty: "No funds are held." }) },
      { label: "Released", value: money(released), sub: side === "creator" ? "Paid to you" : "Paid to creators", fill: "bg-periwinkle-container", hint: `${plural(paid.length, "deal")} with released funds`, detail: dealDetail("Released", paid, side, { pick: releasedAmount, showMoney: showAmounts, empty: "Nothing has been released yet." }) },
    ],
  };
}

export const dayLabel = (d) => fmtDate(d);

// May this workspace open the page at `path`? Same table the route guard uses.
export const routeAllowed = (session) => (path) => {
  const [, side, section] = path.split("/");
  return routeDecision({ workspaces: [session.workspace] }, side, section === "dashboard" ? "" : section) === "allowed";
};
