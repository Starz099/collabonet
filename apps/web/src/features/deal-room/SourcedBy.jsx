import { Link2, Info } from "lucide-react";
import { FeeBlock } from "../brand-agencies/shared.jsx";

// Read-only card on a deal an agency sourced, plus the conflict banner the API sends the creator.
// The brand signs and pays the creator. The agency's fees are settled outside the platform.
export default function SourcedBy({ source, conflict }) {
  if (!source) return null;
  const row = { fee_payer: source.fee_payer, brand_fee_terms: source.brand_fee_terms, creator_fee_percent: source.creator_fee_percent };
  return (
    <div className="space-y-3">
      {conflict && <p role="alert" data-testid="agency-conflict" className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-warn"><Info size={14} className="mt-0.5 shrink-0" />{conflict}</p>}
      <div className="space-y-2 rounded-xl border border-line bg-white p-4" data-testid="sourced-by">
        <p className="flex items-center gap-2 text-sm font-medium"><Link2 size={14} />Sourced by {source.agency_name}{source.status && <span className="text-xs font-normal text-muted">Campaign {String(source.status).replace(/_/g, " ")}</span>}</p>
        <FeeBlock row={row} />
      </div>
    </div>
  );
}
