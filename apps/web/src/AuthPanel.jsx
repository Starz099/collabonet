import { useEffect, useState } from "react";
import { authClient } from "./auth.js";
import { TEST_USER_GROUPS, testEmail, testUserForEmail } from "./testUsers.js";

// Dev-only shared password for the test accounts. Lives in the gitignored .env and is
// stripped from production builds because every use sits behind import.meta.env.DEV.
const TEST_PASSWORD = import.meta.env.DEV ? import.meta.env.VITE_TEST_USER_PASSWORD : undefined;

function TestUserButtons({ onSignedIn, busyKey, setBusyKey, signedIn }) {
  const [error, setError] = useState("");

  // The Neon SDK throws on auth errors; normalize to { error } so we can branch on it.
  const attempt = (fn) => fn().catch((e) => ({ error: { message: e?.message || String(e) } }));

  async function testAs(u) {
    setError("");
    setBusyKey(u.key);
    const email = testEmail(u.key);
    try {
      if (signedIn) await authClient.signOut();
      let res = await attempt(() => authClient.signIn.email({ email, password: TEST_PASSWORD }));
      if (res.error && /invalid email or password/i.test(res.error.message)) {
        // First use of this type: create the account, which also signs it in.
        res = await attempt(() => authClient.signUp.email({ email, password: TEST_PASSWORD, name: `Test ${u.name}` }));
      }
      if (res.error) throw new Error(res.error.message || "Request failed");
      await onSignedIn();
    } catch (err) {
      setError(`${u.name}: ${err?.message || err}`);
    } finally {
      setBusyKey("");
    }
  }

  const box = { margin: "1rem 0", padding: "0.75rem", border: "1px dashed #c90", borderRadius: 6, background: "#fffaf0" };
  if (!TEST_PASSWORD) {
    return (
      <section style={box}>
        <strong>Test as a user type</strong>: set <code>VITE_TEST_USER_PASSWORD</code> (8+ characters) in the root <code>.env</code> and restart the dev server.
      </section>
    );
  }
  return (
    <section style={box}>
      <strong>Test as a user type</strong> <small>(dev only)</small>
      <p style={{ margin: "0.25rem 0", color: "#666", fontSize: 13 }}>
        Signs in one fixed test account per type, creating it on first use. The type is a label only;
        nothing in the API checks it yet.
      </p>
      {TEST_USER_GROUPS.map((g) => (
        <div key={g.label} style={{ marginTop: "0.5rem" }}>
          <div style={{ fontSize: 13, fontWeight: 600 }}>{g.label}</div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", marginTop: "0.25rem" }}>
            {g.users.map((u) => (
              <button key={u.key} title={u.hint} disabled={!!busyKey} onClick={() => testAs(u)} data-test-user={u.key}>
                {busyKey === u.key ? "Signing in..." : u.name}
              </button>
            ))}
          </div>
        </div>
      ))}
      {error && <p style={{ color: "#b00", margin: "0.5rem 0 0" }}>{error}</p>}
    </section>
  );
}

// Simple email-and-password sign-up / sign-in using Neon Managed Better Auth.
export default function AuthPanel() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [mode, setMode] = useState("signup");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function refreshUser() {
    const { data } = await authClient.getSession();
    setUser(data?.user ?? null);
  }

  useEffect(() => {
    refreshUser().finally(() => setLoading(false));
  }, []);

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const result =
        mode === "signup"
          ? await authClient.signUp.email({ name: name || email.split("@")[0], email, password })
          : await authClient.signIn.email({ email, password });
      if (result.error) {
        setError(result.error.message || "Request failed");
        return;
      }
      await refreshUser();
      setPassword("");
    } catch (err) {
      setError(err?.message || String(err));
    } finally {
      setSubmitting(false);
    }
  }

  async function onGoogle() {
    setError("");
    setSubmitting(true);
    try {
      // Redirects to Google and back to this origin (must be a trusted domain in Neon Auth).
      const result = await authClient.signIn.social({ provider: "google", callbackURL: window.location.origin });
      if (result?.error) {
        setError(result.error.message || "Google sign-in failed");
        setSubmitting(false);
      }
    } catch (err) {
      setError(err?.message || String(err));
      setSubmitting(false);
    }
  }

  async function onSignOut() {
    await authClient.signOut();
    setUser(null);
  }

  const [busyKey, setBusyKey] = useState("");
  const box = { margin: "1rem 0", padding: "0.75rem", border: "1px solid #ddd", borderRadius: 6 };

  if (loading) return <section style={box}>Loading account...</section>;

  const testButtons = import.meta.env.DEV && (
    <TestUserButtons onSignedIn={refreshUser} busyKey={busyKey} setBusyKey={setBusyKey} signedIn={!!user} />
  );

  if (user) {
    const testType = import.meta.env.DEV ? testUserForEmail(user.email) : null;
    return (
      <>
        <section style={box}>
          <strong>Signed in</strong> as {user.name} ({user.email})
          {testType && (
            <div style={{ marginTop: "0.25rem" }} data-testid="test-user-type">
              Testing as: <strong>{testType.name}</strong> ({testType.group})
            </div>
          )}
          <div style={{ marginTop: "0.5rem" }}>
            <button onClick={onSignOut}>Sign out</button>
          </div>
        </section>
        {testButtons}
      </>
    );
  }

  const isSignUp = mode === "signup";
  return (
    <>
    <section style={box}>
      <h2 style={{ marginTop: 0 }}>{isSignUp ? "Create an account" : "Sign in"}</h2>
      <form onSubmit={onSubmit} style={{ display: "grid", gap: "0.5rem", maxWidth: 320 }}>
        {isSignUp && (
          <input placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} />
        )}
        <input type="email" placeholder="Email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <input
          type="password"
          placeholder="Password (min 8 characters)"
          required
          minLength={8}
          autoComplete={isSignUp ? "new-password" : "current-password"}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <button type="submit" disabled={submitting}>
          {submitting ? "Please wait..." : isSignUp ? "Sign up" : "Sign in"}
        </button>
        {error && <p style={{ color: "#b00", margin: 0 }}>{error}</p>}
      </form>
      <div style={{ margin: "0.75rem 0", color: "#666", fontSize: 13 }}>or</div>
      <button type="button" onClick={onGoogle} disabled={submitting} data-testid="google-signin">
        Continue with Google
      </button>
      <p style={{ marginBottom: 0 }}>
        {isSignUp ? "Already have an account? " : "No account yet? "}
        <a href="#" onClick={(e) => { e.preventDefault(); setError(""); setMode(isSignUp ? "signin" : "signup"); }}>
          {isSignUp ? "Sign in" : "Sign up"}
        </a>
      </p>
    </section>
    {testButtons}
    </>
  );
}
