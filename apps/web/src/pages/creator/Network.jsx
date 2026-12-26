import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { BadgeCheck } from "lucide-react";
import { useApp } from "../../store.jsx";
import { creatorById } from "../../lib/data.js";
import { authorize } from "../../lib/perms.js";
import { FILTER_BY_ID, emptyAdv, filterObject, isEmptyValue } from "../../lib/discover.js";
import { useCreatorExtras } from "../../features/creator-profile/api.js";
import CreatorFilters from "../../features/creator-search/CreatorFilters.jsx";
import { useCreatorOptions, useCreatorResults } from "../../features/creator-search/useCreatorSearch.js";
import { NoMatch, SkeletonCards } from "../../components/discover/States.jsx";
import { Avatar, Button, Card, Chip, Empty, Field, Modal, PageHeader, Tabs, Textarea } from "../../components/ui.jsx";
import { StatusChip } from "../../components/bits.jsx";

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
  return (
    <>
      <PageHeader title="Network" sub="Meet other creators and collaborate. Chat opens only after the other creator accepts your request." />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "discover", label: "Discover" }, { key: "connections", label: "Connections", count: c.connections.length }, { key: "requests", label: "Requests", count: incoming.filter((r) => r.status === "pending").length }, { key: "collabs", label: "Collaborations", count: c.collabs.length }, ...(draft.ok || drafts.length ? [{ key: "drafts", label: "Drafts", count: drafts.length }] : [])]} />
      {tab === "discover" && (
        <div className="space-y-4">
          <CreatorFilters catalog={options} filters={filters} setFilters={setFilters} text={query} setText={setQuery}
            strict={strict} setStrict={setStrict} adv={adv} setAdv={setAdv} sort={sort} setSort={setSort}
            total={results.total} pending={results.loading} onClear={clear} />
          {results.error ? (
            <Empty title="Creators could not load" text={results.error.message || "Try again."} action={<Button size="sm" onClick={results.retry}>Try again</Button>} />
          ) : results.loading && !results.items.length ? <SkeletonCards n={6} /> : !results.items.length ? (
            results.blocker
              ? <NoMatch blocker={results.blocker} label={FILTER_BY_ID[results.blocker.id]?.label || results.blocker.id} strict={strict}
                  onRelax={() => setFilters((f) => f.filter((x) => x.id !== results.blocker.id))} onFlexible={() => setStrict(false)} onClear={clear} />
              : <Empty title="No creators found" text="Try fewer filters, a different genre or a wider follower range." action={<Button size="sm" variant="secondary" onClick={clear}>Clear filters</Button>} />
          ) : (
            <>
              <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                {results.items.map((x) => {
                  const status = rel(x.id);
                  return (
                    <Card key={x.id} className="lift p-5">
                      <div className="flex items-center gap-3">
                        <Avatar name={x.display_name} />
                        <div className="min-w-0">
                          <p className="flex items-center gap-1 text-sm font-medium"><span className="truncate">{x.display_name}</span>{x.verification_status === "verified" && <BadgeCheck size={13} className="text-accent" />}</p>
                          <p className="truncate text-xs text-muted">{[x.city, x.genres?.join(", ")].filter(Boolean).join(" · ")}</p>
                        </div>
                      </div>
                      {x.headline && <p className="mt-2 line-clamp-2 text-sm text-muted">{x.headline}</p>}
                      {x.platforms?.length > 0 && <p className="mt-2 text-xs text-muted">{x.platforms.map((p) => p.platform).join(" · ")}</p>}
                      <div className="mt-4">{status ? <Chip tone={status === "Connected" ? "ok" : "info"}>{status}</Chip> : <Button size="sm" disabled={!canStart} title={canStart ? "" : send.reason} onClick={() => { setTo({ id: x.id, name: x.display_name }); setText(""); }}>{send.ok ? "Send collaboration request" : "Draft collaboration request"}</Button>}</div>
                    </Card>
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
    </>
  );
}
