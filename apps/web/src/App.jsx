import { useEffect, useState } from "react";
import AuthPanel from "./AuthPanel.jsx";

const API = import.meta.env.VITE_API_URL;
const checks = [
  { label: "API (Render)", path: "/health" },
  { label: "Database (Neon)", path: "/health/db" },
];

async function run(path) {
  const started = performance.now();
  try {
    const res = await fetch(API + path);
    const body = await res.json().catch(() => ({}));
    return { ok: res.ok, body, ms: Math.round(performance.now() - started) };
  } catch (e) {
    return { ok: false, body: { detail: String(e) }, ms: Math.round(performance.now() - started) };
  }
}

export default function App() {
  const [results, setResults] = useState({});
  const [busy, setBusy] = useState(false);

  async function runAll() {
    setBusy(true);
    setResults({});
    for (const c of checks) {
      setResults((r) => ({ ...r, [c.path]: { pending: true } }));
      const out = await run(c.path); // sequential: the first call may wake Render, then Neon
      setResults((r) => ({ ...r, [c.path]: out }));
    }
    setBusy(false);
  }

  useEffect(() => { runAll(); }, []);

  return (
    <main style={{ fontFamily: "system-ui", maxWidth: 640, margin: "3rem auto", padding: "0 1rem" }}>
      <h1>CollaboNet</h1>
      <AuthPanel />
      <p>Setup check. API: <code>{API || "VITE_API_URL is not set"}</code></p>
      <p style={{ color: "#666" }}>
        The first call can take about a minute while the free Render service wakes up.
      </p>
      <button onClick={runAll} disabled={busy}>{busy ? "Checking..." : "Run checks again"}</button>
      <ul style={{ listStyle: "none", padding: 0 }}>
        {checks.map((c) => {
          const r = results[c.path];
          const status = !r ? "waiting" : r.pending ? "checking..." : r.ok ? (r.body.status === "skipped" ? "skipped" : "OK") : "FAILED";
          return (
            <li key={c.path} style={{ margin: "1rem 0", padding: "0.75rem", border: "1px solid #ddd", borderRadius: 6 }}>
              <strong>{c.label}</strong>: {status} {r && !r.pending && `(${r.ms} ms)`}
              {r && !r.pending && <pre style={{ margin: "0.5rem 0 0", fontSize: 12 }}>{JSON.stringify(r.body, null, 2)}</pre>}
            </li>
          );
        })}
      </ul>
    </main>
  );
}
