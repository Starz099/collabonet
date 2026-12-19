import { authClient } from "../../auth.js";
const base = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
let tokenPromise;
export async function token() {
  if (!tokenPromise) tokenPromise = authClient.token().then(({data,error}) => {
    if (error || typeof data?.token !== "string" || data.token.split(".").length !== 3) throw new Error("Sign in required or session expired.");
    return data.token;
  }).finally(() => { tokenPromise = null; });
  return tokenPromise;
}
export async function api(path, method="GET", body, signal) {
  const res = await fetch(base + "/api/v1" + path, {
    method, signal, headers: { Authorization: "Bearer " + await token(), ...(body ? {"Content-Type":"application/json"} : {}) },
    ...(body ? {body:JSON.stringify(body)} : {}),
  });
  const result = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Request failed (" + res.status + ")");
  return result;
}
export async function socket() {
  const jwt = await token();
  const ws = new WebSocket(base.replace(/^http/, "ws") + "/api/v1/ws/messaging");
  ws.addEventListener("open", () => ws.send(JSON.stringify({token:jwt})));
  return ws;
}
