import { useState } from "react";
import { Link } from "react-router-dom";
import { MessageSquare, Search } from "lucide-react";
import { useApp } from "../../store.jsx";
import { Avatar, Button, Card, Chip, Field, Input, Modal, Select, Textarea } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { ActionError, Resource, useAction } from "../agency/StateViews.jsx";
import { brandAgencyApi } from "./api.js";
import { LINK_TONE, PERM, linkLabel, threadPath } from "./model.js";
import { THREAD_LINK } from "./shared.jsx";

function InviteDialog({ agency, orgId, onClose }) {
  const { state } = useApp();
  const briefs = (state.briefs || []).filter((b) => b.status === "open");
  const [briefId, setBriefId] = useState(briefs[0]?.id || "");
  const [message, setMessage] = useState("");
  const [sent, setSent] = useState(false);
  const act = useAction();
  const send = async () => { if (await act.run(() => brandAgencyApi.invite(orgId, briefId, { agency_org_id: agency.id, message: message.trim() || null }))) setSent(true); };
  return (
    <Modal open onClose={onClose} title={`Invite ${agency.name} to a brief`}
      footer={sent ? <Button className="min-h-10" onClick={onClose}>Done</Button> : <><Button variant="secondary" className="min-h-10" onClick={onClose}>Cancel</Button><Button className="min-h-10" disabled={!briefId || act.busy} onClick={send}>Send invite</Button></>}>
      {sent ? <p role="status" className="type-body-md text-on-surface">Invite sent. {agency.name} can now see the brief and pitch for it.</p> : (
        <div className="space-y-3">
          {briefs.length === 0 ? <p className="type-body-md text-on-surface-variant">You have no open briefs. Publish a brief first.</p> : (
            <Field label="Brief"><Select value={briefId} onChange={(e) => setBriefId(e.target.value)}>{briefs.map((b) => <option key={b.id} value={b.id}>{b.title}</option>)}</Select></Field>
          )}
          <Field label="Message (optional)"><Textarea value={message} maxLength={500} onChange={(e) => setMessage(e.target.value)} /></Field>
          <ActionError error={act.error} />
        </div>
      )}
    </Modal>
  );
}

export default function Directory({ orgId, can }) {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [invite, setInvite] = useState(null);
  const res = useResource(() => brandAgencyApi.agencies(orgId, term), [orgId, term]);
  return (
    <div className="@container space-y-gutter-lg">
      <form className="flex gap-gutter-sm" onSubmit={(e) => { e.preventDefault(); setTerm(q.trim()); }}>
        <span className="relative min-w-0 flex-1">
          <Search size={18} aria-hidden="true" className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-on-surface-variant" />
          <Input className="min-h-10 rounded-xl pl-10" value={q} placeholder="Search verified agencies" aria-label="Search agencies" onChange={(e) => setQ(e.target.value)} />
        </span>
        <Button type="submit" variant="secondary" className="min-h-10 rounded-xl px-gutter-lg"><Search size={16} />Search</Button>
      </form>
      <Resource res={res} what="the agency directory" isEmpty={(d) => !d.agencies.length} empty={{ title: "No agencies found", text: term ? "Try a different name." : "No verified agencies are listed yet." }}>
        {(d) => (
          <div className="grid items-start gap-gutter-lg @min-[640px]:grid-cols-2">
            {d.agencies.map((a) => (
              <Card key={a.id} className="flex flex-col gap-gutter-lg p-gutter-xl" data-testid="agency-card">
                <div className="flex items-start gap-gutter-md">
                  <Avatar name={a.name} size={44} className="border-transparent bg-periwinkle-container text-on-periwinkle-container" />
                  <div className="min-w-0 flex-1"><h2 className="type-title-lg truncate text-on-surface">{a.name}</h2><p className="type-body-sm mt-0.5 truncate tabular-nums text-on-surface-variant">{[a.industry, `${a.creators} creators`].filter(Boolean).join(" · ")}</p></div>
                  <Chip tone={a.link?.status === "linked" ? "highlight" : LINK_TONE[a.link?.status] || "muted"}>{linkLabel(a.link?.status)}</Chip>
                </div>
                {(a.tagline || a.description) && <p className="type-body-md line-clamp-3 text-on-surface-variant">{a.tagline || a.description}</p>}
                {(can(PERM.invite) || a.link?.thread_id) && (
                  <div className="mt-auto flex flex-wrap items-center gap-gutter-sm border-t border-card-border pt-gutter-sm">
                    {can(PERM.invite) && <Button className="min-h-10 rounded-lg type-label-md" onClick={() => setInvite(a)}>Invite to a brief</Button>}
                    {a.link?.thread_id && <Link className={THREAD_LINK} to={threadPath(a.link.thread_id)}><MessageSquare size={16} />Open thread</Link>}
                  </div>
                )}
              </Card>
            ))}
          </div>
        )}
      </Resource>
      {invite && <InviteDialog agency={invite} orgId={orgId} onClose={() => setInvite(null)} />}
    </div>
  );
}
