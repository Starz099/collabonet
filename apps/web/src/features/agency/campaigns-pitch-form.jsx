import { useState } from "react";
import { Button, Field, Input, Modal, Select, Textarea } from "../../components/ui.jsx";
import { pitchesApi } from "./campaigns-api.js";
import { FEE_NOTE, FEE_PAYERS, PAYER_WORDS, formFromPitch, pitchBody, validatePitch } from "./campaigns-model.js";
import { ActionError, useAction } from "./StateViews.jsx";

export function FeeFields({ form, set, errors }) {
  const payer = form.fee_payer;
  return (
    <fieldset className="space-y-3 rounded-lg border border-line p-3">
      <legend className="px-1 text-sm font-medium">Agency fee</legend>
      <p className="text-xs text-muted">{FEE_NOTE}</p>
      <Field label="Who pays the agency">
        <Select className="h-10" value={payer} onChange={(e) => set({ fee_payer: e.target.value })}>
          {FEE_PAYERS.map((p) => <option key={p} value={p}>{PAYER_WORDS[p]}</option>)}
        </Select>
      </Field>
      {(payer === "brand" || payer === "both") && (
        <Field label="Brand fee terms" hint="Describe what the brand pays the agency.">
          <Textarea value={form.brand_fee_terms} maxLength={500} onChange={(e) => set({ brand_fee_terms: e.target.value })} />
          {errors.brand_fee_terms && <p role="alert" className="mt-1 text-sm text-bad">{errors.brand_fee_terms}</p>}
        </Field>
      )}
      {(payer === "creator" || payer === "both") && (
        <Field label="Creator fee percent">
          <Input className="h-10" type="number" inputMode="decimal" min="0" max="100" step="0.01" value={form.creator_fee_percent} onChange={(e) => set({ creator_fee_percent: e.target.value })} />
          {errors.creator_fee_percent && <p role="alert" className="mt-1 text-sm text-bad">{errors.creator_fee_percent}</p>}
        </Field>
      )}
    </fieldset>
  );
}

// Create a pitch for a brief (pitch === null) or edit a draft / submitted pitch. Server 422 sentences show inline.
export default function PitchForm({ orgId, brief, pitch, onClose, onDone }) {
  const [form, setForm] = useState(formFromPitch(pitch));
  const [errors, setErrors] = useState({});
  const action = useAction();
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));
  const title = pitch ? `Edit pitch for ${pitch.brief_title}` : `Pitch for ${brief?.title}`;
  const save = async () => {
    const found = validatePitch(form);
    setErrors(found);
    if (Object.keys(found).length) return;
    const body = pitchBody(form, pitch ? {} : { brief_id: brief.id });
    const ok = await action.run(async () => { onDone?.(pitch ? await pitchesApi.edit(orgId, pitch.id, body) : await pitchesApi.create(orgId, body)); });
    if (ok) onClose();
  };
  return (
    <Modal open onClose={onClose} title={title}
      footer={<><Button className="min-h-10" variant="secondary" onClick={onClose}>Cancel</Button><Button className="min-h-10" disabled={action.busy} onClick={save}>{action.busy ? "Saving…" : pitch ? "Save pitch" : "Create draft pitch"}</Button></>}>
      <div className="space-y-3">
        <Field label="Your approach"><Textarea value={form.approach} maxLength={500} onChange={(e) => set({ approach: e.target.value })} placeholder="How your agency would deliver this brief" /></Field>
        <Field label="Timeline"><Input className="h-10" value={form.timeline} maxLength={200} onChange={(e) => set({ timeline: e.target.value })} /></Field>
        <FeeFields form={form} set={set} errors={errors} />
        <ActionError error={action.error} />
      </div>
    </Modal>
  );
}
