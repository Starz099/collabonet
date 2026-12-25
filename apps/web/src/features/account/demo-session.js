// Local demo sign-in. The API signs a short-lived token for a seeded persona (DEMO_AUTH=true on the
// API, local dev only). Only the persona key is stored; tokens stay in memory like Neon tokens.
const KEY = "collabonet-demo-persona";
const base = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

export const demoPersona = () => {
  try { return localStorage.getItem(KEY) || ""; } catch { return ""; }
};
export function setDemoPersona(key) {
  try { key ? localStorage.setItem(KEY, key) : localStorage.removeItem(KEY); } catch { /* storage disabled */ }
}

async function demoRequest(path, init) {
  let res;
  try {
    res = await fetch(base + "/api/v1/demo" + path, { cache: "no-store", ...init });
  } catch {
    throw Object.assign(new Error("The API is not reachable. Start it with npm run dev:api."), { status: 503, code: "api_unreachable" });
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const message = res.status === 404 ? "Demo sign-in is off. Set DEMO_AUTH=true and DEMO_AUTH_SECRET in .env, then restart the API." : body.detail?.message || body.detail || `Demo sign-in failed (${res.status})`;
    throw Object.assign(new Error(message), { status: res.status, code: res.status === 404 ? "demo_disabled" : "demo_failed" });
  }
  return body;
}

export const fetchPersonas = () => demoRequest("/personas").then((r) => r.personas);
export const createDemoWorkspace = (body) => demoRequest("/workspaces", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

// Matches the Neon SDK token() result so the shared token manager can cache it.
export async function demoToken() {
  const key = demoPersona();
  if (!key) return { data: null, error: { status: 401, message: "Choose a demo persona" } };
  try {
    const r = await demoRequest("/session", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key }) });
    return { data: { token: r.token }, error: null };
  } catch (e) {
    return { data: null, error: { status: e.status, message: e.message } };
  }
}
