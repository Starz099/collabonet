// Workspace state. Everything comes from the API: the store loads the active workspace (a brand
// organization or a creator), and every action is an API call followed by a reload. The local
// permission check only explains denials early; the server decides.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useAuth } from "./features/account/AuthContext.jsx";
import { personaOf } from "./features/account/access.js";
import { loadBrand, loadCreator } from "./features/workspace/load.js";
import { HANDLERS, unavailableText } from "./features/workspace/actions.js";
import { CREATORS, ORG, creatorById, setRegistries } from "./lib/data.js";
import { PROFILES } from "./lib/discover.js";
import { authorize } from "./lib/perms.js";
import { fundedAmount } from "./lib/deal.js";

const PICK_KEY = "collabonet-workspace";
const EMPTY = {
  briefs: [], events: [], invites: [], applications: [], claims: {}, threads: [], deals: [], approvals: [], customRoles: [], members: [],
  audit: [], tasks: [], collab: { requests: [], connections: [], collabs: [] }, confirmations: [], accessRequests: [], lastCheck: null,
  creatorSettings: { routing: "either", payout: { account: "", cooldownUntil: null }, managers: [], profile: { bio: "", floor: 0, rates: {}, portfolio: [] } },
};
export const workspaceKey = (w) => (w ? `${w.side}:${w.id}:${w.manager_id || w.member_id || ""}` : "");

const Ctx = createContext(null);
export const useApp = () => useContext(Ctx);

export function buildActor(state, session) {
  if (session.persona === "brand") {
    const p = session.person;
    return { persona: "brand", id: p.id, name: p.name, role: p.role, roleLabel: p.roleLabel || p.role, branch: p.branch, flags: p.flags, limits: p.limits, onBehalfOf: ORG.name };
  }
  const cr = creatorById(session.creatorId);
  if (!session.isManager) return { persona: "creator", id: session.creatorId, creatorId: session.creatorId, name: cr.name, roleLabel: "Creator", isManager: false };
  return { persona: "creator", id: session.key, creatorId: session.creatorId, key: session.key, name: session.person.name,
           roleLabel: session.workspace?.role || "Manager", isManager: true, onBehalfOf: cr.name };
}

const readPicks = () => { try { return JSON.parse(localStorage.getItem(PICK_KEY) || "{}"); } catch { return {}; } };

export function AppProvider({ children }) {
  const auth = useAuth();
  const account = auth?.status === "ready" ? auth.account : null;
  const [side, setSide] = useState(null);
  const [picks, setPicks] = useState(readPicks);
  const [branchView, setBranchView] = useState("All branches");
  const [data, setData] = useState({ key: "", state: EMPTY, self: null, status: "idle", error: "" });
  const [extra, setExtraState] = useState({ lastCheck: null, lastDealId: null });
  const [toast, setToast] = useState(null);
  const ref = useRef({ data, extra });
  ref.current = { data, extra };
  const loading = useRef(0);
  const errRef = useRef("");

  const workspaces = useMemo(() => account?.workspaces || [], [account]);
  const workspace = useMemo(() => {
    if (!side) return null;
    const list = workspaces.filter((w) => personaOf(w) === side);
    return list.find((w) => workspaceKey(w) === picks[side]) || list[0] || null;
  }, [workspaces, side, picks]);
  const key = workspaceKey(workspace);

  const showToast = useCallback((text, tone = "ok") => setToast({ id: Date.now() + Math.random(), text, tone }), []);
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(null), 4200); return () => clearTimeout(t); }, [toast]);

  const load = useCallback(async () => {
    if (!workspace) return;
    const n = ++loading.current;
    setData((d) => ({ ...d, status: d.key === key ? "refreshing" : "loading", error: "" }));
    try {
      const result = workspace.side === "brand" ? await loadBrand(workspace.id) : await loadCreator(workspace.id, workspace);
      if (n !== loading.current) return;
      setRegistries(result.registries);
      for (const id of Object.keys(PROFILES)) delete PROFILES[id];
      Object.assign(PROFILES, result.profiles);
      setData({ key, state: result.state, self: result.self, status: "ready", error: "" });
    } catch (e) {
      if (n !== loading.current) return;
      setData((d) => ({ ...d, status: "error", error: e.message || "Could not load the workspace." }));
    }
  }, [workspace, key]);
  useEffect(() => { if (key) load(); }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  // A different account must never see the previous account's workspace.
  useEffect(() => { setData({ key: "", state: EMPTY, self: null, status: "idle", error: "" }); setExtraState({ lastCheck: null, lastDealId: null }); }, [account?.id]);

  const ready = data.status !== "idle" && data.status !== "loading" && data.key === key && !!workspace;
  const session = useMemo(() => {
    if (!ready) return null;
    if (workspace.side === "brand") {
      const person = data.self ? { ...data.self, effective: workspace.effective || [] } : null;
      if (!person) return null;
      return { key: person.id, persona: personaOf(workspace), orgId: workspace.id, person, isManager: false, branch: person.scope === "branch" ? person.branch : branchView, workspace };
    }
    const isManager = !!workspace.manager_id;
    // A manager's permissions change while they work (access requests, overrides): the manager context
    // loaded with the workspace is fresher than the account's list, so the buttons follow it.
    const ctx = isManager ? data.state.managerContext : null;
    const scoped = ctx && !ctx.owner ? { ...workspace, effective: [...ctx.allowed.map((key) => ({ key })), ...ctx.dealAllowed.map((g) => ({ key: g.key, deal_id: g.deal_id }))] } : workspace;
    return { key: isManager ? workspace.manager_id : "creator", persona: "creator", creatorId: workspace.id, isManager, person: { id: workspace.manager_id || workspace.id, name: account.full_name }, workspace: scoped };
  }, [ready, workspace, data.self, data.state.managerContext, branchView, account]);

  const state = useMemo(() => ({ ...data.state, ...extra, toast }), [data.state, extra, toast]);

  const act = useCallback(async (type, payload = {}) => {
    if (!session) return false;
    if (type === "CLEAR_TOAST") { setToast(null); return true; }
    errRef.current = "";
    const cur = { ...ref.current.data.state, ...ref.current.extra };
    const actor = buildActor(cur, session);
    const check = authorize(cur, session, { type, ...payload, actor });
    if (!check.ok) { errRef.current = check.reason; showToast(check.reason, "bad"); return false; }
    // Ask me first is decided by the server: a binding manager action comes back queued (202).
    const handler = HANDLERS[type];
    if (!handler) { errRef.current = unavailableText(type); showToast(errRef.current, "warn"); return false; }
    const ctx = {
      state: cur, session, side: session.persona,
      org: session.orgId ? `/organizations/${session.orgId}` : "", creator: session.creatorId ? `/creators/${session.creatorId}` : "",
      setExtra: (patch) => { ref.current.extra = { ...ref.current.extra, ...patch }; setExtraState((x) => ({ ...x, ...patch })); },
    };
    try {
      const result = (await handler(ctx, payload)) || {};
      if (result.reload !== false) await load();
      if (result.toast !== false && result.text) showToast(result.text, result.tone || "ok");
      return true;
    } catch (e) {
      errRef.current = e.message || "The request failed.";
      showToast(errRef.current, "bad");
      if (e.status === 409) load();
      return false;
    }
  }, [session, load, showToast]);

  const choose = useCallback((w) => {
    const next = { ...readPicks(), [personaOf(w)]: workspaceKey(w) };
    try { localStorage.setItem(PICK_KEY, JSON.stringify(next)); } catch { /* storage disabled */ }
    setPicks(next);
  }, []);

  const value = useMemo(() => ({
    state, session, act, branchView, setBranchView, side, setSide, workspace, workspaces, choose,
    status: data.status, error: data.error, ready, reload: load,
    getState: () => ({ ...ref.current.data.state, ...ref.current.extra }),
    lastError: () => errRef.current,
    actor: session ? buildActor(state, session) : null,
  }), [state, session, act, branchView, side, workspace, workspaces, choose, data.status, data.error, ready, load]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export { CREATORS, fundedAmount };
