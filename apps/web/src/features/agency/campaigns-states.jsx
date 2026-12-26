import { Lock } from "lucide-react";
import { Resource } from "./StateViews.jsx";

// A 403 or 404 from the API carries a plain sentence (for example "Your agency must be verified first").
// Show it as the locked state instead of a generic error.
export const LockedSentence = ({ error, what }) => (
  <div role="status" data-testid="locked" className="flex items-start gap-2 rounded-xl border border-line bg-soft px-4 py-4 text-sm text-muted">
    <Lock size={14} className="mt-0.5 shrink-0" />
    <span>{error?.status === 403 && error.message ? error.message : `Your role cannot see ${what}. Ask your administrator.`}</span>
  </div>
);

// Same as Resource, with the locked sentence for 403 and 404.
export function Res({ res, what, isEmpty, empty, children }) {
  if (res.error && (res.error.status === 403 || res.error.status === 404)) return <LockedSentence error={res.error} what={what} />;
  return <Resource res={res} what={what} isEmpty={isEmpty} empty={empty}>{children}</Resource>;
}
