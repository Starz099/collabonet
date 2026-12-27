import { useNavigate } from "react-router-dom";
import { Select } from "../../components/ui.jsx";
import { cn } from "../../lib/cn.js";
import { ShellTitle, ShellHeading } from "../../components/ShellTitle.jsx";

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
    <div className="flex h-full min-h-0 flex-col">
      <ShellTitle>
        <ShellHeading>Inbox</ShellHeading>
        <span className="type-label-sm inline-flex shrink-0 items-center gap-1.5 rounded-full border border-card-border bg-surface-container-lowest px-gutter-md py-1 text-on-surface-variant" title={`Message sync: ${status}`}>
          <span className={cn("size-2 rounded-full", online || demo ? "bg-accent-lime" : "bg-warn")} aria-hidden />
          {status}
        </span>
        {sides.length > 1 && (
          <Select
            aria-label="Inbox workspace"
            className="type-label-md rounded-full border border-card-border bg-surface-container-lowest px-gutter-md py-1 text-on-surface"
            value={side}
            onChange={(e) => nav("/" + e.target.value + "/inbox")}
          >
            {sides.map((s) => <option key={s}>{s}</option>)}
          </Select>
        )}
      </ShellTitle>
      <div className="min-h-0 flex-1">{children}</div>
    </div>
  );
}
