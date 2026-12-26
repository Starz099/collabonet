// Find Work formatting: money, relative time, countdowns, brand colours and calendar files. Pure functions.

const symbols = { INR: "₹", USD: "$", EUR: "€", GBP: "£", AED: "AED " };

export function money(amount, currency = "INR") {
  if (amount == null || amount === "" || Number.isNaN(Number(amount))) return "";
  const n = Math.round(Number(amount));
  const text = n.toLocaleString(currency === "INR" ? "en-IN" : "en-US");
  return symbols[currency] ? `${symbols[currency]}${text}` : `${currency} ${text}`;
}

export function compact(n) {
  if (n == null) return "?";
  if (n >= 1e6) return `${(n / 1e6).toFixed(1).replace(/\.0$/, "")}M`;
  if (n >= 1000) return `${Math.round(n / 1000)}k`;
  return String(n);
}

// "2d", "5h", "3w" for "· Posted 2d".
export function ago(iso, now = Date.now()) {
  if (!iso) return "";
  const s = Math.max(0, (now - new Date(iso).getTime()) / 1000);
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))}m`;
  if (s < 86400) return `${Math.round(s / 3600)}h`;
  if (s < 86400 * 14) return `${Math.round(s / 86400)}d`;
  if (s < 86400 * 60) return `${Math.round(s / 604800)}w`;
  return `${Math.round(s / 2592000)}mo`;
}

// "Due in 6 days"; urgent under `urgentHours` (72 by default, findwork_closing_soon_hours on the server).
export function countdown(iso, now = Date.now(), urgentHours = 72) {
  if (!iso) return { text: "No deadline", urgent: false, none: true };
  const hours = (new Date(iso).getTime() - now) / 3600000;
  if (hours <= 0) return { text: "Deadline passed", urgent: true, passed: true };
  if (hours < 24) return { text: `Due in ${Math.max(1, Math.round(hours))} hour${Math.round(hours) === 1 ? "" : "s"}`, urgent: true };
  const days = Math.round(hours / 24);
  return { text: `Due in ${days} day${days === 1 ? "" : "s"}`, urgent: hours < urgentHours };
}

export const time = (d) => new Date(d).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });

export const initials = (name = "") => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "?";

function hash(s = "") {
  let h = 0;
  for (let i = 0; i < s.length; i += 1) h = (h * 31 + s.charCodeAt(i)) | 0;
  return Math.abs(h);
}
// Colours come from the theme tokens in index.css (accent, info, ok, warn), as tints.
const TINTS = ["bg-accent-soft text-accent", "bg-info/10 text-info", "bg-ok/10 text-ok", "bg-warn/10 text-warn", "bg-soft text-ink"];
export const brandTint = (id) => TINTS[hash(String(id)) % TINTS.length];
const COVERS = [
  "from-accent/25 via-accent-soft to-bg", "from-info/20 via-info/5 to-bg", "from-warn/20 via-warn/5 to-bg",
  "from-ok/20 via-ok/5 to-bg", "from-bad/15 via-soft to-bg",
];
export const coverTint = (genre) => COVERS[hash(String(genre || "none").toLowerCase()) % COVERS.length];

// An .ics file for "Add to calendar".
const icsDate = (d) => new Date(d).toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
const icsText = (s = "") => String(s).replace(/\\/g, "\\\\").replace(/\n/g, "\\n").replace(/[,;]/g, (m) => `\\${m}`);
export function icsFor(event, now = new Date()) {
  const where = event.is_online ? "Online" : [event.venue_name, event.venue_address, event.city].filter(Boolean).join(", ");
  return [
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CollaboNet//Find Work//EN", "BEGIN:VEVENT",
    `UID:${event.id}@collabonet`, `DTSTAMP:${icsDate(now)}`, `DTSTART:${icsDate(event.starts_at)}`, `DTEND:${icsDate(event.ends_at)}`,
    `SUMMARY:${icsText(event.title)}`, `LOCATION:${icsText(where)}`,
    `DESCRIPTION:${icsText(`${event.organization_name || ""}${event.description ? ` - ${event.description}` : ""}`)}`,
    "END:VEVENT", "END:VCALENDAR",
  ].join("\r\n");
}

export function downloadIcs(event) {
  const url = URL.createObjectURL(new Blob([icsFor(event)], { type: "text/calendar" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: `${(event.title || "event").replace(/[^\w-]+/g, "-")}.ics` });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const FMT = { money, countdown: (iso) => countdown(iso), time, compact, ago };
