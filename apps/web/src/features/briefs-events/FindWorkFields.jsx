// Brand-side inputs for the data creators filter on in Find Work: deliverable format, paid or barter, location and
// language on a brief, plus its platforms and genres; who may join, where, the online link, genres and expected content on an event.
// The choices come from the API (GET /brief-options, GET /creators/genres).
import { useEffect, useState } from "react";
import { api } from "../messaging/api.js";
import { Field, Input, Select } from "../../components/ui.jsx";

// Every list defaults to empty so a missing key (for example an API that predates it) cannot crash the form.
const EMPTY = { platforms: [], formats: [], languages: [], compensation: [], location: [], genres: [] };
let cache = null;
export function useBriefOptions() {
  const [data, setData] = useState(cache);
  useEffect(() => {
    if (cache) return;
    Promise.all([api("/brief-options"), api("/creators/genres")])
      .then(([o, g]) => { cache = { ...EMPTY, ...o, genres: g?.genres || [] }; setData(cache); })
      .catch(() => setData(EMPTY));
  }, []);
  return data || EMPTY;
}

export const briefExtrasOf = (b = {}) => ({
  compensation: b.compensation || "paid", location_mode: b.location_mode || "", location_city: b.location_city || "", language: b.language || "",
});
export const briefExtrasBody = (x) => ({
  compensation: x.compensation || "paid", location_mode: x.location_mode || null,
  location_city: x.location_mode && x.location_mode !== "remote" && x.location_city.trim() ? x.location_city.trim() : null,
  language: x.language || null,
});

export function BriefExtraFields({ value, onChange }) {
  const o = useBriefOptions();
  const set = (k, v) => onChange({ ...value, [k]: v });
  return (
    <>
      <Field label="Paid or barter"><Select value={value.compensation} onChange={(e) => set("compensation", e.target.value)}>
        {(o.compensation.length ? o.compensation : [{ value: "paid", label: "Paid" }]).map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}</Select></Field>
      <Field label="Content language"><Select value={value.language} onChange={(e) => set("language", e.target.value)}>
        <option value="">Any language</option>{o.languages.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}</Select></Field>
      <Field label="Where the work happens"><Select value={value.location_mode} onChange={(e) => set("location_mode", e.target.value)}>
        <option value="">Not specified</option>{o.location.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}</Select></Field>
      {value.location_mode && value.location_mode !== "remote"
        ? <Field label="City"><Input value={value.location_city} maxLength={120} onChange={(e) => set("location_city", e.target.value)} /></Field>
        : <span className="hidden sm:block" />}
    </>
  );
}

// One format per deliverable line. `titles` are the deliverable titles; `formats` maps title -> code.
export function DeliverableFormats({ titles, formats, onChange }) {
  const o = useBriefOptions();
  if (!titles.length || !o.formats.length) return null;
  return (
    <Field label="Deliverable formats" hint="Creators filter and compare rates by format." className="sm:col-span-2">
      <ul className="space-y-1.5">
        {titles.map((t) => (
          <li key={t} className="flex items-center gap-3 text-sm"><span className="min-w-0 flex-1 truncate">{t}</span>
            <Select aria-label={`Format of ${t}`} className="w-44" value={formats[t] || ""} onChange={(e) => onChange({ ...formats, [t]: e.target.value || undefined })}>
              <option value="">Not set</option>{o.formats.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
            </Select></li>
        ))}
      </ul>
    </Field>
  );
}

export const eventExtrasOf = (e = {}) => ({
  verified_creators_only: e.verified_creators_only ?? true, min_followers: e.min_followers ?? "", venue_address: e.venue_address || "",
  online_url: e.online_url || "", genres: e.genres || [], deliverables: (e.deliverables || []).map((d) => ({ title: d.title, platform: d.platform || null, format: d.format || "", due_at: d.due_at || null })),
});
export const eventExtrasBody = (x, { locked = false } = {}) => ({
  ...(locked ? {} : { verified_creators_only: !!x.verified_creators_only, min_followers: x.min_followers === "" ? null : Number(x.min_followers) }),
  venue_address: x.venue_address.trim() || null, online_url: x.online_url.trim() || null, genres: x.genres,
  deliverables: x.deliverables.filter((d) => d.title.trim()).map((d) => ({ title: d.title.trim(), platform: d.platform || null, format: d.format || null, due_at: d.due_at || null })),
});

export function EventExtraFields({ value, onChange, locked = false }) {
  const o = useBriefOptions();
  const set = (k, v) => onChange({ ...value, [k]: v });
  const lines = value.deliverables;
  return (
    <>
      <Field label="Venue address"><Input value={value.venue_address} maxLength={240} onChange={(e) => set("venue_address", e.target.value)} /></Field>
      <Field label="Online link" hint="Shown to a creator only after their spot is confirmed."><Input type="url" placeholder="https://" value={value.online_url} onChange={(e) => set("online_url", e.target.value)} /></Field>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-ink" disabled={locked} checked={value.verified_creators_only} onChange={(e) => set("verified_creators_only", e.target.checked)} />Verified creators only</label>
      <Field label="Minimum followers" hint={locked ? "Fixed once published." : undefined}><Input type="number" min={0} disabled={locked} value={value.min_followers} onChange={(e) => set("min_followers", e.target.value)} /></Field>
      <Field label="Genres" className="sm:col-span-2"><div className="flex flex-wrap gap-3 pt-1.5 text-sm">{o.genres.map((g) => (
        <label key={g.id} className="flex items-center gap-1.5"><input type="checkbox" className="accent-ink" checked={value.genres.includes(g.name)}
          onChange={() => set("genres", value.genres.includes(g.name) ? value.genres.filter((x) => x !== g.name) : [...value.genres, g.name])} />{g.name}</label>))}</div></Field>
      <Field label="Expected content" hint="What attendees post. One line each." className="sm:col-span-2">
        <ul className="space-y-1.5">
          {[...lines, { title: "", format: "" }].map((d, i) => (
            <li key={i} className="flex items-center gap-2">
              <Input aria-label={`Content ${i + 1}`} placeholder="Event story" value={d.title} onChange={(e) => set("deliverables", i < lines.length ? lines.map((x, j) => (j === i ? { ...x, title: e.target.value } : x)) : [...lines, { title: e.target.value, format: "" }])} />
              <Select aria-label={`Format of content ${i + 1}`} className="w-40" value={d.format || ""} onChange={(e) => set("deliverables", i < lines.length ? lines.map((x, j) => (j === i ? { ...x, format: e.target.value } : x)) : [...lines, { title: "", format: e.target.value }])}>
                <option value="">Format</option>{o.formats.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
              </Select>
            </li>
          ))}
        </ul>
      </Field>
    </>
  );
}
