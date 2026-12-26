import { useNavigate } from "react-router-dom";
import { cn } from "../../lib/cn.js";

// Thin frame around the inbox.
//
// The inbox used to be a top-level route and carried its own wordmark, back
// link and sign-out. It now renders inside the workspace shell, which already
// provides all of that, so only the inbox-specific controls remain: which side
// of the account you are reading, and whether the poll is keeping up.
export default function MessagingShell({ account, side, online, demo = false, children }) {
  const nav = useNavigate();
  const sides = account.inbox_sides || [];
  const status = demo ? "Local demo" : online ? "Synced" : "Retrying";
  return (
    <div className="flex h-full flex-col bg-card text-ink">
      <header className="flex h-12 shrink-0 items-center gap-3 border-b border-line px-4 sm:px-6">
        <h1 className="text-sm font-semibold">Inbox</h1>
        {sides.length > 1 && (
          <select
            aria-label="Inbox workspace"
            className="rounded-md border border-line bg-white px-1.5 py-1 text-xs"
            value={side}
            onChange={(e) => nav("/" + e.target.value + "/inbox")}
          >
            {sides.map((s) => <option key={s}>{s}</option>)}
          </select>
        )}
        <span className="ml-auto flex shrink-0 items-center gap-1.5 text-xs text-muted" title={`Message sync: ${status}`}>
          <span className={cn("size-1.5 rounded-full", online || demo ? "bg-ok" : "bg-warn")} aria-hidden />
          {status}
        </span>
      </header>
      <main className="min-h-0 flex-1 overflow-hidden">{children}</main>
    </div>
  );
}
