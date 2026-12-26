import { useState } from "react";
import { Lock, Plus, Trash2 } from "lucide-react";
import { authorize } from "../../lib/perms.js";
import { Button, Card, CardHead, Chip, Field, Input, Select, Textarea, Toggle } from "../../components/ui.jsx";

// Media Kit parts a creator or manager edits. Every list (platforms, languages) and limit comes from the API;
// every button is disabled with a reason when the manager's role lacks the key. The server checks again.
const useCan = (state, session) => (type) => authorize(state, session, { type });

export function DetailsCard({ extras, state, session, act }) {
  const can = useCan(state, session);
  const edit = can("PROFILE_BIO_SAVE");
  const p = extras.profile || {};
  const [headline, setHeadline] = useState(p.headline || "");
  const [city, setCity] = useState(p.city || "");
  const [bio, setBio] = useState(p.bio || "");
  const [languages, setLanguages] = useState(p.languages || []);
  const max = extras.options.limits.max_languages;
  const toggle = (code) => setLanguages((cur) => (cur.includes(code) ? cur.filter((c) => c !== code) : [...cur, code]));
  return (
    <Card>
      <CardHead title="About you" sub={edit.ok ? "Shown on your Media Kit." : edit.reason} />
      <div className="space-y-4 p-5">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Headline"><Input value={headline} maxLength={240} disabled={!edit.ok} onChange={(e) => setHeadline(e.target.value)} /></Field>
          <Field label="City"><Input value={city} maxLength={120} disabled={!edit.ok} onChange={(e) => setCity(e.target.value)} /></Field>
        </div>
        <Field label="Bio"><Textarea value={bio} maxLength={5000} disabled={!edit.ok} onChange={(e) => setBio(e.target.value)} /></Field>
        <Field label="Languages" hint={max ? `Up to ${max}.` : undefined}>
          <div className="flex flex-wrap gap-2">
            {extras.options.languages.map((l) => {
              const on = languages.includes(l.code);
              return (
                <button key={l.code} type="button" disabled={!edit.ok || (!on && max && languages.length >= max)} onClick={() => toggle(l.code)}
                  className={`rounded-full border px-3 py-1 text-xs ${on ? "border-accent bg-accent/10 text-accent" : "border-line text-muted"} disabled:opacity-50`}>{l.label}</button>
              );
            })}
          </div>
        </Field>
        <Button disabled={!edit.ok} title={edit.ok ? "" : edit.reason} onClick={() => act("PROFILE_BIO_SAVE", { bio, headline, city, languages })}>Save details</Button>
      </div>
    </Card>
  );
}

export function PlatformsCard({ extras, state, session, act }) {
  const can = useCan(state, session);
  const edit = can("PLATFORMS_SAVE");
  const [rows, setRows] = useState(() => extras.platforms.map((p) => ({ platform: p.platform, handle: p.handle, profile_url: p.profile_url || "", followers: p.followers })));
  const options = extras.options.platforms;
  const max = extras.options.limits.max_platforms;
  const add = () => setRows((cur) => [...cur, { platform: options[0]?.code || "", handle: "", profile_url: "" }]);
  const set = (i, patch) => setRows((cur) => cur.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  return (
    <Card>
      <CardHead title="Platforms" sub={edit.ok ? "Handles brands see. Follower numbers come from a stats refresh, not from typing." : edit.reason}
        action={<Button size="sm" variant="secondary" disabled={!edit.ok || (max && rows.length >= max)} onClick={add}><Plus size={13} />Add</Button>} />
      <div className="space-y-3 p-5">
        {rows.length === 0 && <p className="text-sm text-muted">No platforms listed yet.</p>}
        {rows.map((r, i) => (
          <div key={i} className="grid gap-2 sm:grid-cols-[9rem_1fr_1.4fr_auto]">
            <Select value={r.platform} disabled={!edit.ok} onChange={(e) => set(i, { platform: e.target.value })}>{options.map((o) => <option key={o.code} value={o.code}>{o.label}</option>)}</Select>
            <Input placeholder="handle" value={r.handle} disabled={!edit.ok} onChange={(e) => set(i, { handle: e.target.value })} />
            <Input placeholder="https://profile link (optional)" value={r.profile_url} disabled={!edit.ok} onChange={(e) => set(i, { profile_url: e.target.value })} />
            <Button size="sm" variant="secondary" disabled={!edit.ok} aria-label="Remove platform" onClick={() => setRows((cur) => cur.filter((_, j) => j !== i))}><Trash2 size={13} /></Button>
          </div>
        ))}
        <Button disabled={!edit.ok} title={edit.ok ? "" : edit.reason} onClick={() => act("PLATFORMS_SAVE", { platforms: rows })}>Save platforms</Button>
      </div>
    </Card>
  );
}

function MediaSlot({ kind, label, slot, uploads, edit, act }) {
  const accept = (uploads?.types || []).map((t) => t.mime_type).join(",");
  const maxMb = Math.max(0, ...(uploads?.types || []).map((t) => t.max_mb));
  return (
    <div className="space-y-2">
      <p className="text-sm font-medium">{label}</p>
      <div className={`overflow-hidden rounded-lg border border-line bg-soft ${kind === "avatar" ? "h-24 w-24" : "h-28 w-full"}`}>
        {slot?.url ? <img src={slot.url} alt={label} className="h-full w-full object-cover" /> : <div className="flex h-full items-center justify-center px-2 text-center text-xs text-muted">{slot ? "Being scanned" : "Not set"}</div>}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label className={`inline-flex h-8 cursor-pointer items-center rounded-lg border border-line px-3 text-xs ${edit.ok ? "hover:bg-soft" : "pointer-events-none opacity-50"}`} title={edit.ok ? "" : edit.reason}>
          {slot ? "Replace" : "Upload"}
          <input type="file" accept={accept} className="hidden" disabled={!edit.ok} onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ""; if (file) act("MEDIA_SET", { kind, file }); }} />
        </label>
        {slot && <Button size="sm" variant="secondary" disabled={!edit.ok} onClick={() => act("MEDIA_CLEAR", { kind })}>Remove</Button>}
        {maxMb > 0 && <span className="text-xs text-muted">Up to {maxMb} MB</span>}
      </div>
    </div>
  );
}

export function MediaCard({ extras, state, session, act }) {
  const edit = useCan(state, session)("MEDIA_SET");
  return (
    <Card>
      <CardHead title="Photo and cover" sub={edit.ok ? "Files are scanned before anyone can see them." : edit.reason} />
      <div className="grid gap-5 p-5 sm:grid-cols-[auto_1fr]">
        <MediaSlot kind="avatar" label="Profile photo" slot={extras.media.avatar} uploads={extras.options.uploads.avatar} edit={edit} act={act} />
        <MediaSlot kind="cover" label="Cover image" slot={extras.media.cover} uploads={extras.options.uploads.cover} edit={edit} act={act} />
      </div>
    </Card>
  );
}

export function VisibilityCard({ extras, state, session, act }) {
  const toggle = useCan(state, session)("DISCOVERABLE_SET");
  const on = extras.profile?.is_discoverable !== false;
  return (
    <Card>
      <CardHead title="Discoverability" sub="Whether brands can find you in Discover." />
      <div className="flex items-center gap-3 p-5 text-sm">
        <Toggle checked={on} disabled={!toggle.ok} onChange={(value) => act("DISCOVERABLE_SET", { value })} />
        <span>{on ? "Brands can find you" : "Hidden from Discover"}</span>
        {!toggle.ok && <Chip tone="muted"><Lock size={11} />Creator only</Chip>}
      </div>
    </Card>
  );
}

const TONE = { pending: "info", accepted: "ok", rejected: "bad", withdrawn: "muted" };
const label = (s) => [s.platform, s.deliverable_type].filter(Boolean).join(" ");

export function RateSuggestionsCard({ extras, state, session, act, currency }) {
  const can = useCan(state, session);
  const suggest = can("RATE_SUGGEST");
  const decide = can("RATE_SUGGESTION_DECIDE");
  const mine = session.isManager;
  const [form, setForm] = useState({ platform: "", deliverable_type: "", amount: "", currency, note: "" });
  const set = (patch) => setForm((cur) => ({ ...cur, ...patch }));
  const list = extras.suggestions;
  if (mine && !suggest.ok && list.length === 0) return null;
  return (
    <Card>
      <CardHead title="Rate suggestions" sub={mine ? (suggest.ok ? "Suggest a rate. Only the creator can change the rate card." : suggest.reason) : "Your manager suggests, you accept or reject."} />
      <div className="space-y-4 p-5">
        {mine && suggest.ok && (
          <div className="space-y-3 rounded-lg border border-line p-3">
            <div className="grid gap-2 sm:grid-cols-2">
              <Field label="Platform"><Select value={form.platform} onChange={(e) => set({ platform: e.target.value })}><option value="">Any platform</option>{extras.options.platforms.map((o) => <option key={o.code} value={o.code}>{o.label}</option>)}</Select></Field>
              <Field label="Deliverable"><Input value={form.deliverable_type} placeholder="Reel" onChange={(e) => set({ deliverable_type: e.target.value })} /></Field>
              <Field label="Suggested amount"><Input type="number" min="0" value={form.amount} onChange={(e) => set({ amount: e.target.value })} /></Field>
              <Field label="Currency"><Input value={form.currency} maxLength={3} onChange={(e) => set({ currency: e.target.value.toUpperCase() })} /></Field>
            </div>
            <Field label="Why (optional)"><Textarea value={form.note} onChange={(e) => set({ note: e.target.value })} /></Field>
            <Button onClick={async () => { if (await act("RATE_SUGGEST", { line: form })) setForm({ ...form, deliverable_type: "", amount: "", note: "" }); }}>Send suggestion</Button>
          </div>
        )}
        {list.length === 0 ? <p className="text-sm text-muted">No suggestions yet.</p> : (
          <ul className="divide-y divide-line">
            {list.map((s) => (
              <li key={s.id} className="flex flex-wrap items-center gap-3 py-3 text-sm">
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{label(s)}: {Intl.NumberFormat("en-IN").format(Number(s.amount))} {s.currency}{s.current_amount != null && <span className="font-normal text-muted"> (now {Intl.NumberFormat("en-IN").format(Number(s.current_amount))})</span>}</p>
                  <p className="text-xs text-muted">{s.manager_name}{s.note ? `: ${s.note}` : ""}</p>
                </div>
                <Chip tone={TONE[s.status] || "muted"}>{s.status}</Chip>
                {s.status === "pending" && !mine && <>
                  <Button size="sm" disabled={!decide.ok} title={decide.ok ? "" : decide.reason} onClick={() => act("RATE_SUGGESTION_DECIDE", { id: s.id, accept: true })}>Accept</Button>
                  <Button size="sm" variant="secondary" disabled={!decide.ok} onClick={() => act("RATE_SUGGESTION_DECIDE", { id: s.id, accept: false })}>Reject</Button>
                </>}
                {s.status === "pending" && mine && <Button size="sm" variant="secondary" disabled={!can("RATE_SUGGESTION_WITHDRAW").ok} onClick={() => act("RATE_SUGGESTION_WITHDRAW", { id: s.id })}>Withdraw</Button>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}
