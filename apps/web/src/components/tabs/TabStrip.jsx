// Presentational tab strip. Owns no state: the tab engine supplies everything.
//
// Back and home act on the *active tab's* own history, not the browser's,
// because each tab runs its own router. That is why the reference design puts
// those two controls here instead of relying on the browser chrome.
import * as Icons from "lucide-react";
import { ChevronLeft, House, Plus, X } from "lucide-react";
import { cn } from "../../lib/cn.js";

function Tab({ tab, active, onSelect, onClose }) {
  const Icon = Icons[tab.icon] || Icons.File;
  return (
    <div
      className={cn(
        "press group flex h-8 shrink-0 items-center gap-2 rounded-lg border pl-2.5 pr-1.5 text-[13px] transition-colors",
        active ? "border-line bg-white font-medium text-ink shadow-sm" : "border-transparent text-muted hover:bg-white/70 hover:text-ink",
      )}
    >
      <button type="button" onClick={onSelect} className="flex min-w-0 items-center gap-2" title={tab.title}>
        <Icon size={14} strokeWidth={1.8} className="shrink-0" />
        <span className="max-w-44 truncate">{tab.title}</span>
      </button>
      {tab.closable !== false ? (
        <button
          type="button"
          onClick={onClose}
          aria-label={`Close ${tab.title}`}
          className="grid size-5 shrink-0 place-items-center rounded text-faint opacity-0 transition-opacity hover:bg-soft hover:text-ink group-hover:opacity-100 focus-visible:opacity-100"
        >
          <X size={13} />
        </button>
      ) : (
        <span className="size-5 shrink-0" aria-hidden />
      )}
    </div>
  );
}

export default function TabStrip({
  tabs = [],
  activeId,
  onSelect,
  onClose,
  onAdd,
  onBack,
  onHome,
  canBack = false,
  canAdd = true,
  addHint = "Save this view as a new tab",
}) {
  return (
    <div className="flex h-12 shrink-0 items-center gap-1 border-b border-line bg-bg px-3">
      <button
        type="button" onClick={onBack} disabled={!canBack} aria-label="Back"
        className="grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-soft hover:text-ink disabled:opacity-30 disabled:hover:bg-transparent"
      >
        <ChevronLeft size={17} />
      </button>
      <button
        type="button" onClick={onHome} aria-label="Home"
        className="mr-1 grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-soft hover:text-ink"
      >
        <House size={16} />
      </button>

      <div className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto">
        {tabs.map((t) => (
          <Tab
            key={t.id}
            tab={t}
            active={t.id === activeId}
            onSelect={() => onSelect?.(t.id)}
            onClose={(e) => { e.stopPropagation(); onClose?.(t.id); }}
          />
        ))}
        <button
          type="button" onClick={onAdd} disabled={!canAdd} aria-label={addHint} title={addHint}
          className="grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-soft hover:text-ink disabled:opacity-30 disabled:hover:bg-transparent"
        >
          <Plus size={16} />
        </button>
      </div>
    </div>
  );
}
