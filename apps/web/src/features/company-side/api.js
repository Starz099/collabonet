// Calls for the company-side Discover, briefs, events, roster and inbox additions.
import { api, token } from "../messaging/api.js";
import { stepUp } from "../account/step-up.js";

export { api, stepUp };
export const orgPath = (orgId) => `/organizations/${encodeURIComponent(orgId)}`;
const apiBase = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

// Saves a file the API returned as bytes (the chat PDF). Errors keep the API's message.
export async function downloadFile(path, body, filename) {
  const response = await fetch(apiBase + "/api/v1" + path, {
    method: "POST", cache: "no-store",
    headers: { Authorization: "Bearer " + (await token()), "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    throw Object.assign(new Error(typeof detail === "string" ? detail : `Request failed (${response.status})`), { status: response.status });
  }
  const url = URL.createObjectURL(await response.blob());
  const link = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Rows from an export endpoint become a CSV download.
export function downloadCsv(name, columns, rows) {
  const cell = (value) => `"${String(value ?? "").replace(/"/g, '""')}"`;
  const text = [columns.map(cell).join(","), ...rows.map((row) => columns.map((c) => cell(row[c])).join(","))].join("\r\n");
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  const link = Object.assign(document.createElement("a"), { href: url, download: `${name}.csv` });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
