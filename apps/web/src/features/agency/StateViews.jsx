import { useCallback, useState } from "react";
import { AlertTriangle, Lock, RotateCw } from "lucide-react";
import { Button, Card, Empty } from "../../components/ui.jsx";
import { errorKind } from "./model.js";

// One set of loading, empty, error, locked and conflict views for every agency screen.

export const Loading = ({ rows = 4 }) => (
  <Card className="divide-y divide-line" aria-busy="true" aria-label="Loading">
    {Array.from({ length: rows }, (_, i) => (
      <div key={i} className="flex items-center gap-3 px-4 py-4">
        <span className="size-8 shrink-0 animate-pulse rounded-full bg-soft" />
        <span className="h-3 w-32 max-w-[40%] animate-pulse rounded bg-soft" />
        <span className="ml-auto h-3 w-16 animate-pulse rounded bg-soft" />
      </div>
    ))}
  </Card>
);

export const Locked = ({ what }) => (
  <div role="status" className="flex items-start gap-2 rounded-xl border border-line bg-soft px-4 py-4 text-sm text-muted">
    <Lock size={14} className="mt-0.5 shrink-0" /><span>Your role cannot {what}. Ask your administrator.</span>
  </div>
);

export const Conflict = ({ error }) => (
  <p role="alert" data-testid="conflict" className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-warn">
    <AlertTriangle size={14} className="mt-0.5 shrink-0" /><span>{error?.message || "This changed while you were working."}</span>
  </p>
);

export function ErrorView({ what, error, onRetry }) {
  const kind = errorKind(error);
  if (kind === "locked") return <Locked what={`see ${what}`} />;
  if (kind === "conflict") return <Conflict error={error} />;
  if (error?.status === 401) return <p role="alert" className="text-sm text-bad">Your session ended. Sign in again.</p>;
  return (
    <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-4 text-sm">
      <p className="font-medium text-bad">{kind === "forbidden" ? `You cannot open ${what} right now.` : `Could not load ${what}.`}</p>
      <p className="mt-1 text-muted">{error?.message || "The request failed."}</p>
      {onRetry && <Button className="mt-3 min-h-10" size="sm" variant="secondary" onClick={onRetry}><RotateCw size={13} />Retry</Button>}
    </div>
  );
}

// An action's failure, shown next to the button that caused it.
export function ActionError({ error }) {
  if (!error) return null;
  if (error.status === 409) return <Conflict error={error} />;
  const prefix = error.status === 404 ? "Your role cannot do this. Ask your administrator. " : "";
  return <p role="alert" className="text-sm text-bad">{prefix}{error.message || "The request failed."}</p>;
}

// Runs one write at a time and keeps its error for ActionError. run() resolves to true on success.
export function useAction() {
  const [state, setState] = useState({ busy: false, error: null });
  const run = useCallback(async (fn) => {
    setState({ busy: true, error: null });
    try { await fn(); setState({ busy: false, error: null }); return true; }
    catch (error) { setState({ busy: false, error }); return false; }
  }, []);
  const clear = useCallback(() => setState({ busy: false, error: null }), []);
  return { ...state, run, clear };
}

// res comes from useResource. Shows the right view for each state, then children(data).
export function Resource({ res, what, isEmpty, empty, children }) {
  if (res.loading && !res.data) return <Loading />;
  if (res.error) return <ErrorView what={what} error={res.error} onRetry={res.retry} />;
  if (!res.data) return null;
  if (isEmpty?.(res.data)) return <Empty title={empty.title} text={empty.text} action={empty.action} />;
  return children(res.data);
}
