// Dates a user picks may not be in the past. Pickers get `min`, and forms check again before they submit,
// because typing a date into the field ignores `min`. All values are in the user's local time.
const pad = (n) => String(n).padStart(2, "0");

/** Local calendar day as YYYY-MM-DD. Use as `min` of <input type="date">. */
export const today = (now = new Date()) => `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;

/** Local day `n` days from now as YYYY-MM-DD. */
export const dayFromNow = (n, now = new Date()) => today(new Date(now.getFullYear(), now.getMonth(), now.getDate() + n));

/** Current local minute as YYYY-MM-DDTHH:mm. Use as `min` of <input type="datetime-local">. */
export const nowLocal = (now = new Date()) => `${today(now)}T${pad(now.getHours())}:${pad(now.getMinutes())}`;

/** True when a YYYY-MM-DD value is before today. Empty values are not past. */
export const isPastDay = (value, now = new Date()) => Boolean(value) && value < today(now);

/** True when a YYYY-MM-DDTHH:mm value (or anything Date can parse) is before the current minute. */
export const isPastMoment = (value, now = new Date()) => {
  if (!value) return false;
  const moment = new Date(value);
  if (Number.isNaN(moment.getTime())) return false;
  const floor = new Date(now);
  floor.setSeconds(0, 0);
  return moment < floor;
};

/** An ISO timestamp as a local YYYY-MM-DDTHH:mm value, or "" when empty or invalid. */
export const toLocalInput = (iso) => {
  const d = iso ? new Date(iso) : null;
  return d && !Number.isNaN(d.getTime()) ? nowLocal(d) : "";
};

/** The later of two datetime-local values. Empty values are ignored. */
export const laterLocal = (a, b) => [a, b].filter(Boolean).sort().pop() || "";
