import { useMemo, useState } from "react";
import { canAny } from "../../lib/perms.js";
import { FILTER_BY_ID, emptyAdv, filterObject, isEmptyValue } from "../../lib/discover.js";
import { Avatar, Button, Card, Chip, Empty } from "../../components/ui.jsx";
import { NoMatch, SkeletonCards } from "../../components/discover/States.jsx";
import { requestState } from "./model.js";
import CreatorFilters from "../creator-search/CreatorFilters.jsx";
import { useCreatorOptions, useCreatorResults } from "../creator-search/useCreatorSearch.js";
import { useCreatorSubmit } from "../ai-search/useCreatorSubmit.js";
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
      {creator.platforms?.length > 0 && <p className="text-xs text-muted">{creator.platforms.map((p) => `${p.platform}${p.followers ? ` ${p.followers.toLocaleString("en-IN")}` : ""}`).join(" · ")}</p>}
      <div className="mt-auto flex flex-wrap items-center gap-3">
        {canSend && <Button className="min-h-10" disabled={st.disabled} onClick={() => onRequest(creator)}>{st.label}</Button>}
        {st.note && <p className="text-xs text-muted">{st.note}</p>}
      </div>
    </Card>
  );
}

// Find Creators with the same filter panel as Discover (genre, platform, city, audience, language, verification,
// account, joined, Must / Nice to have and Advanced AND/OR), scoped to creators open to agencies.
export default function FindCreators({ orgId, session }) {
  const [filters, setFilters] = useState([]);
  const [text, setText] = useState("");
  const [strict, setStrict] = useState(true);
  const [adv, setAdv] = useState(emptyAdv());
  const [sort, setSort] = useState("");
  const [target, setTarget] = useState(null);
  const canSend = canAny(session, ["org.talent.requests.send"]);
  const options = useCreatorOptions(orgId ? `/organizations/${orgId}/talent/creators/options` : "", !!orgId);
  const object = useMemo(() => filterObject({
    live: filters.filter((f) => FILTER_BY_ID[f.id] && !isEmptyValue(FILTER_BY_ID[f.id], f.value)), text, strict, adv,
  }), [filters, text, strict, adv]);
  const results = useCreatorResults(orgId ? `/organizations/${orgId}/talent/creators` : "", { object, sort, enabled: !!orgId });
  const clear = () => { setFilters([]); setText(""); setStrict(true); setAdv(emptyAdv()); setSort(""); };
  const submitText = useCreatorSubmit(orgId ? `/organizations/${orgId}/talent/creators/interpret` : "", { text, setText, setFilters });
  return (
    <div className="space-y-4">
      <CreatorFilters catalog={options} filters={filters} setFilters={setFilters} text={text} setText={setText}
        strict={strict} setStrict={setStrict} adv={adv} setAdv={setAdv} sort={sort} setSort={setSort}
        total={results.total} pending={results.loading} onClear={clear} onSubmitText={submitText} />
      {results.error ? (
        <Empty title="Creators could not load" text={results.error.message || "Try again."} action={<Button size="sm" onClick={results.retry}>Try again</Button>} />
      ) : results.loading && !results.items.length ? <SkeletonCards n={6} /> : !results.items.length ? (
        results.blocker
          ? <NoMatch blocker={results.blocker} label={FILTER_BY_ID[results.blocker.id]?.label || results.blocker.id} strict={strict}
              onRelax={() => setFilters((f) => f.filter((x) => x.id !== results.blocker.id))} onFlexible={() => setStrict(false)} onClear={clear} />
          : <Empty title="No creators found" text="No creator who is open to agencies matches this search." action={<Button size="sm" variant="secondary" onClick={clear}>Clear filters</Button>} />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {results.items.map((c) => <CreatorCard key={c.id} creator={c} canSend={canSend} onRequest={setTarget} />)}
          </div>
          {results.next != null && <div className="text-center"><Button variant="secondary" onClick={results.more}>Show more</Button></div>}
        </>
      )}
      {target && <RequestDialog orgId={orgId} creator={target} onClose={() => setTarget(null)} onSent={() => { setTarget(null); results.retry(); }} />}
    </div>
  );
}
