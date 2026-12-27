import { useEffect, useMemo, useState } from "react";
import { Copy, History, Plus, Search, Users } from "lucide-react";
import { api } from "../messaging/api.js";
import { roleStepUp } from "../account/step-up.js";
import { useApp } from "../../store.jsx";
import { grants } from "../../lib/perms.js";
import { Button, Card, CardHead, Chip, Field, Input, Modal, Select } from "../../components/ui.jsx";

const SCOPES = ["own", "branch", "organization"];
const SCOPE_LABEL = { own: "Own", branch: "Branch", organization: "Company" };

export default function RoleBuilder() {
  const { session } = useApp();
  const orgId = session.orgId;
  const kind = session.workspace?.kind || "brand";
  const [roles, setRoles] = useState([]);
  const [modules, setModules] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [branches, setBranches] = useState([]);
  const [editor, setEditor] = useState(null);
  const [query, setQuery] = useState("");
  const [preview, setPreview] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [who, setWho] = useState(null);
  const [memberPreview, setMemberPreview] = useState(null);

  const loadRoles = () => api(`/organizations/${orgId}/roles`).then((r) => setRoles(r.roles)).catch((e) => setError(e.message));
  useEffect(() => { loadRoles(); }, [orgId]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    api(`/permissions?side=org&kind=${kind}`).then((r) => setModules(r.modules)).catch((e) => setError(e.message));
    api(`/role-templates?kind=${kind}`).then((r) => setTemplates(r.templates)).catch(() => setTemplates([]));
    api(`/organizations/${orgId}/membership`).then((m) => setBranches(m.organization?.branches || [])).catch(() => setBranches([]));
  }, [kind, orgId]);

  const actions = useMemo(() => {
    const map = {};
    for (const m of modules) for (const f of m.features) for (const a of f.actions) map[a.key] = { ...a, module: m.key, feature: f.key };
    return map;
  }, [modules]);

  const scopeOptions = (action) => {
    if (!action) return [];
    if (session.workspace?.owner) return action.scopes || [];
    const held = grants(session, action.key).map((g) => g.scope);
    if (!held.length) return [];
    const widest = Math.max(...held.map((s) => SCOPES.indexOf(s)));
    return (action.scopes || []).filter((s) => SCOPES.indexOf(s) <= widest);
  };

  const defaultScope = (action) => {
    const options = scopeOptions(action);
    if (editor?.branch_id && options.includes("branch")) return "branch";
    if (!editor?.branch_id && options.includes("organization")) return "organization";
    return options[0] || action?.scopes?.[0] || "own";
  };

  const expand = (grantsMap) => {
    const out = {};
    const add = (key, wanted) => {
      if (out[key]) return;
      const options = scopeOptions(actions[key]);
      const scope = options.includes(wanted) ? wanted
        : options.filter((s) => SCOPES.indexOf(s) <= SCOPES.indexOf(wanted)).pop() || options[0] || wanted;
      out[key] = { scope };
      for (const req of actions[key]?.requires || []) add(req, scope);
    };
    for (const [key, value] of Object.entries(grantsMap)) add(key, value.scope);
    return out;
  };

  const toggle = (action, checked) => {
    setEditor((current) => {
      const next = { ...current.grants };
      if (checked) next[action.key] = { scope: defaultScope(action) };
      else delete next[action.key];
      return { ...current, grants: expand(next) };
    });
  };

  const setScope = (key, scope) => setEditor((current) => ({ ...current, grants: { ...current.grants, [key]: { scope } } }));

  const neededBy = useMemo(() => {
    const map = {};
    if (!editor) return map;
    for (const key of Object.keys(editor.grants)) {
      for (const req of actions[key]?.requires || []) (map[req] ||= []).push(actions[key].description);
    }
    return map;
  }, [editor, actions]);

  // Preview is a dry run: the server applies dependency expansion, the subset rule and SoD checks.
  useEffect(() => {
    if (!editor) { setPreview(null); return; }
    const permissions = Object.entries(editor.grants).map(([key, value]) => ({ key, scope: value.scope }));
    const timer = setTimeout(() => {
      api(`/organizations/${orgId}/roles/preview`, "POST", {
        role_id: editor.id, branch_id: editor.branch_id || null, permissions,
      }).then(setPreview).catch((e) => setPreview({ can_save: false, errors: [e.message], warnings: [], permissions: [], summary: "", affects: 0 }));
    }, 250);
    return () => clearTimeout(timer);
  }, [editor, orgId]);

  const openRole = async (role, duplicate = false) => {
    const detail = await api(`/organizations/${orgId}/roles/${role.id}`);
    const grantsMap = {};
    for (const p of detail.permissions) grantsMap[p.key] = { scope: p.scope };
    setEditor({
      id: duplicate ? null : detail.id, name: duplicate ? `${detail.name} copy` : detail.name,
      description: detail.description || "", branch_id: detail.branch_id || "", grants: expand(grantsMap),
      history: detail.history || [], memberCount: detail.member_count, affected: detail.affected || [],
    });
  };

  const save = async () => {
    setBusy(true); setError("");
    try {
      const step = await roleStepUp(orgId);
      const body = {
        name: editor.name.trim(), description: editor.description.trim() || null,
        branch_id: editor.branch_id || null,
        permissions: Object.entries(editor.grants).map(([key, value]) => ({ key, scope: value.scope })),
        step_up_event_id: step,
      };
      if (editor.id) await api(`/organizations/${orgId}/roles/${editor.id}`, "PATCH", body);
      else await api(`/organizations/${orgId}/roles`, "POST", body);
      setEditor(null);
      await loadRoles();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  const archive = async (role) => {
    if (!window.confirm(`Archive ${role.name}? Members lose this role.`)) return;
    try {
      const step = await roleStepUp(orgId);
      await api(`/organizations/${orgId}/roles/${role.id}?step_up_event_id=${step}`, "DELETE");
      await loadRoles();
    } catch (e) { setError(e.message); }
  };

  const showWho = async (key) => {
    try { setWho(await api(`/organizations/${orgId}/permissions/${key}/holders`)); }
    catch (e) { setError(e.message); }
  };

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return modules.map((m) => ({
      ...m,
      features: m.features.map((f) => ({
        ...f,
        actions: f.actions.filter((a) => !q || `${a.description} ${a.key} ${m.key} ${f.key}`.toLowerCase().includes(q)),
      })).filter((f) => f.actions.length),
    })).filter((m) => m.features.length);
  }, [modules, query]);

  if (!editor) {
    return (
      <div className="@container space-y-gutter-lg">
        <div className="flex flex-wrap items-center gap-gutter-sm">
          <Button className="h-10" onClick={() => setEditor({ id: null, name: "", description: "", branch_id: "", grants: {}, history: [] })}><Plus size={15} />New role</Button>
          <Select className="w-60" value="" onChange={(e) => {
            const template = templates.find((t) => t.key === e.target.value);
            if (!template) return;
            const grantsMap = {};
            for (const p of template.permissions) grantsMap[p.key] = { scope: p.scope || "organization" };
            setEditor({ id: null, name: template.name, description: template.description, branch_id: "", grants: expand(grantsMap), history: [] });
          }}>
            <option value="">Start from a template…</option>
            {templates.map((t) => <option key={t.key} value={t.key}>{t.name}</option>)}
          </Select>
          <span className="type-body-md ml-auto text-on-surface-variant">{roles.length} roles · owner has every permission without a role</span>
        </div>
        {error && <p className="text-sm text-bad">{error}</p>}
        <div className="grid gap-gutter-md @min-[640px]:grid-cols-2">
          {roles.map((role) => (
            <Card key={role.id} className="flex flex-col p-gutter-xl">
              <div className="flex items-start justify-between gap-2">
                <div><p className="type-title-lg">{role.name}</p><p className="type-body-sm mt-0.5 text-on-surface-variant">{role.branch || "All branches"} · {role.permissions.length} permissions · affects {role.member_count} members</p></div>
                <Chip tone={role.archived_at ? "muted" : "highlight"}>{role.archived_at ? "Archived" : "Active"}</Chip>
              </div>
              {role.description && <p className="type-body-md mt-gutter-sm text-on-surface-variant">{role.description}</p>}
              <div className="mt-auto flex flex-wrap gap-gutter-sm pt-gutter-lg">
                <Button size="sm" variant="secondary" onClick={() => openRole(role)}>Edit</Button>
                <Button size="sm" variant="secondary" onClick={() => openRole(role, true)}><Copy size={13} />Duplicate</Button>
                <Button size="sm" variant="ghost" onClick={() => archive(role)}>Archive</Button>
              </div>
            </Card>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="@container">
    <div className="grid items-start gap-gutter-lg @min-[860px]:grid-cols-[1fr_300px]">
      <Card className="min-w-0 overflow-hidden">
        <CardHead title={editor.id ? "Edit role" : "New role"} sub="Only permissions you hold can be granted. Dependencies are added automatically." />
        <div className="grid gap-gutter-lg p-gutter-xl">
          {error && <p className="text-sm text-bad">{error}</p>}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Role name"><Input value={editor.name} onChange={(e) => setEditor({ ...editor, name: e.target.value })} placeholder="Mumbai Chat Only" /></Field>
            <Field label="Applies to"><Select value={editor.branch_id} onChange={(e) => setEditor({ ...editor, branch_id: e.target.value })}>
              <option value="">All branches</option>
              {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </Select></Field>
          </div>
          <Field label="Description"><Input value={editor.description} onChange={(e) => setEditor({ ...editor, description: e.target.value })} /></Field>
          <label className="relative block"><Search size={14} className="absolute left-3 top-3 text-faint" /><Input className="pl-8" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search permissions, for example send file" /></label>
          <div className="max-h-[52vh] space-y-4 overflow-y-auto pr-1">
            {visible.map((module) => (
              <div key={module.key}>
                <p className="type-label-sm uppercase text-on-surface-variant">{module.key}</p>
                {module.features.map((feature) => (
                  <div key={feature.key} className="mt-2">
                    <p className="type-title-md">{feature.key}</p>
                    <div className="mt-1 divide-y divide-card-border rounded-lg border border-card-border">
                      {feature.actions.map((action) => {
                        const selected = !!editor.grants[action.key];
                        const options = scopeOptions(action);
                        return (
                          <div key={action.key} className="flex flex-wrap items-center gap-2 px-3 py-2">
                            <input type="checkbox" className="accent-ink" checked={selected} disabled={!options.length && !selected}
                              onChange={(e) => toggle(action, e.target.checked)} />
                            <div className="min-w-0 flex-1">
                              <p className="text-[13px]">{action.description} <span className="text-faint">R{action.risk}</span></p>
                              <p className="text-[11px] text-faint">{action.key}{neededBy[action.key] ? ` · needed by ${neededBy[action.key][0]}` : ""}{action.owner_only ? " · owner only" : ""}</p>
                            </div>
                            {selected && <Select className="h-8 w-32 text-xs" value={editor.grants[action.key].scope} onChange={(e) => setScope(action.key, e.target.value)}>
                              {options.map((s) => <option key={s} value={s}>{SCOPE_LABEL[s]}</option>)}
                            </Select>}
                            <button className="text-xs text-accent" onClick={() => showWho(action.key)} title="Who has this permission"><Users size={13} /></button>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button disabled={busy || !editor.name.trim() || !Object.keys(editor.grants).length} onClick={save}>{busy ? "Saving…" : "Save role"}</Button>
            <Button variant="secondary" onClick={() => setEditor(null)}>Cancel</Button>
            <Button variant="secondary" onClick={() => setMemberPreview(true)}>Preview as member</Button>
          </div>
        </div>
      </Card>

      <div className="space-y-gutter-lg">
        <Card className="p-gutter-xl">
          <p className="type-label-sm uppercase text-on-surface-variant">Summary</p>
          <p className="mt-2 text-sm">{preview?.summary || "Choose permissions to see a plain-language summary."}</p>
          <p className="mt-3 text-xs text-muted">Affects {preview?.affects ?? editor.memberCount ?? 0} members.</p>
          {preview?.errors?.map((e) => <p key={e} className="mt-2 text-sm text-bad">{e}</p>)}
          {preview?.warnings?.map((w) => <p key={w} className="mt-2 text-sm text-warn">{w}</p>)}
        </Card>
        {!!editor.history?.length && <Card className="p-gutter-xl">
          <p className="type-label-sm flex items-center gap-gutter-sm uppercase text-on-surface-variant"><History size={13} />Change history</p>
          <ul className="mt-2 space-y-2">{editor.history.slice(0, 8).map((h) => <li key={h.id} className="text-xs"><span className="font-medium">{h.action}</span> · {h.actor_name || "System"}<br /><span className="text-faint">{new Date(h.occurred_at).toLocaleString()}</span></li>)}</ul>
        </Card>}
      </div>

      <Modal open={!!who} onClose={() => setWho(null)} title={`Who has ${who?.key || "this permission"}`}>
        <div className="space-y-3">
          <div><p className="text-xs font-medium text-muted">Roles</p>{who?.roles?.length ? who.roles.map((r) => <p key={r.id} className="text-sm">{r.name} · {r.scope} · {r.members} members</p>) : <p className="text-sm text-muted">No role grants it.</p>}</div>
          <div><p className="text-xs font-medium text-muted">People</p>{who?.members?.length ? who.members.map((m, i) => <p key={i} className="text-sm">{m.name} · {m.role_name}{m.branch ? ` · ${m.branch}` : ""}</p>) : <p className="text-sm text-muted">Nobody has it.</p>}</div>
        </div>
      </Modal>
      <Modal open={!!memberPreview} onClose={() => setMemberPreview(null)} title="Preview as member" wide>
        <p className="text-sm text-muted">A member with only this role sees the following. Other roles add more; the server still checks every action.</p>
        <p className="mt-3 text-sm">{preview?.summary}</p>
        <ul className="mt-3 max-h-72 list-disc overflow-y-auto pl-5 text-sm">
          {(preview?.permissions || []).map((p) => <li key={p.key}>{p.key} · {p.scope}</li>)}
        </ul>
      </Modal>
    </div>
    </div>
  );
}