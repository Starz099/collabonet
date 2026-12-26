import { useState } from "react";
import { Link } from "react-router-dom";
import { canAny } from "../../lib/perms.js";
import { Button, Card, Chip } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { agencyApi } from "./api.js";
import { expiryText, stafferLine } from "./model.js";
import { ActionError, Resource, useAction } from "./StateViews.jsx";
import { EndDialog, SwapDialog } from "./TalentDialogs.jsx";

function RosterRow({ row, orgId, can, onChanged }) {
  const [dialog, setDialog] = useState("");
  const withdraw = useAction();
  const swap = row.pending_swap;
  return (
    <li className="space-y-2 px-4 py-4" data-testid="roster-row">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <p className="font-medium">{row.creator_name}{row.creator_handle && <span className="ml-2 text-xs font-normal text-muted">@{row.creator_handle}</span>}</p>
          <p className="text-sm text-muted">Staffer: {stafferLine(row) || "None"}{row.role ? ` · Role: ${row.role}` : ""}</p>
        </div>
        {swap && <Chip tone="warn">Swap pending</Chip>}
        <div className="flex flex-wrap gap-2">
          <Link className="inline-flex min-h-10 items-center rounded-lg border border-line px-3 text-sm font-medium" to={`/agency/talent/${row.creator_id}`}>View deals</Link>
          <Link className="inline-flex min-h-10 items-center rounded-lg border border-line px-3 text-sm font-medium" to={`/agency/talent/${row.creator_id}?tab=invites`}>View invites</Link>
          {can.swap && !swap && <Button className="min-h-10" variant="secondary" onClick={() => setDialog("swap")}>Swap staffer</Button>}
          {can.swap && swap && <Button className="min-h-10" variant="secondary" disabled={withdraw.busy} onClick={async () => { if (await withdraw.run(() => agencyApi.withdrawSwap(row.id, swap.id))) onChanged(); }}>Withdraw swap</Button>}
          {can.end && <Button className="min-h-10" variant="danger" onClick={() => setDialog("end")}>End representation</Button>}
        </div>
      </div>
      {swap && <p className="text-sm text-muted">Proposed: {swap.staffer_name}. {expiryText(swap.expires_at)}. The current staffer stays until the creator accepts.</p>}
      <ActionError error={withdraw.error} />
      {dialog === "swap" && <SwapDialog orgId={orgId} row={row} onClose={() => setDialog("")} onDone={onChanged} />}
      {dialog === "end" && <EndDialog orgId={orgId} row={row} onClose={() => setDialog("")} onDone={onChanged} />}
    </li>
  );
}

export default function TalentList({ orgId, session }) {
  const res = useResource(() => agencyApi.roster(orgId), [orgId]);
  const can = { swap: canAny(session, ["org.talent.staffer.propose_swap"]), end: canAny(session, ["org.talent.representation.end"]) };
  return (
    <Resource res={res} what="the talent list" isEmpty={(d) => !d.roster.length}
      empty={{ title: "No represented creators yet", text: "When a creator accepts your request, they appear here." }}>
      {(d) => <Card><ul className="divide-y divide-line">{d.roster.map((r) => <RosterRow key={r.id} row={r} orgId={orgId} can={can} onChanged={res.retry} />)}</ul></Card>}
    </Resource>
  );
}
