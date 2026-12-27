import { useEffect, useMemo, useRef, useState } from "react";
import { Image as ImageIcon, Plus, Send, Trash2 } from "lucide-react";
import { api } from "../messaging/api.js";
import { useApp } from "../../store.jsx";
import { creatorById } from "../../lib/data.js";
import { Button, Card, Chip, Empty, Field, Input, Select, Textarea } from "../../components/ui.jsx";
import { ErrorState, FormError, Skeleton, useResource } from "../team/common.jsx";
import { acceptOf, failure, openSigned, sizeHint, uploadFile, day } from "./api.js";

const STATE = { new: ["New", "info"], changed: ["Edited", "warn"], removed: ["Removed on publish", "bad"], published: null };
const CONSENT = { pending: ["Waiting for the creator", "warn"], granted: ["Creator agreed", "ok"], declined: ["Creator declined", "bad"] };
const BASIC_FIELDS = [["name", "Company name"], ["tagline", "Tagline"], ["industry", "Industry"], ["company_size", "Company size"],
  ["website_url", "Website"], ["hq_country", "Country code (e.g. IN)"], ["founded_year", "Founded"]];
const PLACEHOLDERS = { company_size: "e.g. 50-200 employees", website_url: "https://", founded_year: "YYYY" };
const FIELD = "rounded-lg bg-surface-container-low";
const CARD = "flex flex-col gap-gutter-lg p-gutter-xl";
const label = (text) => <span className="text-on-surface-variant">{text}</span>;

const Head = ({ title, sub, action }) => (
  <div className="flex flex-wrap items-start justify-between gap-gutter-md">
    <div>
      <h3 className="type-title-lg text-on-surface">{title}</h3>
      {sub && <p className="type-body-sm mt-0.5 text-on-surface-variant">{sub}</p>}
    </div>
    {action}
  </div>
);

// The company page as a draft: edits wait until someone with the publish permission publishes them.
// Every control is disabled when the role lacks the key that the server checks on that endpoint.
export default function PortfolioEditor({ session }) {
  const orgId = session.orgId;
  const base = `/organizations/${orgId}/portfolio`;
  const res = useResource(() => api(base), [base]);
  const { state } = useApp();
  const [basics, setBasics] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState("");
  useEffect(() => { if (res.data) setBasics(Object.fromEntries([...BASIC_FIELDS.map(([k]) => k), "description"].map((k) => [k, res.data.basics[k] ?? ""]))); }, [res.data]);

  const completed = useMemo(() => state.deals.filter((d) => ["completed", "closed"].includes(d.status)), [state.deals]);
  if (res.loading && !res.data) return <Skeleton rows={4} />;
  if (res.error) return <ErrorState what="the company page" error={res.error} onRetry={res.retry} />;
  if (!basics) return null;
  const { can, kinds, branches } = res.data;
  const mayEdit = (section) => { const kind = kinds.find((x) => x.kind === section.kind); return !!kind && kind.can_edit && (kind.scope !== "branch" || kind.branch_ids.includes(section.branch_id)); };

  const run = (label, work) => async () => {
    setBusy(label); setError(null); setNotice(null);
    try { await work(); await res.retry(); } catch (e) { setError(failure(e)); } finally { setBusy(""); }
  };
  const saveBasics = run("basics", async () => {
    const changes = {};
    for (const [k] of [...BASIC_FIELDS, ["description"]]) {
      const was = res.data.basics[k] ?? "";
      if (String(basics[k]) !== String(was)) changes[k] = basics[k] === "" ? null : k === "founded_year" ? Number(basics[k]) : basics[k];
    }
    if (Object.keys(changes).length) await api(base + "/basics", "PATCH", changes);
  });
  const publish = run("publish", async () => {
    const out = await api(base + "/publish", "POST", {});
    setNotice(out.skipped.length ? `Published. ${out.skipped.length} case stud${out.skipped.length === 1 ? "y was" : "ies were"} held back until the creator agrees.` : "Published. The public page is up to date.");
  });

  return (
    <div className="soft-load @container space-y-gutter-lg">
      <Card className="flex flex-wrap items-center gap-gutter-md px-gutter-xl py-gutter-md">
        <Chip tone={res.data.has_changes ? "warn" : "highlight"}>{res.data.has_changes ? "Unpublished changes" : "Up to date"}</Chip>
        <span className="type-body-md min-w-0 flex-1 text-on-surface-variant">{res.data.last_published_at ? `Last published ${day(res.data.last_published_at)}.` : "Not published yet."} {!can.publish && "Your role cannot publish."}</span>
        {can.publish && <Button className="rounded-lg px-gutter-lg type-label-md disabled:border-card-border disabled:bg-surface-container disabled:text-on-surface-variant disabled:opacity-100" disabled={!res.data.has_changes || !!busy} onClick={publish}><Send size={14} />{busy === "publish" ? "Publishing" : "Publish changes"}</Button>}
      </Card>
      {notice && <p role="status" className="type-body-md text-ok">{notice}</p>}
      <FormError error={error} />

      <Card className={CARD}>
        <Head title="Company details" sub={can.basics ? "Shown on your public page once published." : "Your role cannot edit the company details."} />
        <div className="grid gap-gutter-lg @min-[640px]:grid-cols-2">
          {BASIC_FIELDS.map(([k, name]) => (
            <Field key={k} label={label(name)}><Input className={FIELD} value={basics[k]} placeholder={PLACEHOLDERS[k]} type={k === "founded_year" ? "number" : "text"} disabled={!can.basics} onChange={(e) => setBasics({ ...basics, [k]: e.target.value })} /></Field>
          ))}
          <Field label={label("Description")} className="@min-[640px]:col-span-2"><Textarea className={FIELD} rows={3} value={basics.description} disabled={!can.basics} onChange={(e) => setBasics({ ...basics, description: e.target.value })} /></Field>
        </div>
        {can.basics && <div><Button className="rounded-lg" disabled={!!busy} onClick={saveBasics}>Save details</Button></div>}
      </Card>

      <Card className={CARD}>
        <Head title="Logo and cover" sub={can.media ? `Images only. ${sizeHint(res.data.upload_rules)}.` : "Your role cannot change the logo or cover."} />
        <div className="grid gap-gutter-lg @min-[640px]:grid-cols-2">
          {[["logo_file_id", "Logo", res.data.logo], ["cover_file_id", "Cover", res.data.cover]].map(([key, label, file]) => (
            <FilePick key={key} label={label} file={file} disabled={!can.media || !!busy} rules={res.data.upload_rules}
              onView={() => openSigned(`${base}/files/${file.id}/download`).catch((e) => setError(failure(e)))}
              onPick={(f) => run(key, async () => { const id = await uploadFile(base + "/uploads", f); await api(base + "/basics", "PATCH", { [key]: id }); })()} />
          ))}
        </div>
      </Card>

      {kinds.filter((kind) => kind.can_edit).length > 0 && <AddSection kinds={kinds} branches={branches} completed={completed} disabled={!!busy} onAdd={(body) => run("add", () => api(base + "/sections", "POST", body))()} />}

      {res.data.sections.length === 0 ? <Empty title="No sections yet" text="Add a gallery, case studies or a branch section." /> : res.data.sections.map((s) => (
        <Section key={s.id} section={s} kind={kinds.find((x) => x.kind === s.kind)} editable={mayEdit(s)} base={base} rules={res.data.upload_rules} busy={!!busy} run={run} setError={setError} />
      ))}
    </div>
  );
}

function FilePick({ label, file, disabled, rules, onPick, onView }) {
  const input = useRef(null);
  return (
    <div className="min-w-0 rounded-lg border border-card-border bg-surface-container-low p-gutter-lg">
      <p className="type-title-md text-on-surface">{label}</p>
      <p className="type-body-md mt-0.5 mb-gutter-sm break-words text-on-surface-variant">{file ? <>{file.name} <button className="text-on-surface underline underline-offset-2" onClick={onView}>View</button></> : "Not set"}</p>
      <input ref={input} type="file" hidden accept={acceptOf({ types: (rules?.types || []).filter((t) => t.mime_type.startsWith("image/")) })} onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) onPick(f); }} />
      {!disabled && <Button size="sm" variant="secondary" onClick={() => input.current?.click()}><ImageIcon size={14} />{file ? "Replace" : "Upload"}</Button>}
    </div>
  );
}

function AddSection({ kinds, branches, completed, disabled, onAdd }) {
  const editable = kinds.filter((k) => k.can_edit);
  const [form, setForm] = useState({ kind: editable[0].kind, branch_id: "", title: "", body: "", creator_id: "" });
  const kind = kinds.find((k) => k.kind === form.kind);
  const places = kind.scope === "branch" ? branches.filter((b) => kind.branch_ids.includes(b.id)) : [];
  const creators = [...new Map(completed.map((d) => [d.creatorId, creatorById(d.creatorId)?.name || d.creatorId])).entries()];
  const ready = form.title.trim() && (kind.scope !== "branch" || form.branch_id);
  const add = () => { onAdd({ kind: form.kind, title: form.title, ...(form.body.trim() ? { body: form.body } : {}), ...(kind.scope === "branch" ? { branch_id: form.branch_id } : {}), ...(kind.allows_creator && form.creator_id ? { creator_id: form.creator_id } : {}) }); setForm({ ...form, title: "", body: "", creator_id: "" }); };
  return (
    <Card className={CARD}>
      <Head title="Add a section" sub="Gallery and case studies belong to the company. Branch sections belong to one branch." />
      <div className="grid gap-gutter-lg @min-[640px]:grid-cols-2">
        <Field label={label("Kind")}><Select className={FIELD} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value, branch_id: "", creator_id: "" })}>{editable.map((k) => <option key={k.kind} value={k.kind}>{k.label}</option>)}</Select></Field>
        {kind.scope === "branch" && <Field label={label("Branch")}><Select className={FIELD} value={form.branch_id} onChange={(e) => setForm({ ...form, branch_id: e.target.value })}><option value="">Choose a branch</option>{places.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</Select></Field>}
        {kind.allows_creator && <Field label={label("Featured creator (optional)")} hint="They must agree before this is published."><Select className={FIELD} value={form.creator_id} onChange={(e) => setForm({ ...form, creator_id: e.target.value })}><option value="">None</option>{creators.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</Select></Field>}
        <Field label={label("Title")}><Input className={FIELD} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field>
        <Field label={label("Text")} className="@min-[640px]:col-span-2"><Textarea className={FIELD} value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} /></Field>
      </div>
      <div><Button className="rounded-lg" disabled={disabled || !ready} onClick={add}><Plus size={14} />Add section</Button></div>
    </Card>
  );
}

function Section({ section, kind, editable, base, rules, busy, run, setError }) {
  const [text, setText] = useState({ title: section.title, body: section.body ?? "" });
  const input = useRef(null);
  useEffect(() => setText({ title: section.title, body: section.body ?? "" }), [section.title, section.body]);
  const path = `${base}/sections/${section.id}`;
  const badge = STATE[section.state];
  const dirty = text.title !== section.title || text.body !== (section.body ?? "");
  const full = section.media.filter((m) => m.state !== "removed").length >= (kind?.max_media ?? 0);
  return (
    <Card className={CARD}>
      <Head title={`${kind?.label || section.kind}${section.branch ? `, ${section.branch}` : ""}`}
        action={<span className="flex flex-wrap items-center gap-2">{badge && <Chip tone={badge[1]}>{badge[0]}</Chip>}{section.creator && <Chip tone={CONSENT[section.creator.consent_status][1]}>{section.creator.name}: {CONSENT[section.creator.consent_status][0]}</Chip>}</span>} />
      <div className="space-y-gutter-md">
        <Field label={label("Title")}><Input className={FIELD} value={text.title} disabled={!editable} onChange={(e) => setText({ ...text, title: e.target.value })} /></Field>
        <Field label={label("Text")}><Textarea className={FIELD} value={text.body} disabled={!editable} onChange={(e) => setText({ ...text, body: e.target.value })} /></Field>
        {section.media.length > 0 && (
          <ul className="type-body-md divide-y divide-card-border rounded-lg border border-card-border text-on-surface">
            {section.media.map((m) => (
              <li key={m.id} className="flex items-center gap-gutter-md px-gutter-md py-gutter-sm">
                <ImageIcon size={14} className="text-on-surface-variant" /><span className="min-w-0 flex-1 truncate">{m.file?.name}{m.caption ? `, ${m.caption}` : ""}</span>
                {m.state !== "published" && <Chip tone={m.state === "new" ? "info" : "bad"}>{m.state === "new" ? "New" : "Removed on publish"}</Chip>}
                {m.file?.scan_status === "clean" ? <button className="underline underline-offset-2" onClick={() => openSigned(`${base}/files/${m.file_id}/download`).catch((e) => setError(failure(e)))}>View</button> : <span className="type-body-sm text-on-surface-variant">Scanning</span>}
                {editable && m.state !== "removed" && <button aria-label="Remove file" className="rounded-full p-1 text-on-surface-variant hover:text-bad" onClick={run("media", () => api(`${path}/media/${m.id}`, "DELETE"))}><Trash2 size={14} /></button>}
              </li>
            ))}
          </ul>
        )}
        {editable && (
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" disabled={busy || !dirty || !text.title.trim()} onClick={run("section", () => api(path, "PATCH", { title: text.title, body: text.body.trim() || null }))}>Save text</Button>
            {kind?.max_media > 0 && <>
              <input ref={input} type="file" hidden accept={acceptOf(rules)} onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) run("media", async () => { const id = await uploadFile(base + "/uploads", f); await api(path + "/media", "POST", { file_id: id, caption: f.name.replace(/\.[^.]+$/, "") }); })(); }} />
              <Button size="sm" variant="secondary" disabled={busy || full} title={full ? `Up to ${kind.max_media} files` : ""} onClick={() => input.current?.click()}><ImageIcon size={14} />Add a file</Button>
            </>}
            <Button size="sm" variant="secondary" disabled={busy || section.state === "removed"} onClick={run("section", () => api(path, "DELETE"))}><Trash2 size={14} />Remove section</Button>
          </div>
        )}
        {!editable && <p className="type-body-sm text-on-surface-variant">Your role cannot edit this section.</p>}
      </div>
    </Card>
  );
}
