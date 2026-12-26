import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { MessageSquare } from "lucide-react";
import { Button, Card, Chip, Confirm } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { canAny } from "../../lib/perms.js";
import { campaignsApi, pitchesApi } from "./campaigns-api.js";
import PitchForm from "./campaigns-pitch-form.jsx";
import { FEE_NOTE, PITCH_STATUSES, feeLines, groupPitches, pitchEditable, pitchTone } from "./campaigns-model.js";
import { Res } from "./campaigns-states.jsx";
import { fmtDay, humanize } from "./model.js";
import { ActionError, useAction } from "./StateViews.jsx";

export function FeeBlock({ fee }) {
  const lines = feeLines(fee);
  if (!lines.length) return null;
  return (
    <div className="rounded-lg bg-soft px-3 py-2 text-sm" data-testid="fee-block">
      {lines.map((l) => <p key={l} className="break-words">{l}</p>)}
      <p className="mt-1 text-xs text-muted">{FEE_NOTE}</p>
    </div>
  );
}

function PitchCard({ pitch, orgId, can, onChanged, openId }) {
  const [editing, setEditing] = useState(openId === pitch.id && can.edit);
  const [confirm, setConfirm] = useState(false);
  const action = useAction();
  const run = (fn) => action.run(async () => { await fn(); onChanged(); });
  return (
    <Card className="space-y-3 p-4" data-testid="pitch-card">
      <div className="flex flex-wrap items-start gap-2">
        <div className="min-w-0 flex-1"><h3 className="break-words font-semibold">{pitch.brief_title}</h3><p className="text-sm text-muted">{pitch.brand_name}</p></div>
        <Chip tone={pitchTone(pitch.status)}>{humanize(pitch.status)}</Chip>
      </div>
      {pitch.approach && <p className="line-clamp-3 break-words text-sm">{pitch.approach}</p>}
      {pitch.timeline && <p className="text-sm text-muted">Timeline: {pitch.timeline}</p>}
      <FeeBlock fee={pitch} />
      {pitch.pending_fee_change && <p role="status" className="text-sm text-warn">A fee change is waiting for the brand.</p>}
      {pitch.end_reason && <p className="text-sm text-muted">{pitch.end_reason}</p>}
      <ActionError error={action.error} />
      <div className="flex flex-wrap gap-2">
        {can.edit && pitchEditable(pitch) && <Button className="min-h-10" variant="secondary" onClick={() => setEditing(true)}>Edit</Button>}
        {can.submit && pitch.status === "draft" && <Button className="min-h-10" disabled={action.busy} onClick={() => run(() => pitchesApi.submit(orgId, pitch.id))}>Submit to brand</Button>}
        {can.withdraw && ["draft", "submitted"].includes(pitch.status) && <Button className="min-h-10" variant="secondary" disabled={action.busy} onClick={() => setConfirm(true)}>Withdraw</Button>}
        {pitch.status === "active" && <Link className="inline-flex min-h-10 items-center text-sm text-accent" to={`/agency/campaigns/${pitch.id}`}>Open campaign</Link>}
        {pitch.thread_id && <Link className="inline-flex min-h-10 items-center gap-1 text-sm text-accent" to={`/agency/inbox/${pitch.thread_id}`}><MessageSquare size={14} />Discuss with brand</Link>}
      </div>
      {editing && <PitchForm orgId={orgId} pitch={pitch} onClose={() => setEditing(false)} onDone={onChanged} />}
      <Confirm open={confirm} onClose={() => setConfirm(false)} danger cta="Withdraw pitch" title="Withdraw this pitch?" text="The brand will no longer see it as open." onConfirm={() => run(() => pitchesApi.withdraw(orgId, pitch.id))} />
    </Card>
  );
}

export function PitchesTab({ orgId, session, openId }) {
  const res = useResource(() => pitchesApi.list(orgId), [orgId]);
  const can = {
    edit: canAny(session, ["org.pitches.draft.edit"]),
    submit: canAny(session, ["org.pitches.pitch.submit"]),
    withdraw: canAny(session, ["org.pitches.pitch.withdraw"]),
  };
  return (
    <Res res={res} what="pitches" isEmpty={(d) => !d.pitches.some((p) => PITCH_STATUSES.includes(p.status))} empty={{ title: "No pitches yet", text: "Start one from an open brief in Opportunities.", action: <Link to="/agency/opportunities" className="inline-flex min-h-10 items-center text-sm text-accent">Browse opportunities</Link> }}>
      {(d) => {
        const groups = groupPitches(d.pitches);
        return (
          <div className="space-y-6">
            {PITCH_STATUSES.filter((s) => groups[s].length).map((s) => (
              <section key={s} aria-label={humanize(s)} className="space-y-3">
                <h2 className="text-sm font-medium text-muted">{humanize(s)} ({groups[s].length})</h2>
                <div className="grid gap-3 lg:grid-cols-2">{groups[s].map((p) => <PitchCard key={p.id} pitch={p} orgId={orgId} can={can} onChanged={res.retry} openId={openId} />)}</div>
              </section>
            ))}
          </div>
        );
      }}
    </Res>
  );
}

function InviteCard({ invite, orgId, can, onChanged }) {
  const nav = useNavigate();
  const action = useAction();
  const open = invite.status === "invited";
  const accept = () => action.run(async () => { const pitch = await pitchesApi.accept(orgId, invite.id); nav(`/agency/campaigns?tab=pitches&pitch=${pitch.id}`); onChanged(); });
  return (
    <Card className="space-y-3 p-4" data-testid="invite-card">
      <div className="flex flex-wrap items-start gap-2">
        <div className="min-w-0 flex-1"><h3 className="break-words font-semibold">{invite.brief_title}</h3><p className="text-sm text-muted">From {invite.brand_name}, invited by {invite.invited_by_name}</p></div>
        <Chip tone={open ? "warn" : invite.status === "accepted" ? "ok" : "muted"}>{humanize(invite.status)}</Chip>
      </div>
      {invite.message && <p className="break-words text-sm">{invite.message}</p>}
      {open && invite.expires_at && <p className="text-xs text-muted">Answer by {fmtDay(invite.expires_at)}</p>}
      <ActionError error={action.error} />
      {open && can && (
        <div className="flex flex-wrap gap-2">
          <Button className="min-h-10" disabled={action.busy} onClick={accept}>Accept and start pitch</Button>
          <Button className="min-h-10" variant="secondary" disabled={action.busy} onClick={() => action.run(async () => { await pitchesApi.decline(orgId, invite.id); onChanged(); })}>Decline</Button>
        </div>
      )}
    </Card>
  );
}

export function InvitesTab({ orgId, session }) {
  const res = useResource(() => pitchesApi.invites(orgId), [orgId]);
  const can = canAny(session, ["org.pitches.draft.create"]);
  return (
    <Res res={res} what="brief invitations" isEmpty={(d) => !d.invites.length} empty={{ title: "No invitations", text: "When a brand invites your agency to a brief, it appears here." }}>
      {(d) => <div className="grid gap-3 lg:grid-cols-2">{d.invites.map((i) => <InviteCard key={i.id} invite={i} orgId={orgId} can={can} onChanged={res.retry} />)}</div>}
    </Res>
  );
}

export function CampaignsTab({ orgId }) {
  const res = useResource(() => campaignsApi.list(orgId), [orgId]);
  return (
    <Res res={res} what="campaigns" isEmpty={(d) => !d.campaigns.length} empty={{ title: "No campaigns yet", text: "When a brand awards one of your pitches, the campaign appears here." }}>
      {(d) => (
        <div className="grid gap-3 lg:grid-cols-2">
          {d.campaigns.map((c) => (
            <Link key={c.id} to={`/agency/campaigns/${c.id}`} className="block min-h-10">
              <Card className="space-y-2 p-4 transition-colors hover:bg-soft" data-testid="campaign-card">
                <div className="flex flex-wrap items-start gap-2"><div className="min-w-0 flex-1"><h3 className="break-words font-semibold">{c.brief_title}</h3><p className="text-sm text-muted">{c.brand_name}</p></div><Chip tone={pitchTone(c.status)}>{humanize(c.status)}</Chip></div>
                <p className="text-sm text-muted">{c.approved_count} approved{c.open_count ? `, ${c.open_count} in progress` : ""}</p>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </Res>
  );
}
