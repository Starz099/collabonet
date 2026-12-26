import { useState } from "react";
import { Link } from "react-router-dom";
import { MessageSquare, Search } from "lucide-react";
import { useApp } from "../../store.jsx";
import { Avatar, Button, Card, Chip, Field, Input, Modal, Select, Textarea } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { ActionError, Resource, useAction } from "../agency/StateViews.jsx";
import { brandAgencyApi } from "./api.js";
import { LINK_TONE, PERM, linkLabel, threadPath } from "./model.js";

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
      {sent ? <p role="status" className="text-sm">Invite sent. {agency.name} can now see the brief and pitch for it.</p> : (
        <div className="space-y-3">
          {briefs.length === 0 ? <p className="text-sm text-muted">You have no open briefs. Publish a brief first.</p> : (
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
    <div className="space-y-4">
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setTerm(q.trim()); }}>
        <Input className="min-h-10 flex-1" value={q} placeholder="Search verified agencies" aria-label="Search agencies" onChange={(e) => setQ(e.target.value)} />
        <Button type="submit" variant="secondary" className="min-h-10"><Search size={14} />Search</Button>
      </form>
      <Resource res={res} what="the agency directory" isEmpty={(d) => !d.agencies.length} empty={{ title: "No agencies found", text: term ? "Try a different name." : "No verified agencies are listed yet." }}>
        {(d) => (
          <div className="grid gap-3 sm:grid-cols-2">
            {d.agencies.map((a) => (
              <Card key={a.id} className="flex flex-col gap-3 p-4" data-testid="agency-card">
                <div className="flex items-center gap-3">
                  <Avatar name={a.name} size={40} />
                  <div className="min-w-0 flex-1"><p className="truncate font-medium">{a.name}</p><p className="truncate text-xs text-muted">{[a.industry, `${a.creators} creators`].filter(Boolean).join(" · ")}</p></div>
                  <Chip tone={LINK_TONE[a.link?.status] || "muted"}>{linkLabel(a.link?.status)}</Chip>
                </div>
                {(a.tagline || a.description) && <p className="line-clamp-3 text-sm">{a.tagline || a.description}</p>}
                <div className="mt-auto flex flex-wrap gap-2">
                  {can(PERM.invite) && <Button className="min-h-10" onClick={() => setInvite(a)}>Invite to a brief</Button>}
                  {a.link?.thread_id && <Link className="inline-flex min-h-10 items-center gap-1 px-2 text-sm text-accent" to={threadPath(a.link.thread_id)}><MessageSquare size={13} />Open thread</Link>}
                </div>
              </Card>
            ))}
          </div>
        )}
      </Resource>
      {invite && <InviteDialog agency={invite} orgId={orgId} onClose={() => setInvite(null)} />}
    </div>
  );
}
