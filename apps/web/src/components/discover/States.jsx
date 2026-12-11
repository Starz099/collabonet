import { Component } from "react";
import { Info, RefreshCw, X } from "lucide-react";
import { Button, Card, Empty } from "../ui.jsx";
import { PRESETS } from "../../lib/discover.js";

export const SkeletonCards = ({ n = 6 }) => (
  <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3" aria-busy="true" aria-label="Loading creators">
    {Array.from({ length: n }, (_, i) => (
      <Card key={i} className="animate-pulse p-4">
        <div className="flex gap-3"><div className="size-10 rounded-full bg-soft" /><div className="flex-1 space-y-2"><div className="h-3.5 w-1/2 rounded bg-soft" /><div className="h-3 w-2/3 rounded bg-soft" /></div></div>
        <div className="mt-4 space-y-2"><div className="h-3 w-1/3 rounded bg-soft" /><div className="h-3 w-5/6 rounded bg-soft" /><div className="h-3 w-4/6 rounded bg-soft" /><div className="h-3 w-3/4 rounded bg-soft" /></div>
        <div className="mt-5 flex justify-between"><div className="h-5 w-24 rounded-full bg-soft" /><div className="h-8 w-20 rounded-lg bg-soft" /></div>
      </Card>
    ))}
  </div>
);

export function NoMatch({ blocker, label, onRelax, onFlexible, strict, onClear }) {
  return (
    <Empty title="No creators match every mandatory filter"
      text={blocker && blocker.gain > 0 ? `"${label}" removes the most creators. Relaxing it would show ${blocker.gain}.` : "Try removing a filter, or switch to Flexible to see close matches."}
      action={<div className="flex flex-wrap justify-center gap-2">
        {blocker && blocker.gain > 0 && <Button size="sm" onClick={onRelax}>Relax this filter</Button>}
        {strict && <Button size="sm" variant="secondary" onClick={onFlexible}>Switch to Flexible</Button>}
        <Button size="sm" variant="ghost" onClick={onClear}>Clear filters</Button>
      </div>} />
  );
}

export const InsufficientData = ({ count, labels, onInclude }) => (
  <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-soft px-4 py-3 text-sm">
    <Info size={15} className="shrink-0 text-muted" />
    <p className="min-w-0 flex-1 text-muted"><b className="text-ink">{count} creator{count === 1 ? "" : "s"}</b> match but {count === 1 ? "has" : "have"} not shared {labels.join(", ").toLowerCase()}.</p>
    <Button size="sm" variant="secondary" onClick={onInclude}>Include as Data not shared</Button>
  </div>
);

export class ErrorBoundary extends Component {
  state = { err: null };
  static getDerivedStateFromError(err) { return { err }; }
  render() {
    if (!this.state.err) return this.props.children;
    return (
      <Empty title="The results could not load" text="Your filters are kept. Try again."
        action={<Button size="sm" onClick={() => { this.setState({ err: null }); this.props.onRetry?.(); }}><RefreshCw size={13} />Retry</Button>} />
    );
  }
}

export function PresetBanner({ onPick, onDismiss }) {
  return (
    <div className="mb-4 rounded-xl border border-line bg-white px-4 py-3">
      <div className="flex items-start justify-between gap-3">
        <div><p className="text-sm font-medium">Start from an industry</p><p className="text-xs text-muted">Presets add removable filter chips. Lumen Beverages usually starts with Food and beverage.</p></div>
        <button onClick={onDismiss} className="rounded-md p-1 text-faint hover:bg-soft" aria-label="Dismiss presets"><X size={14} /></button>
      </div>
      <div className="mt-2.5 flex flex-wrap gap-1.5">
        {PRESETS.map((p) => <button key={p.key} onClick={() => onPick(p)} className={`press rounded-full border px-3 py-1 text-xs ${p.key === "food" ? "border-accent bg-accent-soft font-medium text-accent" : "border-line text-muted hover:bg-soft hover:text-ink"}`}>{p.label}</button>)}
      </div>
    </div>
  );
}
