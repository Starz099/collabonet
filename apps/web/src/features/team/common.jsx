import { useCallback, useEffect, useRef, useState } from "react";
import { Lock, MoreHorizontal, RotateCw } from "lucide-react";
import { Button, Card } from "../../components/ui.jsx";

// Loads one API resource with loading, error and retry states (flow v3, 21.5).
export function useResource(load, deps) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const seq = useRef(0);
  const run = useCallback(async () => {
    const n = ++seq.current;
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const data = await load();
      if (n === seq.current) setState({ data, error: null, loading: false });
    } catch (error) {
      if (n === seq.current) setState({ data: null, error, loading: false });
    }
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { run(); }, [run]);
  return { ...state, retry: run };
}

export const Skeleton = ({ rows = 4 }) => (
  <Card className="divide-y divide-card-border overflow-hidden" aria-busy="true">
    {Array.from({ length: rows }, (_, i) => (
      <div key={i} className="flex items-center gap-gutter-lg px-gutter-lg py-gutter-lg">
        <span className="size-9 fw-shimmer rounded-full bg-surface-container" />
        <span className="h-3 w-40 fw-shimmer rounded-full bg-surface-container" />
        <span className="ml-auto h-3 w-20 fw-shimmer rounded-full bg-surface-container" />
      </div>
    ))}
  </Card>
);

// Shared table look (Team, Branches, Audit log): tinted header row, roomy cells.
export const TABLE = {
  head: "type-label-md border-b border-card-border bg-surface-container-low text-left text-on-surface-variant",
  th: "px-gutter-lg py-gutter-md font-medium",
  td: "px-gutter-lg py-gutter-md",
  body: "divide-y divide-card-border",
};

export function ErrorState({ what, error, onRetry }) {
  const expired = error?.status === 401;
  return (
    <div role="alert" className="type-body-md rounded-xl border border-card-border bg-unread-container px-gutter-xl py-gutter-lg">
      <p className="type-title-md text-bad">{expired ? "Your session ended. Sign in again." : `Could not load ${what}.`}</p>
      {!expired && <p className="mt-1 text-on-surface-variant">{error?.message || "The request failed."}</p>}
      {onRetry && !expired && <Button className="mt-3" size="sm" variant="secondary" onClick={onRetry}><RotateCw size={13} />Retry</Button>}
    </div>
  );
}

export const NoAccess = ({ text }) => (
  <div className="type-body-md flex items-center gap-gutter-sm rounded-xl border border-card-border bg-surface-container-low px-gutter-xl py-gutter-lg text-on-surface-variant"><Lock size={14} />{text} Ask your administrator.</div>
);

export const FormError = ({ error }) => (error ? <p role="alert" className="text-sm text-bad">{typeof error === "string" ? error : error.message}</p> : null);

// A small "⋯" menu. Items: { label, onClick, disabled, danger, hidden }.
export function RowMenu({ items, label = "Actions" }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const close = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const key = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", key); };
  }, [open]);
  const visible = items.filter((i) => !i.hidden);
  if (!visible.length) return <span className="inline-block w-8" />;
  return (
    <div ref={ref} className="relative inline-block text-left">
      <button aria-label={label} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)} className="grid size-8 place-items-center rounded-full text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface"><MoreHorizontal size={16} /></button>
      {open && (
        <div role="menu" className="pop-in absolute right-0 z-30 mt-1 w-52 overflow-hidden rounded-lg border border-card-border bg-surface-container-lowest py-1 shadow-card-hover">
          {visible.map((i) => (
            <button key={i.label} role="menuitem" disabled={i.disabled} title={i.title}
              onClick={() => { setOpen(false); i.onClick(); }}
              className={`type-body-md block w-full px-gutter-md py-gutter-sm text-left hover:bg-surface-container-low disabled:cursor-not-allowed disabled:opacity-45 ${i.danger ? "text-bad" : "text-on-surface"}`}>{i.label}</button>
          ))}
        </div>
      )}
    </div>
  );
}
