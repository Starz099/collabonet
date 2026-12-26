import { useState } from "react";
import { Button, Card, Modal } from "../../components/ui.jsx";
import { pitchesApi } from "./campaigns-api.js";
import { FeeBlock } from "./campaigns-lists.jsx";
import { FeeFields } from "./campaigns-pitch-form.jsx";
import { formFromPitch, pitchBody, validateFee } from "./campaigns-model.js";
import { Locked, ActionError, useAction } from "./StateViews.jsx";

function ChangeFee({ orgId, campaign, onClose, onDone }) {
  const [form, setForm] = useState(formFromPitch(campaign));
  const [errors, setErrors] = useState({});
  const action = useAction();
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));
  const save = async () => {
    const found = validateFee(form);
    setErrors(found);
    if (Object.keys(found).length) return;
    const { fee_payer, brand_fee_terms, creator_fee_percent } = pitchBody(form);
    if (await action.run(() => pitchesApi.changeFee(orgId, campaign.id, { fee_payer, brand_fee_terms, creator_fee_percent }))) { onDone(); onClose(); }
  };
  return (
    <Modal open onClose={onClose} title="Change fee"
      footer={<><Button className="min-h-10" variant="secondary" onClick={onClose}>Cancel</Button><Button className="min-h-10" disabled={action.busy} onClick={save}>{action.busy ? "Confirming…" : "Confirm and request change"}</Button></>}>
      <div className="space-y-3">
        <p role="note" className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-warn">Changing the fee needs a fresh verification. The brand and every creator on this campaign must agree to the new fee again before it applies.</p>
        <FeeFields form={form} set={set} errors={errors} />
        <ActionError error={action.error} />
      </div>
    </Modal>
  );
}

export default function FeePanel({ campaign, canView, canSet, orgId, onChanged }) {
  const [changing, setChanging] = useState(false);
  const live = campaign.status === "active";
  return (
    <Card className="space-y-3 p-4" data-testid="fee-panel">
      <h2 className="text-base font-semibold">Fees</h2>
      {!canView ? <Locked what="see fees" /> : (
        <>
          <FeeBlock fee={campaign} />
          {campaign.fee_version != null && <p className="text-xs text-muted">Fee version {campaign.fee_version}</p>}
          {campaign.pending_fee_change && <p role="status" className="text-sm text-warn">A fee change is waiting for agreement.</p>}
          {canSet && live && <Button className="min-h-10" variant="secondary" onClick={() => setChanging(true)}>Change fee</Button>}
        </>
      )}
      {changing && <ChangeFee orgId={orgId} campaign={campaign} onClose={() => setChanging(false)} onDone={onChanged} />}
    </Card>
  );
}
