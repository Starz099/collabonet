import { Field, Input, Select, Textarea } from "../../components/ui.jsx";
import { useConfig } from "./api.js";

// Extra contract terms for the draft form. Limits and the disclosure options come from the deal room settings.
export default function TermsExtras({ t, set }) {
  const config = useConfig();
  const required = typeof t.disclosureRequired === "boolean" ? t.disclosureRequired : config?.default_disclosure_required ?? true;
  return (
    <fieldset className="space-y-gutter-md rounded-lg border border-card-border p-gutter-lg">
      <legend className="type-label-md px-1 text-on-surface-variant">Exclusivity, disclosure and cancellation</legend>
      <div className="grid grid-cols-[1fr_8rem] gap-gutter-md">
        <Field label="Exclusivity" hint="Which competitors the creator avoids."><Input value={t.exclusivityText || ""} onChange={(e) => set({ exclusivityText: e.target.value })} placeholder="No rival beverage brands" /></Field>
        <Field label="Days" hint={config ? `Up to ${config.max_exclusivity_days}` : ""}><Input type="number" min={1} max={config?.max_exclusivity_days} value={t.exclusivityDays || ""} onChange={(e) => set({ exclusivityDays: e.target.value })} /></Field>
      </div>
      <label className="type-body-md flex items-center gap-gutter-sm text-on-surface"><input type="checkbox" className="accent-primary" checked={required} onChange={(e) => set({ disclosureRequired: e.target.checked })} />The creator labels the post as paid</label>
      {required && (
        <Field label="Disclosure wording">
          <div className="flex gap-gutter-sm">
            <Select className="w-48" value="" onChange={(e) => e.target.value && set({ disclosureText: e.target.value })}>
              <option value="">Pick a label</option>
              {(config?.disclosure_options || []).map((o) => <option key={o} value={o}>{o}</option>)}
            </Select>
            <Input value={t.disclosureText || ""} onChange={(e) => set({ disclosureText: e.target.value })} placeholder="Use #ad in the first line" />
          </div>
        </Field>
      )}
      <div className="grid grid-cols-[8rem_1fr] gap-gutter-md">
        <Field label="Cancellation fee %" hint={config ? `Up to ${config.max_cancellation_fee_percent}%` : ""}><Input type="number" min={0} max={config?.max_cancellation_fee_percent} step="0.01" value={t.cancellationFee ?? ""} onChange={(e) => set({ cancellationFee: e.target.value })} /></Field>
        <Field label="Cancellation terms"><Textarea className="min-h-10" value={t.cancellationTerms || ""} onChange={(e) => set({ cancellationTerms: e.target.value })} placeholder="When the fee applies" /></Field>
      </div>
      <label className="type-body-md flex items-center gap-gutter-sm text-on-surface"><input type="checkbox" className="accent-primary" checked={!!t.confidential} onChange={(e) => set({ confidential: e.target.checked })} />Keep this contract confidential</label>
    </fieldset>
  );
}
