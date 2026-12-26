import { useState } from "react";
import { useApp } from "../../store.jsx";
import { Card, CardHead, Chip, PageHeader, Toggle } from "../../components/ui.jsx";
import { useResource } from "../../features/team/common.jsx";
import { creatorAgencyApi } from "../../features/agency/api.js";
import { statusLabel, statusTone } from "../../features/agency/model.js";
import AgencyRequestCard from "../../features/agency/AgencyRequestCard.jsx";
import VisibilityCard from "../../features/agency/VisibilityCard.jsx";
import CampaignInvites from "../../features/agency/creator-campaigns-section.jsx";
import Representation from "../../features/agency/Representation.jsx";
import { ActionError, Loading, Resource, useAction } from "../../features/agency/StateViews.jsx";
import { fmtDate } from "../../lib/data.js";

// Agency requests, the active representation and history. Owner only; the server refuses managers.
export default function CreatorAgency() {
  const { session, reload } = useApp();
  const creatorId = session.creatorId;
  const res = useResource(() => creatorAgencyApi.state(creatorId), [creatorId]);
  const tpl = useResource(() => creatorAgencyApi.templates(), []);
  const toggle = useAction();
  const changed = async () => { await Promise.all([res.retry(), reload()]); };
  const templates = tpl.data?.templates || [];
  return (
    <>
      <PageHeader title="Agency" sub="Let an agency put one of its staff on your team. You choose their role and can end it at any time." />
      <Resource res={res} what="your agency settings">
        {(d) => (
          <div className="space-y-6">
            <Card className="flex flex-wrap items-center justify-between gap-3 p-4">
              <div><p className="font-medium">Open to agencies</p><p className="text-sm text-muted">Verified agencies can find you and send a request. Nothing happens until you accept.</p></div>
              <span className="grid min-h-10 min-w-10 place-items-center"><Toggle checked={d.open_to_agencies} disabled={toggle.busy} onChange={(v) => toggle.run(async () => { await creatorAgencyApi.setOpen(creatorId, v); await res.retry(); })} /></span>
              <div className="w-full"><ActionError error={toggle.error} /></div>
            </Card>
            {d.representation && <section className="space-y-2"><h2 className="font-semibold">Your agency</h2><Representation creatorId={creatorId} rep={d.representation} templates={templates} onChanged={changed} /></section>}
            <VisibilityCard creatorId={creatorId} />
            <CampaignInvites creatorId={creatorId} isOwner={!session.isManager} />            <section className="space-y-2">
              <h2 className="font-semibold">Requests</h2>
              {tpl.error && <p role="alert" className="text-sm text-bad">Could not load role templates: {tpl.error.message} <button className="min-h-10 text-accent" onClick={tpl.retry}>Retry</button></p>}
              {tpl.loading && !tpl.data ? <Loading rows={2} />
                : d.requests.length ? d.requests.map((r) => <AgencyRequestCard key={r.id} creatorId={creatorId} request={r} templates={templates} onChanged={changed} />)
                  : <Card className="p-5 text-sm text-muted">No agency requests right now.{d.open_to_agencies ? "" : " Turn on Open to agencies so agencies can find you."}</Card>}
            </section>
            <Card>
              <CardHead title="History" />
              {d.history.length ? <ul className="divide-y divide-line">{d.history.map((h) => (
                <li key={h.id} className="flex flex-wrap items-center gap-2 px-4 py-3 text-sm"><span className="min-w-0 flex-1">{h.agency_name}<span className="block text-xs text-muted">{h.staffer_name} · {fmtDate(h.ended_at || h.decided_at || h.created_at)}{h.end_reason ? ` · ${h.end_reason}` : ""}</span></span><Chip tone={statusTone(h.status)}>{statusLabel(h.status)}</Chip></li>
              ))}</ul> : <p className="px-4 py-4 text-sm text-muted">No past requests or representations.</p>}
              <p className="border-t border-line px-4 py-3 text-xs text-muted">After a decline you cannot be asked by the same agency for {d.cooldown_days} days.</p>
            </Card>
          </div>
        )}
      </Resource>
    </>
  );
}

