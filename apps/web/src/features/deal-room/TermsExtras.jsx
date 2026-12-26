import { Field, Input, Select, Textarea } from "../../components/ui.jsx";
import { useConfig } from "./api.js";

// Extra contract terms for the draft form. Limits and the disclosure options come from the deal room settings.
export default function TermsExtras({ t, set }) {
  const config = useConfig();
  const required = typeof t.disclosureRequired === "boolean" ? t.disclosureRequired : config?.default_disclosure_required ?? true;
  return (
    <fieldset className="space-y-3 rounded-lg border border-line p-3">
      <legend className="px-1 text-xs font-medium text-muted">Exclusivity, disclosure and cancellation</legend>
      <div className="grid grid-cols-[1fr_8rem] gap-3">
        <Field label="Exclusivity" hint="Which competitors the creator avoids."><Input value={t.exclusivityText || ""} onChange={(e) => set({ exclusivityText: e.target.value })} placeholder="No rival beverage brands" /></Field>
        <Field label="Days" hint={config ? `Up to ${config.max_exclusivity_days}` : ""}><Input type="number" min={1} max={config?.max_exclusivity_days} value={t.exclusivityDays || ""} onChange={(e) => set({ exclusivityDays: e.target.value })} /></Field>
      </div>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={required} onChange={(e) => set({ disclosureRequired: e.target.checked })} />The creator labels the post as paid</label>
      {required && (
        <Field label="Disclosure wording">
          <div className="flex gap-2">
            <Select className="w-48" value="" onChange={(e) => e.target.value && set({ disclosureText: e.target.value })}>
              <option value="">Pick a label</option>
              {(config?.disclosure_options || []).map((o) => <option key={o} value={o}>{o}</option>)}
            </Select>
            <Input value={t.disclosureText || ""} onChange={(e) => set({ disclosureText: e.target.value })} placeholder="Use #ad in the first line" />
          </div>
        </Field>
      )}
      <div className="grid grid-cols-[8rem_1fr] gap-3">
        <Field label="Cancellation fee %" hint={config ? `Up to ${config.max_cancellation_fee_percent}%` : ""}><Input type="number" min={0} max={config?.max_cancellation_fee_percent} step="0.01" value={t.cancellationFee ?? ""} onChange={(e) => set({ cancellationFee: e.target.value })} /></Field>
        <Field label="Cancellation terms"><Textarea className="min-h-9" value={t.cancellationTerms || ""} onChange={(e) => set({ cancellationTerms: e.target.value })} placeholder="When the fee applies" /></Field>
      </div>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!t.confidential} onChange={(e) => set({ confidential: e.target.checked })} />Keep this contract confidential</label>
    </fieldset>
  );
}
