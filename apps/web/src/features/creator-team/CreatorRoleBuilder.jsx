// Creator role builder (flow v3 sections 9.4, 9.5, 11, 16). Permissions, labels, modules, binding and
// step-up markers, dependencies and templates all come from GET /creators/{id}/roles/catalog.
import { useMemo, useState } from "react";
import { ChevronDown, ChevronRight, Plus, Search } from "lucide-react";
import { api } from "../messaging/api.js";
import { Button, Card, CardHead, Chip, Confirm, Empty, Field, Input, Select } from "../../components/ui.jsx";
import { filterCatalog, moduleLabel, neededBy, roleSummary, templateKeys, withRequires, withoutDependents } from "./model.js";

const sameKeys = (a, b) => a.length === b.length && a.every((k) => b.includes(k));

export default function CreatorRoleBuilder({ creatorId, roles, catalog, index, reload, error: loadError }) {
  const [editor, setEditor] = useState(null);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [archive, setArchive] = useState(null);
  const templates = catalog?.templates || [];

  const start = (template) => {
    setError(""); setQuery("");
    if (!template) { setEditor({ id: null, name: "", description: "", keys: [], templateKey: null, templateBase: [] }); return; }
    const keys = templateKeys(template, index);
    setEditor({ id: null, name: template.name, description: template.description || "", keys, templateKey: template.key, templateBase: keys });
  };
  const edit = (role) => { setError(""); setEditor({ id: role.id, name: role.name, description: role.description || "", keys: withRequires(role.permissions, index), memberCount: role.member_count }); };

  const toggle = (key, on) => setEditor((e) => ({ ...e, keys: on ? withRequires([...e.keys, key], index) : withoutDependents(e.keys, key, index) }));
  const setModule = (module, mode) => setEditor((e) => {
    const all = module.permissions.map((p) => p.key);
    let keys = e.keys.filter((k) => !all.includes(k));
    if (mode === "view") keys = withRequires([...keys, ...module.permissions.filter((p) => p.risk === 0).map((p) => p.key)], index);
    if (mode === "all") keys = withRequires([...keys, ...all], index);
    // Clearing a module also clears whatever in other modules needed it.
    if (mode === "none") for (const k of all) keys = withoutDependents([...keys, k], k, index);
    return { ...e, keys };
  });

  const needs = useMemo(() => neededBy(editor?.keys, index), [editor, index]);
  const summary = useMemo(() => roleSummary(editor?.keys, index), [editor, index]);
  const visible = useMemo(() => filterCatalog(catalog?.modules, query), [catalog, query]);

  const save = async () => {
    setBusy(true); setError("");
    try {
      const name = editor.name.trim();
      const description = editor.description.trim() || null;
      if (editor.id) await api(`/creators/${creatorId}/roles/${editor.id}`, "PATCH", { name, description, permissions: editor.keys });
      else if (editor.templateKey && sameKeys(editor.keys, editor.templateBase)) await api(`/creators/${creatorId}/roles`, "POST", { name, description, template_key: editor.templateKey });
      else await api(`/creators/${creatorId}/roles`, "POST", { name, description, permissions: editor.keys });
      setEditor(null);
      await reload();
    } catch (e) { setError(e.message || "Could not save the role."); } finally { setBusy(false); }
  };

  const doArchive = async (role) => {
    setError("");
    try { await api(`/creators/${creatorId}/roles/${role.id}`, "DELETE"); await reload(); }
    catch (e) { setError(e.message || "Could not archive the role."); }
  };

  if (!catalog && !loadError) return <Card className="p-6 text-sm text-muted">Loading roles and permissions…</Card>;
  if (loadError && !catalog) return <Card className="p-6 text-sm"><p className="text-bad">Could not load the role catalog: {loadError}</p><Button className="mt-3" size="sm" variant="secondary" onClick={reload}>Retry</Button></Card>;

  if (!editor) {
    const active = roles.filter((r) => !r.archived_at);
    const archived = roles.filter((r) => r.archived_at);
    return (
      <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => start(null)}><Plus size={15} />New role</Button>
          <Select aria-label="Start from a template" className="h-9 w-64" value="" onChange={(e) => start(templates.find((t) => t.key === e.target.value))}>
            <option value="">Start from a template…</option>
            {templates.map((t) => <option key={t.key} value={t.key}>{t.name}</option>)}
          </Select>
          <span className="text-sm text-muted">Templates are a starting point. You choose every permission, and only you can build roles.</span>
        </div>
        {error && <p role="alert" className="text-sm text-bad">{error}</p>}
        {active.length === 0 ? <Empty title="No roles yet" text="Create your first role or start from a template. A manager needs a role before you can invite them." /> : (
          <div className="grid gap-3 md:grid-cols-2">
            {active.map((role) => (
              <Card key={role.id} className="p-4" data-testid="creator-role">
                <div className="flex items-start justify-between gap-2">
                  <div><p className="font-medium">{role.name}</p><p className="text-xs text-muted">{role.permissions.length} permissions · {role.member_count} {role.member_count === 1 ? "manager" : "managers"}</p></div>
                  <Chip tone="ok">Active</Chip>
                </div>
                {role.description && <p className="mt-2 text-sm text-muted">{role.description}</p>}
                <p className="mt-2 line-clamp-2 text-xs text-faint">{roleSummary(role.permissions, index).lines.join(" ")}</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button size="sm" variant="secondary" onClick={() => edit(role)}>Edit</Button>
                  <Button size="sm" variant="ghost" onClick={() => setArchive(role)}>Archive</Button>
                </div>
              </Card>
            ))}
          </div>
        )}
        {archived.length > 0 && <details className="text-sm"><summary className="cursor-pointer text-muted">Archived roles ({archived.length})</summary>
          <ul className="mt-2 space-y-1 text-muted">{archived.map((r) => <li key={r.id}>{r.name} · {r.permissions.length} permissions</li>)}</ul></details>}
        <Confirm open={!!archive} onClose={() => setArchive(null)} danger title={`Archive ${archive?.name}?`} cta="Archive"
          text={archive?.member_count ? `${archive.member_count} ${archive.member_count === 1 ? "manager uses" : "managers use"} this role and lose access until you give them another role.` : "No manager uses this role. It can no longer be assigned."}
          onConfirm={() => doArchive(archive)} />
      </div>
    );
  }

  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
      <Card>
        <CardHead title={editor.id ? `Edit ${editor.name || "role"}` : "New manager role"} sub="Needed permissions are added for you. Creator-only items (payout, identity, security, reviews and dispute decisions) can never be put in a role." />
        <div className="grid gap-4 p-5">
          {error && <p role="alert" className="text-sm text-bad">{error}</p>}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Role name"><Input value={editor.name} maxLength={120} onChange={(e) => setEditor({ ...editor, name: e.target.value })} placeholder="Deal Desk" /></Field>
            {!editor.id && <Field label="Start from"><Select value={editor.templateKey || ""} onChange={(e) => start(templates.find((t) => t.key === e.target.value))}>
              <option value="">Blank</option>
              {templates.map((t) => <option key={t.key} value={t.key}>{t.name}</option>)}
            </Select></Field>}
          </div>
          <Field label="Description"><Input value={editor.description} maxLength={500} onChange={(e) => setEditor({ ...editor, description: e.target.value })} /></Field>
          <label className="relative block"><Search size={14} className="absolute left-3 top-3 text-faint" /><Input className="pl-8" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search permissions, for example send file" /></label>
          <div className="max-h-[56vh] space-y-2 overflow-y-auto pr-1">
            {visible.length === 0 && <p className="text-sm text-muted">No permission matches "{query}".</p>}
            {visible.map((module) => {
              const full = catalog.modules.find((m) => m.key === module.key) || module;
              const count = full.permissions.filter((p) => editor.keys.includes(p.key)).length;
              const expanded = query.trim() ? true : !!open[module.key];
              return (
                <div key={module.key} className="rounded-lg border border-line">
                  <div className="flex flex-wrap items-center gap-2 px-3 py-2">
                    <button className="flex flex-1 items-center gap-1.5 text-left text-sm font-medium" aria-expanded={expanded} onClick={() => setOpen((o) => ({ ...o, [module.key]: !expanded }))}>
                      {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}{moduleLabel(module.key)}<span className="text-xs font-normal text-muted">{count}/{full.permissions.length}</span>
                    </button>
                    <div className="flex gap-1 text-xs">
                      <button className="rounded px-1.5 py-0.5 text-muted hover:bg-soft" onClick={() => setModule(full, "view")} title="Only the read-only items">View only</button>
                      <button className="rounded px-1.5 py-0.5 text-muted hover:bg-soft" onClick={() => setModule(full, "all")}>All</button>
                      <button className="rounded px-1.5 py-0.5 text-muted hover:bg-soft" onClick={() => setModule(full, "none")}>None</button>
                    </div>
                  </div>
                  {expanded && <div className="divide-y divide-line border-t border-line">
                    {module.permissions.map((p) => {
                      const on = editor.keys.includes(p.key);
                      const requiredBy = needs[p.key];
                      return (
                        <label key={p.key} className="flex cursor-pointer flex-wrap items-start gap-2 px-3 py-2 hover:bg-soft/60">
                          <input type="checkbox" className="mt-0.5 accent-[#0f6b5c]" checked={on} onChange={(e) => toggle(p.key, e.target.checked)} aria-describedby={`hint-${p.key}`} />
                          <span className="min-w-0 flex-1">
                            <span className="text-[13px]">{p.label}</span>
                            <span className="ml-2 inline-flex flex-wrap gap-1 align-middle">
                              {p.binding && <Chip tone="warn" className="!text-[10px]">Binding</Chip>}
                              {p.requires_step_up && <Chip tone="info" className="!text-[10px]">Step-up</Chip>}
                              <span className="text-[11px] text-faint">R{p.risk}</span>
                            </span>
                            <span id={`hint-${p.key}`} className="block text-[11px] text-faint">
                              {p.requires.length > 0 && `Needs ${p.requires.map((r) => index[r]?.label || r).join(", ")}`}
                              {p.requires.length > 0 && requiredBy ? " · " : ""}
                              {requiredBy && on && `Needed by ${requiredBy.join(", ")}`}
                            </span>
                          </span>
                        </label>
                      );
                    })}
                  </div>}
                </div>
              );
            })}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button disabled={busy || !editor.name.trim() || !editor.keys.length} onClick={save}>{busy ? "Saving…" : "Save role"}</Button>
            <Button variant="secondary" onClick={() => setEditor(null)}>Cancel</Button>
          </div>
        </div>
      </Card>
      <div className="space-y-4">
        <Card className="p-4" data-testid="role-summary">
          <p className="text-xs font-medium uppercase tracking-wide text-faint">Summary</p>
          {summary.lines.length === 0 ? <p className="mt-2 text-sm text-muted">Choose permissions to see what a manager with this role can do.</p> : (
            <ul className="mt-2 space-y-1.5 text-sm">{summary.lines.map((l) => <li key={l}>{l}</li>)}</ul>
          )}
          {summary.binding.length > 0 && <p className="mt-3 text-xs text-warn">Binding: {summary.binding.join(", ")}. With Ask me first on, these wait for you.</p>}
          {summary.stepUp.length > 0 && <p className="mt-2 text-xs text-info">Step-up verification: {summary.stepUp.join(", ")}.</p>}
          <p className="mt-3 text-xs text-muted">{editor.keys.length} permissions{editor.id ? ` · affects ${editor.memberCount || 0} ${editor.memberCount === 1 ? "manager" : "managers"} immediately` : ""}.</p>
        </Card>
      </div>
    </div>
  );
}
