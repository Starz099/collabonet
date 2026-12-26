import { Button, Chip } from "../../components/ui.jsx";
import { approvedText, canPropose, canRemove, feeLines, relationshipWord } from "./campaigns-model.js";
import { fmtAmount } from "./model.js";
import { ActionError, useAction } from "./StateViews.jsx";

// The 21.5A table: Creator | Relationship | Stage | Fee. Stage text is the API's stage_label.
export default function SlotTable({ slots, brief, campaign, can, onPropose, onRemove }) {
  const action = useAction();
  const live = campaign.status === "active";
  const fee = feeLines(campaign);
  const run = (fn) => action.run(fn);
  return (
    <section aria-label="Creators" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-base font-semibold">Creators</h2>
        <Chip tone="muted" className="">{approvedText(slots, brief)}</Chip>
      </div>
      <ActionError error={action.error} />
      {!slots.length ? <p className="rounded-xl border border-line bg-soft px-4 py-4 text-sm text-muted">No creators yet. Use Find creators to invite the first one.</p> : (
        <div role="table" className="divide-y divide-line rounded-xl border border-line bg-white" data-testid="slot-table">
          <div role="row" className="hidden grid-cols-[1.4fr_1fr_1.6fr_1.4fr_auto] gap-3 px-4 py-2 text-xs font-medium text-muted md:grid">
            <span role="columnheader">Creator</span><span role="columnheader">Relationship</span><span role="columnheader">Stage</span><span role="columnheader">Fee</span><span role="columnheader" className="w-40" />
          </div>
          {slots.map((s) => (
            <div role="row" key={s.id} data-testid="slot-row" className="grid gap-2 px-4 py-3 text-sm md:grid-cols-[1.4fr_1fr_1.6fr_1.4fr_auto] md:items-center md:gap-3">
              <div role="cell" className="min-w-0"><p className="break-words font-medium">{s.creator_name}</p>{s.creator_handle && <p className="text-xs text-muted">@{s.creator_handle}</p>}</div>
              <div role="cell"><span className="text-xs text-muted md:hidden">Relationship: </span>{relationshipWord(s.relationship)}</div>
              <div role="cell" className="break-words"><span className="text-xs text-muted md:hidden">Stage: </span>{s.stage_label}{s.decision_reason ? <span className="block text-xs text-muted">{s.decision_reason}</span> : null}</div>
              <div role="cell" className="break-words"><span className="text-xs text-muted md:hidden">Fee: </span>{s.proposed_rate != null ? `Rate ${fmtAmount(s.proposed_rate, s.currency)}` : ""}{fee.length ? <span className="block text-xs text-muted">{fee[0]}</span> : null}</div>
              <div role="cell" className="flex flex-wrap gap-2 md:w-40 md:justify-end">
                {live && can.propose && canPropose(s) && <Button className="min-h-10" size="sm" disabled={action.busy} onClick={() => run(() => onPropose(s))}>Propose to brand</Button>}
                {live && can.remove && canRemove(s) && <Button className="min-h-10" size="sm" variant="secondary" disabled={action.busy} onClick={() => run(() => onRemove(s))}>Remove</Button>}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
