import { api, token } from "../messaging/api.js";

const base = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

// Prepare, PUT to storage and complete one upload. `path` is the module's uploads URL, for example
// `/deals/:id/disputes/:id/evidence/uploads`. The server holds the allowed types and sizes (upload_rules).
export async function uploadFile(path, file) {
  const prepared = await api(path, "POST", { filename: file.name, mime_type: file.type, size_bytes: file.size });
  const put = await fetch(prepared.url, { method: "PUT", headers: { "Content-Type": prepared.content_type }, body: file });
  if (!put.ok) throw new Error("The file could not be uploaded. Try again.");
  await api(`${path}/${prepared.id}/complete`, "POST", {});
  return prepared.id;
}

// A file download that needs the caller's token (the dispute pack PDF) and a verification proof in the body.
export async function downloadPdf(path, body, filename) {
  const res = await fetch(base + "/api/v1" + path, {
    method: "POST", cache: "no-store",
    headers: { Authorization: "Bearer " + (await token()), "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const detail = (await res.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : "The export failed (" + res.status + ")");
  }
  const url = URL.createObjectURL(await res.blob());
  const link = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

export async function openSigned(path) {
  const { url } = await api(path);
  window.open(url, "_blank", "noopener,noreferrer");
}

export const acceptOf = (rules) => (rules?.types || []).map((t) => t.mime_type).join(",");
export const sizeHint = (rules) => (rules?.types || []).map((t) => `${t.mime_type.split("/")[1]} up to ${t.max_mb} MB`).join(", ");
export const when = (value) => (value ? new Date(value).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "");
export const day = (value) => (value ? new Date(value).toLocaleDateString("en-IN", { dateStyle: "medium" }) : "");
export const failure = (e) => e?.message || "Something went wrong. Try again.";
