import { BadgeCheck, CircleHelp, Lock } from "lucide-react";
import { SOURCE, ago } from "../../lib/discover.js";
import { cn } from "../../lib/cn.js";

const SRC_HELP = {
  C: "Pulled from the creator's connected account.",
  D: "Entered by the creator. Not independently checked.",
  V: "Checked by CollaboNet.",
  E: "A model estimate. Treat it as a range, not a fact.",
  S: "Calculated from CollaboNet activity.",
};

// Every metric names its source and when it was last updated.
export function Src({ src, at, className }) {
  return (
    <span title={`${SOURCE[src]}. ${SRC_HELP[src]}${at ? ` Updated ${ago(at)}.` : ""}`} className={cn("inline-flex items-center gap-1 text-[11px] text-faint", className)}>
      {SOURCE[src]}{at && <> · {ago(at)}</>}
    </span>
  );
}

export const NotShared = ({ children = "Not shared" }) => <span className="text-faint italic">{children}</span>;

export const VerifiedMark = ({ verified }) => verified
  ? <BadgeCheck size={14} className="shrink-0 text-accent" aria-label="Verified" />
  : <span className="shrink-0 rounded border border-line px-1 text-[10px] font-normal text-faint">Not verified</span>;

export const LockNote = ({ children }) => (
  <p className="flex items-center gap-1.5 rounded-lg bg-soft px-3 py-2 text-xs text-muted"><Lock size={12} className="shrink-0" />{children}</p>
);

export const Help = ({ text }) => <span title={text} className="inline-flex align-middle text-faint"><CircleHelp size={12} /></span>;
