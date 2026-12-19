import { authClient } from "../../auth.js";
const base = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
let tokenPromise;
export async function token() {
  if (!authClient) throw new Error("Messaging authentication is not configured.");
  if (!tokenPromise) tokenPromise = authClient.token().then(({data,error}) => {
    if (error || typeof data?.token !== "string" || data.token.split(".").length !== 3) {const e=new Error("Sign in required or session expired.");e.status=401;throw e;}
    return data.token;
  }).finally(() => { tokenPromise = null; });
  return tokenPromise;
}
export async function api(path, method="GET", body, signal) {
  const res = await fetch(base + "/api/v1" + path, {
    method, signal, cache: "no-store", headers: { Authorization: "Bearer " + await token(), ...(body ? {"Content-Type":"application/json"} : {}) },
    ...(body ? {body:JSON.stringify(body)} : {}),
  });
  const result = await res.json().catch(() => ({}));
  if (!res.ok) { const e = new Error(typeof result.detail === "string" ? result.detail : "Request failed (" + res.status + ")"); e.status=res.status; throw e; }
  return result;
}
