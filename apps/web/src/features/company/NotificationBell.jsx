import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell, CheckCheck } from "lucide-react";
import { notifications, safeLink } from "./api.js";
import { cn } from "../../lib/cn.js";

const POLL_MS = 60000;

function ago(iso) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return new Date(iso).toLocaleDateString();
}

// The bell and its list for every workspace. Counts refresh every minute and when the list opens.
export default function NotificationBell({ base }) {
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [onlyUnread, setOnlyUnread] = useState(false);
  const [state, setState] = useState({ items: [], next: null, loading: false, error: null });
  const ref = useRef(null);
  const navigate = useNavigate();

  const refreshCount = useCallback(() => notifications.count(base).then((r) => setUnread(r.unread_count)).catch(() => {}), [base]);
  const load = useCallback(async (offset = 0) => {
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const r = await notifications.list(base, { unread: onlyUnread, offset });
      setUnread(r.unread_count);
      setState((s) => ({ items: offset ? [...s.items, ...r.notifications] : r.notifications, next: r.next_offset, loading: false, error: null }));
    } catch (error) {
      setState((s) => ({ ...s, loading: false, error }));
    }
  }, [base, onlyUnread]);

  useEffect(() => {
    refreshCount();
    const t = setInterval(refreshCount, POLL_MS);
    return () => clearInterval(t);
  }, [refreshCount]);
  useEffect(() => { if (open) load(0); }, [open, load]);
  useEffect(() => {
    if (!open) return;
    const close = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const key = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", key); };
  }, [open]);

  const openItem = async (n) => {
    if (!n.read_at) {
      const r = await notifications.mark(base, n.id).catch(() => null);
      if (r) {
        setUnread(r.unread_count);
        setState((s) => ({ ...s, items: s.items.map((x) => (x.id === n.id ? r.notification : x)) }));
      }
    }
    const link = safeLink(n.deep_link);
    if (link) { setOpen(false); navigate(link); }
  };
  const readAll = async () => {
    const r = await notifications.readAll(base).catch(() => null);
    if (r) { setUnread(0); load(0); }
  };

  return (
    <div ref={ref} className="relative">
      <button aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"} aria-haspopup="dialog" aria-expanded={open}
        onClick={() => setOpen(!open)} className={cn("bell relative inline-flex size-9 items-center justify-center rounded-full border border-card-border bg-surface-container-lowest text-on-surface transition-colors duration-state-change ease-state-change hover:bg-surface-container-low")}>
        <Bell size={17} strokeWidth={1.8} />
        {unread > 0 && <span className="badge-live absolute -right-1 -top-1 grid min-w-[18px] place-items-center rounded-full bg-primary px-1 text-[10px] font-semibold leading-[18px] text-on-primary">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && (
        <div role="dialog" aria-label="Notifications" className="pop-in absolute right-0 z-40 mt-2 w-[22rem] max-w-[92vw] overflow-hidden rounded-xl border border-line bg-white shadow-xl">
          <div className="flex items-center gap-2 border-b border-line px-4 py-2.5">
            <h2 className="text-sm font-semibold">Notifications</h2>
            <label className="ml-auto flex items-center gap-1.5 text-xs text-muted"><input type="checkbox" checked={onlyUnread} onChange={(e) => setOnlyUnread(e.target.checked)} />Unread only</label>
            <button title="Mark all as read" disabled={!unread} onClick={readAll} className="rounded-md p-1 text-muted hover:bg-soft hover:text-ink disabled:opacity-40"><CheckCheck size={15} /></button>
          </div>
          <div className="max-h-96 overflow-y-auto">
            {state.error && <p role="alert" className="px-4 py-3 text-sm text-bad">Could not load notifications. <button className="underline" onClick={() => load(0)}>Retry</button></p>}
            {!state.error && !state.loading && !state.items.length && <p className="px-4 py-6 text-center text-sm text-muted">{onlyUnread ? "Nothing unread." : "No notifications yet."}</p>}
            <ul className="divide-y divide-line">
              {state.items.map((n) => (
                <li key={n.id}>
                  <button onClick={() => openItem(n)} className={cn("flex w-full items-start gap-2.5 px-4 py-3 text-left hover:bg-soft", !n.read_at && "bg-accent-soft/40")}>
                    <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", n.read_at ? "bg-transparent" : "bg-accent")} aria-hidden />
                    <span className="min-w-0 flex-1">
                      <span className="block text-[13px] font-medium">{n.title}</span>
                      {n.body && <span className="block truncate text-xs text-muted">{n.body}</span>}
                      <span className="mt-0.5 block text-[11px] text-faint">{ago(n.created_at)}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            {state.loading && <p className="px-4 py-3 text-xs text-muted">Loading…</p>}
            {state.next != null && !state.loading && <button className="w-full border-t border-line px-4 py-2.5 text-xs text-accent hover:bg-soft" onClick={() => load(state.next)}>Show older</button>}
          </div>
        </div>
      )}
    </div>
  );
}
