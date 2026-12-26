import { useState } from "react";
import { CalendarDays, MapPin, Search } from "lucide-react";
import { Button, Card, Chip, Input } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { canAny } from "../../lib/perms.js";
import { opportunitiesApi, pitchesApi } from "./campaigns-api.js";
import PitchForm from "./campaigns-pitch-form.jsx";
import { BriefCard } from "./opportunities-card.jsx";
import { fmtDay, humanize } from "./model.js";
import { Res as Resource } from "./campaigns-states.jsx";

export function BriefsTab({ orgId, session }) {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [saved, setSaved] = useState(false);
  const [pitching, setPitching] = useState(null);
  const res = useResource(() => opportunitiesApi.list(orgId, { q: term, saved: saved ? "true" : "" }), [orgId, term, saved]);
  const can = {
    save: canAny(session, ["org.opportunities.briefs.save"]),
    match: canAny(session, ["org.opportunities.roster.match"]),
    pitch: canAny(session, ["org.pitches.draft.create"]),
  };
  return (
    <div className="space-y-4">
      <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); setTerm(q.trim()); }} role="search">
        <div className="relative min-w-0 flex-1 basis-56">
          <Search size={14} className="absolute left-3 top-3 text-faint" />
          <Input className="h-10 w-full pl-9" aria-label="Search briefs" placeholder="Search briefs by title" value={q} maxLength={80} onChange={(e) => setQ(e.target.value)} />
        </div>
        <Button className="min-h-10" type="submit" variant="secondary">Search</Button>
        <label className="flex min-h-10 items-center gap-2 text-sm"><input type="checkbox" className="size-4" checked={saved} onChange={(e) => setSaved(e.target.checked)} />Saved only</label>
      </form>
      <Resource res={res} what="opportunities" isEmpty={(d) => !d.briefs.length}
        empty={{ title: saved ? "No saved briefs" : term ? "No briefs match your search" : "No open briefs right now", text: saved ? "Save a brief to find it here." : "Open briefs from brands appear here." }}>
        {(d) => (
          <div className="grid gap-3 lg:grid-cols-2">
            {d.briefs.map((b) => <BriefCard key={b.id} brief={b} orgId={orgId} can={can} onChanged={res.retry} onPitch={(brief, pitch) => setPitching({ brief, pitch })} />)}
          </div>
        )}
      </Resource>
      {pitching && <PitchFormLoader orgId={orgId} {...pitching} onClose={() => setPitching(null)} onDone={res.retry} />}
    </div>
  );
}

// An existing draft is loaded by id so the form edits it; a new pitch starts empty.
function PitchFormLoader({ orgId, brief, pitch, onClose, onDone }) {
  const res = useResource(() => (pitch ? pitchesApi.list(orgId, "draft") : Promise.resolve(null)), [orgId, pitch?.id]);
  if (pitch && !res.data && !res.error) return null;
  const full = pitch ? (res.data?.pitches || []).find((p) => p.id === pitch.id) : null;
  return <PitchForm orgId={orgId} brief={brief} pitch={full} onClose={onClose} onDone={onDone} />;
}

export function EventsTab({ orgId }) {
  const res = useResource(() => opportunitiesApi.events(orgId), [orgId]);
  return (
    <Resource res={res} what="events" isEmpty={(d) => !d.events.length} empty={{ title: "No upcoming events", text: "Published brand events appear here so you can plan ahead." }}>
      {(d) => (
        <div className="grid gap-3 lg:grid-cols-2">
          {d.events.map((e) => (
            <Card key={e.id} className="space-y-2 p-4" data-testid="opportunity-event">
              <div className="flex flex-wrap items-start gap-2">
                <div className="min-w-0 flex-1"><h3 className="break-words font-semibold">{e.title}</h3><p className="text-sm text-muted">{e.organization_name}</p></div>
                <Chip tone={e.status === "full" ? "warn" : "ok"}>{humanize(e.status)}</Chip>
              </div>
              <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
                <span className="inline-flex items-center gap-1"><CalendarDays size={13} />{fmtDay(e.starts_at)}</span>
                {(e.venue_name || e.city) && <span className="inline-flex items-center gap-1"><MapPin size={13} />{[e.venue_name, e.city].filter(Boolean).join(", ")}</span>}
              </p>
              {e.description && <p className="line-clamp-3 break-words text-sm">{e.description}</p>}
              <p className="text-xs text-faint">A staffer joins an event through the creator's own role.</p>
            </Card>
          ))}
        </div>
      )}
    </Resource>
  );
}
