import { useState } from "react";
import { Search } from "lucide-react";
import { canAny } from "../../lib/perms.js";
import { Avatar, Button, Card, Chip, Input } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { agencyApi } from "./api.js";
import { requestState } from "./model.js";
import { Resource } from "./StateViews.jsx";
import RequestDialog from "./RequestDialog.jsx";

function CreatorCard({ creator, canSend, onRequest }) {
  const st = requestState(creator);
  return (
    <Card className="flex flex-col gap-3 p-4" data-testid="creator-card">
      <div className="flex items-center gap-3">
        <Avatar name={creator.display_name} size={40} />
        <div className="min-w-0">
          <p className="truncate font-medium">{creator.display_name}</p>
          <p className="truncate text-xs text-muted">{[creator.handle && `@${creator.handle}`, creator.city, creator.country].filter(Boolean).join(" · ")}</p>
        </div>
      </div>
      {creator.headline && <p className="text-sm">{creator.headline}</p>}
      {creator.genres?.length > 0 && <div className="flex flex-wrap gap-1.5">{creator.genres.map((g) => <Chip key={g}>{g}</Chip>)}</div>}
      <div className="mt-auto flex flex-wrap items-center gap-3">
        {canSend && <Button className="min-h-10" disabled={st.disabled} onClick={() => onRequest(creator)}>{st.label}</Button>}
        {st.note && <p className="text-xs text-muted">{st.note}</p>}
      </div>
    </Card>
  );
}

export default function FindCreators({ orgId, session }) {
  const [draft, setDraft] = useState({ q: "", genre: "" });
  const [applied, setApplied] = useState({ q: "", genre: "" });
  const [target, setTarget] = useState(null);
  const res = useResource(() => agencyApi.creators(orgId, applied), [orgId, applied.q, applied.genre]);
  const canSend = canAny(session, ["org.talent.requests.send"]);
  return (
    <div className="space-y-4">
      <form onSubmit={(e) => { e.preventDefault(); setApplied(draft); }} className="flex flex-col gap-2 sm:flex-row">
        <Input className="h-10 sm:max-w-xs" aria-label="Search creators" placeholder="Search by name or handle" value={draft.q} maxLength={80} onChange={(e) => setDraft({ ...draft, q: e.target.value })} />
        <Input className="h-10 sm:max-w-[12rem]" aria-label="Genre" placeholder="Genre" value={draft.genre} maxLength={60} onChange={(e) => setDraft({ ...draft, genre: e.target.value })} />
        <Button className="min-h-10" type="submit"><Search size={14} />Search</Button>
      </form>
      <Resource res={res} what="creators" isEmpty={(d) => !d.creators.length}
        empty={{ title: "No creators found", text: "No creator who is open to agencies matches this search." }}>
        {(d) => <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{d.creators.map((c) => <CreatorCard key={c.id} creator={c} canSend={canSend} onRequest={setTarget} />)}</div>}
      </Resource>
      {target && <RequestDialog orgId={orgId} creator={target} onClose={() => setTarget(null)} onSent={res.retry} />}
    </div>
  );
}
