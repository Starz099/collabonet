import { useState } from "react";
import { canAny } from "../../lib/perms.js";
import { Button, Card, Chip, Tabs } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { agencyApi } from "./api.js";
import { expiryText, statusLabel, statusTone, stafferLine } from "./model.js";
import { ActionError, Resource, useAction } from "./StateViews.jsx";

function RequestRow({ row, orgId, canWithdraw, onChanged }) {
  const action = useAction();
  return (
    <li className="space-y-2 px-4 py-4" data-testid="request-row">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <p className="font-medium">{row.creator_name}</p>
          <p className="text-sm text-muted">{stafferLine(row)}{row.suggested_role_key ? ` · Suggested role: ${row.suggested_role_key}` : ""}</p>
          {row.message && <p className="mt-1 text-sm">{row.message}</p>}
        </div>
        <Chip tone={statusTone(row.status)}>{statusLabel(row.status)}</Chip>
        {row.status === "pending" && canWithdraw && <Button className="min-h-10" variant="secondary" disabled={action.busy} onClick={async () => { if (await action.run(() => agencyApi.withdrawRequest(orgId, row.id))) onChanged(); }}>Withdraw</Button>}
      </div>
      {row.status === "pending" && <p className="text-xs text-muted">{expiryText(row.expires_at)}</p>}
      <ActionError error={action.error} />
    </li>
  );
}

const FILTERS = [["", "All"], ["pending", "Waiting"], ["active", "Accepted"], ["declined", "Declined"], ["withdrawn", "Withdrawn"], ["expired", "Expired"]];

export default function SentRequests({ orgId, session }) {
  const [status, setStatus] = useState("");
  const res = useResource(() => agencyApi.requests(orgId, status), [orgId, status]);
  const canWithdraw = canAny(session, ["org.talent.requests.withdraw"]);
  return (
    <div className="space-y-4">
      <Tabs className="!mb-0" value={status} onChange={setStatus} tabs={FILTERS.map(([key, label]) => ({ key, label }))} />
      <Resource res={res} what="sent requests" isEmpty={(d) => !d.requests.length}
        empty={{ title: "No requests", text: status ? "No requests have this status." : "Requests you send from Find Creators appear here." }}>
        {(d) => <Card><ul className="divide-y divide-line">{d.requests.map((r) => <RequestRow key={r.id} row={r} orgId={orgId} canWithdraw={canWithdraw} onChanged={res.retry} />)}</ul></Card>}
      </Resource>
    </div>
  );
}
