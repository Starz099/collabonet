import { Component } from "react";
import { Info, RefreshCw, X } from "lucide-react";
import { Button, Card, Empty } from "../ui.jsx";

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

// `noun` and `text` let other searches (Find Work) reuse it; Discover keeps the defaults.
export function NoMatch({ blocker, label, onRelax, onFlexible, strict, onClear, noun = "creators", text, relaxLabel = "Relax this filter", flexibleLabel = "Switch to Flexible", extra }) {
  return (
    <Empty title={`No ${noun} match every mandatory filter`}
      text={text || (blocker && blocker.gain > 0 ? `"${label}" removes the most ${noun}. Relaxing it would show ${blocker.gain}.` : "Try removing a filter, or switch to Flexible to see close matches.")}
      action={<div className="flex flex-wrap justify-center gap-2">
        {blocker && blocker.gain > 0 && <Button size="sm" onClick={onRelax}>{relaxLabel}</Button>}
        {strict && <Button size="sm" variant="secondary" onClick={onFlexible}>{flexibleLabel}</Button>}
        <Button size="sm" variant="ghost" onClick={onClear}>Clear filters</Button>
        {extra}
      </div>} />
  );
}

// Find Work skeletons: the same shape as the real cards (avatar, cover, two lines, pills, action bar), so nothing jumps
// when the data arrives. The shimmer sweeps with background-position and stops under reduced motion.
const S = ({ className }) => <div className={`fw-shimmer rounded ${className}`} />;
export const FeedCardSkeleton = () => (
  <div className="overflow-hidden rounded-2xl border border-line bg-white" aria-hidden="true">
    <div className="flex items-center gap-3 p-4"><S className="size-10 rounded-full" /><div className="flex-1 space-y-2"><S className="h-3.5 w-2/5" /><S className="h-3 w-1/4" /></div></div>
    <S className="aspect-[4/3] w-full rounded-none sm:aspect-video" />
    <div className="space-y-3 p-4"><S className="h-4 w-4/5" /><S className="h-4 w-3/5" /><S className="h-5 w-1/3" />
      <div className="flex gap-2"><S className="h-6 w-16 rounded-full" /><S className="h-6 w-20 rounded-full" /><S className="h-6 w-14 rounded-full" /></div></div>
    <div className="flex gap-2 border-t border-line p-3"><S className="h-9 flex-1 rounded-lg" /><S className="size-9 rounded-lg" /><S className="size-9 rounded-lg" /><S className="size-9 rounded-lg" /></div>
  </div>
);
export const EventCardSkeleton = () => (
  <div className="flex gap-4 rounded-2xl border border-line bg-white p-4" aria-hidden="true">
    <S className="h-24 w-20 shrink-0 rounded-xl" />
    <div className="flex-1 space-y-2.5"><S className="h-4 w-3/4" /><S className="h-3 w-1/2" /><S className="h-1.5 w-full rounded-full" />
      <div className="flex gap-2"><S className="h-6 w-16 rounded-full" /><S className="h-6 w-24 rounded-full" /></div><S className="h-9 w-32 rounded-lg" /></div>
  </div>
);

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

export function PresetBanner({ presets, onPick, onDismiss }) {
  return (
    <div className="flex w-full flex-wrap items-center gap-1.5" title="Presets add removable filter chips you can adjust.">
      <span className="type-label-md mr-1 text-on-surface">Start from an industry:</span>
      {presets.map((p) => (
        <button key={p.key} type="button" onClick={() => onPick(p)}
          className={`type-label-sm press rounded-full border px-3 py-1 transition-colors duration-state-change ease-state-change ${p.key === "food" ? "border-primary bg-primary text-on-primary" : "border-card-border bg-surface-container-lowest text-on-surface-variant hover:text-on-surface"}`}>{p.label}</button>
      ))}
      <button type="button" onClick={onDismiss} className="grid size-7 place-items-center rounded-full text-on-surface-variant hover:bg-surface-container-low" aria-label="Dismiss presets"><X size={14} /></button>
    </div>
  );
}
