import { useState } from "react";
import { Button, Field, Modal, Textarea } from "../../components/ui.jsx";
import { ActionError, useAction } from "../agency/StateViews.jsx";
import { FEE_NOTE, feeLines, feeOf } from "./model.js";

// The thread link, drawn as the design's secondary button.
export const THREAD_LINK = "type-label-md inline-flex min-h-10 items-center gap-gutter-xs rounded-lg border border-card-border bg-surface-container-low px-gutter-lg py-1 text-on-surface hover:bg-surface-container";

// Fee terms for both sides of one pitch, proposal or invite. `note` adds the "settled outside the platform" sentence.
export function FeeBlock({ row, currency, note = true, title = "Fee terms" }) {
  const lines = feeLines(feeOf(row), currency || row?.currency);
  if (!lines.length) return null;
  return (
    <div className="type-body-md rounded-lg bg-surface-container-low px-gutter-md py-gutter-sm text-on-surface" data-testid="fee-block">
      <p className="type-label-md text-on-surface-variant">{title}</p>
      <ul className="mt-1 space-y-0.5">{lines.map((l) => <li key={l}>{l}</li>)}</ul>
      {note && <p className="type-body-sm mt-1 text-on-surface-variant">{FEE_NOTE}</p>}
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
      {text && <p className="type-body-md mb-gutter-md text-on-surface-variant">{text}</p>}
      {children}
      <Field label={label}><Textarea value={value} onChange={(e) => setValue(e.target.value)} maxLength={500} /></Field>
      <div className="mt-2"><ActionError error={act.error} /></div>
    </Modal>
  );
}
