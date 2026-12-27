import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { BadgeCheck } from "lucide-react";
import { cn } from "../../lib/cn.js";
import { useApp } from "../../store.jsx";
import { creatorById } from "../../lib/data.js";
import { authorize } from "../../lib/perms.js";
import { FILTER_BY_ID, emptyAdv, filterObject, fmtK, isEmptyValue } from "../../lib/discover.js";
import { useCreatorExtras } from "../../features/creator-profile/api.js";
import CreatorFilters from "../../features/creator-search/CreatorFilters.jsx";
import { useCreatorOptions, useCreatorResults } from "../../features/creator-search/useCreatorSearch.js";
import { useCreatorSubmit } from "../../features/ai-search/useCreatorSubmit.js";
import { NoMatch, SkeletonCards } from "../../components/discover/States.jsx";
import { Avatar, Button, Card, Chip, Empty, Field, Modal, Tabs, Textarea } from "../../components/ui.jsx";
import { ShellTitle, ShellHeading } from "../../components/ShellTitle.jsx";
import PinnedBlur from "../../components/PinnedBlur.jsx";
import { StatusChip } from "../../components/bits.jsx";

const TONES = ["bg-surface-container text-on-surface", "bg-info-container text-on-info-container", "bg-periwinkle-container text-on-periwinkle-container", "bg-unread-container text-on-unread-container"];
const initials = (name = "") => name.split(" ").map((w) => w[0]).slice(0, 2).join("");

// Creator to creator: Discover, Connections, Requests, Collaborations.
export default function Network() {
  const { state, session, act } = useApp();
  const nav = useNavigate();
  const me = session.creatorId;
  const [tab, setTab] = useState("discover");
  const [to, setTo] = useState(null);
  const [text, setText] = useState("");
  const c = state.collab;
  const send = authorize(state, session, { type: "COLLAB_REQUEST" });
  // A manager drafts and the creator sends: without the send key the button saves a draft instead.
  const draft = authorize(state, session, { type: "COLLAB_DRAFT_SAVE" });
  const draftSend = authorize(state, session, { type: "COLLAB_DRAFT_SEND" });
  const extras = useCreatorExtras(me, state.collab);
  const drafts = extras.drafts;
  const canStart = send.ok || draft.ok;
  const incoming = c.requests.filter((r) => r.toId === me);
  const outgoing = c.requests.filter((r) => r.fromId === me);
  const rel = (id) => (c.connections.includes(id) ? "Connected" : outgoing.find((r) => r.toId === id && r.status === "pending") ? "Requested" : incoming.find((r) => r.fromId === id && r.status === "pending") ? "Wants to connect" : null);

  // Discover tab: the same filters as brand Discover, over the creator directory endpoint.
  const [filters, setFilters] = useState([]);
  const [query, setQuery] = useState("");
  const [strict, setStrict] = useState(true);
  const [adv, setAdv] = useState(emptyAdv());
  const [sort, setSort] = useState("");
  const options = useCreatorOptions(me ? `/creators/${me}/network/directory/filters` : "", tab === "discover");
  const object = useMemo(() => filterObject({
    live: filters.filter((f) => FILTER_BY_ID[f.id] && !isEmptyValue(FILTER_BY_ID[f.id], f.value)),
    text: query, strict, adv,
  }), [filters, query, strict, adv]);
  const results = useCreatorResults(me ? `/creators/${me}/network/directory` : "", { object, sort, enabled: tab === "discover" && !!me });
  const clear = () => { setFilters([]); setQuery(""); setStrict(true); setAdv(emptyAdv()); setSort(""); };
  const submitText = useCreatorSubmit(me ? `/creators/${me}/network/directory/interpret` : "", { text: query, setText: setQuery, setFilters });
  return (
    <div className="@container">
      <ShellTitle>
        <div className="flex w-full flex-wrap items-center justify-between gap-gutter-md">
          <div className="flex min-w-0 flex-1 items-baseline gap-gutter-lg">
            <ShellHeading>Network</ShellHeading>
          </div>
        </div>
      </ShellTitle>
      {/* Pinned while the list scrolls: tabs, and on Discover the search and filters on one row. */}
      <div className="sticky top-0 z-30 -mt-gutter-sm h-0"><PinnedBlur side="top" height={14} /></div>
      <div className="sticky top-0 z-20 -mx-gutter-xl -mt-gutter-sm bg-surface/95 px-gutter-xl pb-gutter-xs pt-gutter-sm backdrop-blur lg:-mx-gutter-2xl lg:px-gutter-2xl">
        <PinnedBlur />
        <Tabs size="sm" className="mb-gutter-sm pb-gutter-sm" value={tab} onChange={setTab} tabs={[{ key: "discover", label: "Discover" }, { key: "connections", label: "Connections", count: c.connections.length }, { key: "requests", label: "Requests", count: incoming.filter((r) => r.status === "pending").length }, { key: "collabs", label: "Collaborations", count: c.collabs.length }, ...(draft.ok || drafts.length ? [{ key: "drafts", label: "Drafts", count: drafts.length }] : [])]} />
        {tab === "discover" && (
          <CreatorFilters compact catalog={options} filters={filters} setFilters={setFilters} text={query} setText={setQuery}
            strict={strict} setStrict={setStrict} adv={adv} setAdv={setAdv} sort={sort} setSort={setSort}
            total={results.total} pending={results.loading} onClear={clear} onSubmitText={submitText} />
        )}
      </div>
      {tab === "discover" && (
        <div className="space-y-4 pt-gutter-md">
          {results.error ? (
            <Empty title="Creators could not load" text={results.error.message || "Try again."} action={<Button size="sm" onClick={results.retry}>Try again</Button>} />
          ) : results.loading && !results.items.length ? <SkeletonCards n={6} /> : !results.items.length ? (
            results.blocker
              ? <NoMatch blocker={results.blocker} label={FILTER_BY_ID[results.blocker.id]?.label || results.blocker.id} strict={strict}
                  onRelax={() => setFilters((f) => f.filter((x) => x.id !== results.blocker.id))} onFlexible={() => setStrict(false)} onClear={clear} />
              : <Empty title="No creators found" text="Try fewer filters, a different genre or a wider follower range." action={<Button size="sm" variant="secondary" onClick={clear}>Clear filters</Button>} />
          ) : (
            <>
              <div className="flex flex-col divide-y divide-card-border overflow-hidden rounded-xl border border-card-border bg-surface-container-lowest" aria-label="Creator search results">
                {results.items.map((x) => {
                  const status = rel(x.id);
                  const pf = (x.platforms || [])[0];
                  const tone = TONES[[...x.display_name].reduce((n, ch) => n + ch.charCodeAt(0), 0) % TONES.length];
                  return (
                    <article key={x.id} className="flex flex-col gap-gutter-md px-gutter-xl py-gutter-lg transition-colors duration-state-change hover:bg-surface-container-low/50">
                      <div className="flex flex-col justify-between gap-gutter-md @min-[640px]:flex-row @min-[640px]:items-center">
                        <div className="flex min-w-0 items-center gap-gutter-md">
                          <span role="img" aria-label={x.display_name} className={cn("grid size-14 shrink-0 place-items-center rounded-full border border-card-border", tone)}>
                            <span className="type-title-md font-display">{initials(x.display_name)}</span>
                          </span>
                          <div className="min-w-0">
                            <p className="flex items-center gap-1.5"><span className="type-title-lg truncate text-on-surface">{x.display_name}</span>{x.verification_status === "verified" && <BadgeCheck size={17} className="shrink-0 fill-primary text-on-primary" aria-label="Verified" />}</p>
                            <p className="type-body-md truncate font-medium text-on-surface">{[x.headline, x.city].filter(Boolean).join(" · ")}</p>
                            {x.handle && <p className="type-mono-sm truncate text-on-surface-variant">@{x.handle}</p>}
                          </div>
                        </div>
                        <div className="shrink-0">{status ? <Chip tone={status === "Connected" ? "ok" : "info"}>{status}</Chip> : <Button size="sm" className="h-9 px-4" disabled={!canStart} title={canStart ? "" : send.reason} onClick={() => { setTo({ id: x.id, name: x.display_name }); setText(""); }}>{send.ok ? "Send collaboration request" : "Draft collaboration request"}</Button>}</div>
                      </div>
                      {pf && (
                        <div className="grid grid-cols-2 gap-gutter-md rounded-lg border border-card-border bg-surface-container-low/70 px-gutter-md py-gutter-sm @min-[640px]:grid-cols-4">
                          <div><p className="type-label-sm text-on-surface-variant capitalize">{pf.platform}</p><p className="type-title-md tabular-nums text-on-surface">{pf.followers != null ? `${fmtK(pf.followers)} ${pf.platform === "youtube" ? "subscribers" : "followers"}` : "Not shared"}</p></div>
                          <div><p className="type-label-sm text-on-surface-variant">Engagement</p><p className="type-title-md tabular-nums text-on-surface">{pf.engagement_rate != null ? `${pf.engagement_rate}% ER` : "Not shared"}</p></div>
                          <div><p className="type-label-sm text-on-surface-variant">Connection</p><p className="type-body-sm font-medium text-on-surface">{pf.verified ? "Platform-connected" : "Creator-declared"}</p></div>
                          <div><p className="type-label-sm text-on-surface-variant">Rating</p><p className="type-body-sm text-on-surface">{x.review_count ? `${x.rating} · ${x.review_count} review${x.review_count === 1 ? "" : "s"}` : "No reviews yet"}</p></div>
                        </div>
                      )}
                      {(x.genres?.length > 0 || (x.platforms?.length > 1)) && (
                        <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
                          <p className="type-body-sm capitalize text-on-surface-variant">{(x.platforms || []).map((p) => p.platform).join(" · ")}</p>
                          <div className="flex flex-wrap items-center gap-1.5">{(x.genres || []).map((g) => <span key={g} className="type-label-sm rounded-full bg-surface-container-low px-2.5 py-0.5 text-on-surface-variant">{g}</span>)}</div>
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
              {results.next != null && <div className="text-center"><Button variant="secondary" onClick={results.more}>Show more</Button></div>}
            </>
          )}
        </div>
      )}
      {tab === "connections" && (c.connections.length === 0 ? <Empty title="No connections yet" /> : <Card className="divide-y divide-line">{c.connections.map((id) => <div key={id} className="flex items-center gap-3 px-5 py-3.5 text-sm"><Avatar name={creatorById(id).name} size={28} /><span className="flex-1 font-medium">{creatorById(id).name}</span><Chip tone="ok">Connected</Chip></div>)}</Card>)}
      {tab === "requests" && (c.requests.length === 0 ? <Empty title="No requests" /> : (
        <Card className="divide-y divide-line">
          {c.requests.map((r) => {
            const inc = r.toId === me;
            const dec = authorize(state, session, { type: "COLLAB_DECIDE" });
            return (
              <div key={r.id} className="flex flex-wrap items-center gap-3 px-5 py-4">
                <div className="min-w-0 flex-1"><p className="text-sm font-medium">{inc ? `From ${creatorById(r.fromId).name}` : `To ${creatorById(r.toId).name}`}</p><p className="text-sm text-muted">{r.text}</p></div>
                <StatusChip status={r.status} />
                {inc && r.status === "pending" && <><Button size="sm" disabled={!dec.ok} title={dec.ok ? "" : dec.reason} onClick={() => act("COLLAB_DECIDE", { requestId: r.id, accept: true })}>Accept</Button><Button size="sm" variant="secondary" disabled={!dec.ok} onClick={() => act("COLLAB_DECIDE", { requestId: r.id, accept: false })}>Decline</Button></>}
              </div>
            );
          })}
        </Card>
      ))}
      {tab === "collabs" && (c.collabs.length === 0 ? <Empty title="No collaborations yet" text="Accepted requests become collaborations with their own chat." /> : (
        <Card className="divide-y divide-line">{c.collabs.map((x) => <div key={x.id} className="flex items-center gap-3 px-5 py-3.5 text-sm"><div className="flex-1"><p className="font-medium">With {creatorById(x.withId).name}</p><p className="text-muted">{x.title}</p></div>{x.threadId && <Button size="sm" variant="secondary" onClick={() => nav(`/creator/inbox/${x.threadId}`)}>Open chat</Button>}</div>)}</Card>
      ))}
      {tab === "drafts" && (drafts.length === 0 ? <Empty title="No drafts" text="A manager drafts a request here. Only the creator sends it." /> : (
        <Card className="divide-y divide-line">
          {drafts.map((d) => (
            <div key={d.id} className="flex flex-wrap items-center gap-3 px-5 py-4">
              <div className="min-w-0 flex-1"><p className="text-sm font-medium">To {d.to_name}</p><p className="text-sm text-muted">{d.message || d.title}</p><p className="text-xs text-muted">Drafted by {d.drafted_by_name}</p></div>
              <Button size="sm" disabled={!draftSend.ok} title={draftSend.ok ? "" : "Only the creator can send a request."} onClick={() => act("COLLAB_DRAFT_SEND", { id: d.id })}>Send</Button>
              <Button size="sm" variant="secondary" disabled={!draft.ok} onClick={() => act("COLLAB_DRAFT_DISCARD", { id: d.id })}>Discard</Button>
            </div>
          ))}
        </Card>
      ))}
      <Modal open={!!to} onClose={() => setTo(null)} title={`${send.ok ? "Collaborate" : "Draft a request"} with ${to?.name}`} footer={<><Button variant="secondary" onClick={() => setTo(null)}>Cancel</Button><Button disabled={!text.trim()} onClick={async () => { const ok = send.ok ? await act("COLLAB_REQUEST", { fromId: me, toId: to.id, text }) : await act("COLLAB_DRAFT_SAVE", { toId: to.id, text }); if (ok) setTo(null); }}>{send.ok ? "Send request" : "Save draft"}</Button></>}>
        <Field label="What would you like to do together?"><Textarea value={text} onChange={(e) => setText(e.target.value)} /></Field>
      </Modal>
    </div>
  );
}
