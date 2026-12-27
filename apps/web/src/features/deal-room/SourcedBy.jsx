import { Link2, Info } from "lucide-react";
import { FeeBlock } from "../brand-agencies/shared.jsx";

// Read-only card on a deal an agency sourced, plus the conflict banner the API sends the creator.
// The brand signs and pays the creator. The agency's fees are settled outside the platform.
export default function SourcedBy({ source, conflict }) {
  if (!source) return null;
  const row = { fee_payer: source.fee_payer, brand_fee_terms: source.brand_fee_terms, creator_fee_percent: source.creator_fee_percent };
  return (
    <div className="space-y-gutter-md">
      {conflict && <p role="alert" data-testid="agency-conflict" className="type-body-md flex items-start gap-gutter-sm rounded-lg border border-amber-200 bg-amber-50 px-gutter-lg py-gutter-md text-warn"><Info size={16} className="mt-0.5 shrink-0" />{conflict}</p>}
      <div className="space-y-gutter-sm rounded-xl border border-card-border bg-surface-container-lowest p-gutter-xl" data-testid="sourced-by">
        <p className="type-title-md flex flex-wrap items-center gap-gutter-sm text-on-surface"><Link2 size={16} />Sourced by {source.agency_name}{source.status && <span className="type-body-sm text-on-surface-variant">Campaign {String(source.status).replace(/_/g, " ")}</span>}</p>
        <FeeBlock row={row} />
      </div>
    </div>
  );
}
