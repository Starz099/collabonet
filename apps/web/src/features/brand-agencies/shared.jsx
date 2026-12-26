import { useState } from "react";
import { Button, Field, Modal, Textarea } from "../../components/ui.jsx";
import { ActionError, useAction } from "../agency/StateViews.jsx";
import { FEE_NOTE, feeLines, feeOf } from "./model.js";

// Fee terms for both sides of one pitch, proposal or invite. `note` adds the "settled outside the platform" sentence.
export function FeeBlock({ row, currency, note = true, title = "Fee terms" }) {
  const lines = feeLines(feeOf(row), currency || row?.currency);
  if (!lines.length) return null;
  return (
    <div className="rounded-lg bg-soft px-3 py-2 text-sm" data-testid="fee-block">
      <p className="text-xs font-medium text-muted">{title}</p>
      <ul className="mt-1 space-y-0.5">{lines.map((l) => <li key={l}>{l}</li>)}</ul>
      {note && <p className="mt-1 text-xs text-muted">{FEE_NOTE}</p>}
    </div>
  );
}

// A confirm dialog with an optional reason box. onSubmit(text) must throw to keep the dialog open and show the error.
export function ReasonDialog({ open, onClose, title, text, cta, danger, label = "Reason (optional)", required, onSubmit, children }) {
  const [value, setValue] = useState("");
  const act = useAction();
  const close = () => { setValue(""); act.clear(); onClose(); };
  return (
    <Modal open={open} onClose={close} title={title}
      footer={<><Button variant="secondary" className="min-h-10" onClick={close}>Cancel</Button>
        <Button variant={danger ? "danger" : "primary"} className="min-h-10" disabled={act.busy || (required && !value.trim())}
          onClick={async () => { if (await act.run(() => onSubmit(value.trim()))) close(); }}>{cta}</Button></>}>
      {text && <p className="mb-3 text-sm text-muted">{text}</p>}
      {children}
      <Field label={label}><Textarea value={value} onChange={(e) => setValue(e.target.value)} maxLength={500} /></Field>
      <div className="mt-2"><ActionError error={act.error} /></div>
    </Modal>
  );
}
