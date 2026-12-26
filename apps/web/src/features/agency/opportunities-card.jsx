import { useState } from "react";
import { Bookmark, BookmarkCheck, CalendarDays, MapPin, Send, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { Button, Card, Chip, Modal } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { opportunitiesApi } from "./campaigns-api.js";
import { pitchTone } from "./campaigns-model.js";
import { fmtAmount, fmtDay, humanize } from "./model.js";
import { ActionError, ErrorView, Loading, useAction } from "./StateViews.jsx";

// Exactly the fields a creator sees on a brief. No budget cap, applicants or other pitches.
export function BriefCard({ brief, orgId, can, onPitch, onChanged }) {
  const [matching, setMatching] = useState(false);
  const save = useAction();
  const toggle = () => save.run(async () => {
    await (brief.saved ? opportunitiesApi.unsave(orgId, brief.id) : opportunitiesApi.save(orgId, brief.id));
    onChanged();
  });
  const pitch = brief.pitch;
  return (
    <Card className="space-y-3 p-4" data-testid="opportunity-card">
      <div className="flex flex-wrap items-start gap-2">
        <div className="min-w-0 flex-1">
          <h3 className="break-words text-base font-semibold">{brief.title}</h3>
          <p className="text-sm text-muted">{brief.organization_name}</p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {brief.invited && <Chip tone="ok">Invited</Chip>}
          {pitch && <Chip tone={pitchTone(pitch.status)}>Pitch: {humanize(pitch.status)}</Chip>}
        </div>
      </div>
      {brief.description && <p className="line-clamp-3 break-words text-sm">{brief.description}</p>}
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
        {brief.budget_amount != null && <span>Budget {fmtAmount(brief.budget_amount, brief.currency)}</span>}
        {brief.deadline && <span className="inline-flex items-center gap-1"><CalendarDays size={13} />Due {fmtDay(brief.deadline)}</span>}
        {brief.required_creator_count != null && <span className="inline-flex items-center gap-1"><Users size={13} />{brief.required_creator_count} creators</span>}
        {brief.min_followers ? <span>{brief.min_followers}+ followers</span> : null}
      </div>
      <div className="flex flex-wrap gap-1.5">
        {(brief.platforms || []).map((p) => <Chip key={p}>{humanize(p)}</Chip>)}
        {(brief.genres || []).map((g) => <Chip key={g} tone="accent">{g}</Chip>)}
      </div>
      {(brief.deliverables || []).length > 0 && (
        <ul className="space-y-1 text-sm">
          {brief.deliverables.map((d) => <li key={d.position} className="break-words">{d.quantity} × {d.title}{d.platform ? ` on ${humanize(d.platform)}` : ""}{d.due_at ? `, due ${fmtDay(d.due_at)}` : ""}</li>)}
        </ul>
      )}
      <ActionError error={save.error} />
      <div className="flex flex-wrap gap-2">
        {can.save && <Button className="min-h-10" variant="secondary" disabled={save.busy} onClick={toggle} aria-pressed={!!brief.saved}>{brief.saved ? <><BookmarkCheck size={14} />Unsave</> : <><Bookmark size={14} />Save</>}</Button>}
        {can.match && <Button className="min-h-10" variant="secondary" onClick={() => setMatching(true)}><Users size={14} />Match to talent</Button>}
        {pitch && pitch.status !== "draft" ? <Link className="inline-flex min-h-10 items-center text-sm text-accent" to="/agency/campaigns?tab=pitches">View pitch</Link>
          : can.pitch && <Button className="min-h-10" onClick={() => onPitch(brief, pitch)}><Send size={14} />{pitch ? "Edit draft pitch" : "Pitch"}</Button>}
      </div>
      {matching && <MatchDrawer orgId={orgId} brief={brief} onClose={() => setMatching(false)} />}
    </Card>
  );
}

function MatchDrawer({ orgId, brief, onClose }) {
  const res = useResource(() => opportunitiesApi.matches(orgId, brief.id), [orgId, brief.id]);
  const rows = res.data?.matches || [];
  return (
    <Modal open onClose={onClose} title={`Talent for ${brief.title}`} footer={<Button className="min-h-10" variant="secondary" onClick={onClose}>Close</Button>}>
      {res.loading && !res.data ? <Loading rows={3} /> : res.error ? <ErrorView what="talent matches" error={res.error} onRetry={res.retry} />
        : !rows.length ? <p className="text-sm text-muted">None of the creators you represent are listed yet. Represent creators to see matches here.</p>
          : (
            <ul className="divide-y divide-line" data-testid="match-list">
              {rows.map((m) => (
                <li key={m.id} className="space-y-1 py-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{m.display_name}</span>
                    {m.handle && <span className="text-sm text-muted">@{m.handle}</span>}
                    <Chip tone={m.available ? "ok" : "muted"}>{m.available ? "Available" : "Not available"}</Chip>
                  </div>
                  {(m.headline || m.city) && <p className="flex items-center gap-1 text-sm text-muted">{m.headline}{m.city && <><MapPin size={12} />{m.city}</>}</p>}
                  <p className="text-sm">{m.matched_genres?.length ? `Matches: ${m.matched_genres.join(", ")}` : "No matching genres"}</p>
                </li>
              ))}
            </ul>
          )}
    </Modal>
  );
}
