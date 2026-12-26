// Contract terms added in section 19.6: exclusivity, disclosure, cancellation fee and the confidential flag.
const text = (v) => (typeof v === "string" && v.trim() ? v.trim() : null);

export function termsExtrasBody(t) {
  return {
    exclusivity_text: text(t.exclusivityText),
    exclusivity_days: t.exclusivityDays ? Number(t.exclusivityDays) : null,
    // null lets the API apply the default from the deal room settings
    disclosure_required: typeof t.disclosureRequired === "boolean" ? t.disclosureRequired : null,
    disclosure_text: text(t.disclosureText),
    cancellation_fee_percent: t.cancellationFee === "" || t.cancellationFee == null ? null : String(t.cancellationFee),
    cancellation_terms_text: text(t.cancellationTerms),
    is_confidential: !!t.confidential,
  };
}

export const termsExtrasFromApi = (v) => ({
  exclusivityText: v.exclusivity_text || "", exclusivityDays: v.exclusivity_days || "",
  disclosureRequired: v.disclosure_required, disclosureText: v.disclosure_text || "",
  cancellationFee: v.cancellation_fee_percent ?? "", cancellationTerms: v.cancellation_terms_text || "",
  confidential: !!v.is_confidential,
});
