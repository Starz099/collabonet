// Typed search text read by the API (POST .../interpret). The answer is {q, filters, preferred}: the page writes `q` and
// the filters into its normal filter state, so a filter set this way looks and behaves like one the user picked.
// Nothing here says how the text was read, and a failure is the same as plain keyword search.

const MAX_TEXT = 120; // the longest search text any search accepts

const isObject = (v) => v && typeof v === "object" && !Array.isArray(v);

// The API's answer, or the typed text as a keyword search when there is no usable answer.
export function readAnswer(answer, typed) {
  const text = String(typed ?? "").trim().slice(0, MAX_TEXT);
  if (!isObject(answer) || typeof answer.q !== "string" || !isObject(answer.filters)) return { q: text, filters: {}, preferred: [] };
  const filters = answer.filters;
  const preferred = Object.keys(filters).length && Array.isArray(answer.preferred) ? answer.preferred.filter((id) => typeof id === "string") : [];
  return { q: answer.q.trim().slice(0, MAX_TEXT), filters, preferred };
}

// The filter object a page already knows how to read (its fromFilterObject): API parameters, `q`, `preferred`.
export function objectFrom(answer, extra = {}) {
  return { ...extra, ...answer.filters, ...(answer.q ? { q: answer.q } : {}), ...(answer.preferred.length ? { preferred: answer.preferred } : {}) };
}

// Chips from an answer replace the chips of the same filter and leave the others alone.
export const mergeChips = (current, incoming) => [...current.filter((c) => !incoming.some((n) => n.id === c.id)), ...incoming];
