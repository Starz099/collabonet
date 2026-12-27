import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Bell, ChevronDown, Copy, Download, History, Trash2, X } from "lucide-react";
import { creatorById } from "../../lib/data.js";
import { Button, Chip, Input, Modal, Select } from "../ui.jsx";
import { cn } from "../../lib/cn.js";

const VIS = ["Private", "Branch", "Organization"];

function useOutside(open, setOpen) {
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const h = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false);
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, [open, setOpen]);
  return ref;
}

export function SavedSearchMenu({ searches, history, person, canSave, canSaveNow, onSave, onOpen, onOpenHistory, onDelete, onDuplicate, onRename, onAlerts, visibilities = VIS }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [vis, setVis] = useState("Private");
  const ref = useRef(null);
  const panelRef = useRef(null);
  const [pos, setPos] = useState({ top: 0, right: 0 });
  // The panel is portaled to <body> so no ancestor (the animated page header) can stack it under the search box.
  useEffect(() => {
    if (!open) return;
    const place = () => { const r = ref.current.getBoundingClientRect(); setPos({ top: r.bottom + 6, right: Math.max(12, window.innerWidth - r.right) }); };
    const out = (e) => { if (!ref.current?.contains(e.target) && !panelRef.current?.contains(e.target)) setOpen(false); };
    const key = (e) => e.key === "Escape" && setOpen(false);
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    document.addEventListener("mousedown", out);
    document.addEventListener("keydown", key);
    return () => { window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true); document.removeEventListener("mousedown", out); document.removeEventListener("keydown", key); };
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <Button variant="secondary" className="h-11 gap-1 px-3.5" onClick={() => setOpen((o) => !o)} aria-expanded={open}>Saved searches <ChevronDown size={15} className="text-on-surface-variant" /></Button>
      {open && createPortal(
        <div ref={panelRef} style={{ "--t": `${pos.top}px`, "--r": `${pos.right}px` }} className="pop-in fixed inset-x-3 bottom-3 z-50 max-h-[75vh] overflow-y-auto rounded-xl border border-line bg-white p-3 shadow-xl sm:inset-x-auto sm:right-[var(--r)] sm:top-[var(--t)] sm:bottom-auto sm:max-h-[calc(100vh-var(--t)-12px)] sm:w-96">
          {canSave && (
            <div className="mb-3 rounded-lg bg-soft p-2.5">
              <p className="mb-1.5 text-xs font-medium">Save this search</p>
              <div className="flex gap-2">
                <Input className="h-8 text-[13px]" placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} />
                <Select className="h-8 w-32 text-[13px]" value={vis} onChange={(e) => setVis(e.target.value)} aria-label="Visibility">{visibilities.map((v) => <option key={v}>{v}</option>)}</Select>
              </div>
              <Button size="sm" className="mt-2" disabled={!name.trim() || !canSaveNow} onClick={() => { onSave(name.trim(), vis); setName(""); }}>Save</Button>
              {!canSaveNow ? <p className="mt-1 text-[11px] text-faint">Nothing to save yet. Close this menu, add a filter, search text or a campaign, then save.</p> : !name.trim() && <p className="mt-1 text-[11px] text-faint">Type a name to enable Save.</p>}
            </div>
          )}
          <p className="mb-1 text-xs font-medium text-muted">Saved</p>
          {searches.length === 0 && <p className="py-2 text-xs text-faint">Nothing saved yet.</p>}
          <ul className="space-y-1">
            {searches.map((s) => {
              const mine = s.ownerId === person.id;
              return (
                <li key={s.id} className="rounded-lg border border-line px-2.5 py-2">
                  <div className="flex items-center gap-2">
                    <button className="min-w-0 flex-1 truncate text-left text-[13px] font-medium hover:text-accent" onClick={() => { onOpen(s); setOpen(false); }}>{s.name}</button>
                    <Chip>{s.visibility}</Chip>
                  </div>
                  <p className="mt-0.5 text-[11px] text-faint">{mine ? "You" : s.ownerName} · {s.filters.length} filter{s.filters.length === 1 ? "" : "s"}{s.text ? ` · "${s.text}"` : ""}</p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    {canSave && <button title="Duplicate" className="rounded p-1 text-faint hover:bg-soft hover:text-ink" onClick={() => onDuplicate(s)}><Copy size={13} /></button>}
                    {mine && <button className="rounded px-1.5 py-0.5 text-[11px] text-muted hover:bg-soft" onClick={() => { const n = window.prompt("Rename search", s.name); if (n?.trim()) onRename(s, n.trim()); }}>Rename</button>}
                    {mine && <label className="ml-auto inline-flex items-center gap-1 text-[11px] text-muted" title="Alerts go only to the owner of the search"><Bell size={11} />Alert me<input type="checkbox" className="size-3.5 accent-ink" checked={!!s.alerts} onChange={() => onAlerts(s)} /></label>}
                    {mine && <button title="Delete" className="rounded p-1 text-faint hover:bg-red-50 hover:text-bad" onClick={() => onDelete(s)}><Trash2 size={13} /></button>}
                  </div>
                </li>
              );
            })}
          </ul>
          <p className="mb-1 mt-3 flex items-center gap-1 text-xs font-medium text-muted"><History size={12} />Recent (last 20)</p>
          {history.length === 0 && <p className="py-1 text-xs text-faint">Your searches appear here.</p>}
          <ul>{history.map((h, i) => <li key={i}><button className="w-full truncate rounded px-1.5 py-1 text-left text-xs text-muted hover:bg-soft hover:text-ink" onClick={() => { onOpenHistory(h); setOpen(false); }}>{h.label}</button></li>)}</ul>
          <p className="mt-3 text-[11px] text-faint">Alerts for new matches go to the person who owns the search, never to the team.</p>
        </div>,
        document.body,
      )}
    </div>
  );
}

export function SaveToList({ lists, onAdd, onCreate }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const ref = useOutside(open, setOpen);
  return (
    <div ref={ref} className="relative">
      <Button size="sm" variant="secondary" onClick={() => setOpen((o) => !o)} aria-expanded={open}>Save to list <ChevronDown size={13} /></Button>
      {open && (
        <div className="absolute bottom-full right-0 z-40 mb-1.5 w-64 rounded-xl border border-line bg-white p-2 shadow-xl">
          {lists.map((l) => <button key={l.id} className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-[13px] hover:bg-soft" onClick={() => { onAdd(l.id); setOpen(false); }}>{l.name}<span className="text-xs text-faint">{l.ids.length}</span></button>)}
          <div className="mt-1 flex gap-1.5 border-t border-line pt-2">
            <Input className="h-8 text-[13px]" placeholder="New list name" value={name} onChange={(e) => setName(e.target.value)} />
            <Button size="sm" disabled={!name.trim()} onClick={() => { onCreate(name.trim()); setName(""); setOpen(false); }}>Add</Button>
          </div>
          <p className="mt-1.5 px-1 text-[11px] text-faint">Lists are for planning. Saving to a list never claims a creator.</p>
        </div>
      )}
    </div>
  );
}

export function ListsModal({ open, onClose, lists, person, canManage, canExport, onVisibility, onRemove, onDelete, onExport, visibilities = VIS, exportQuota }) {
  return (
    <Modal open={open} onClose={onClose} wide title="Creator lists">
      <p className="mb-3 text-xs text-muted">Lists are planning tools. They never claim a creator or block a colleague. Export happens from a list, only for permitted roles, and is logged.{exportQuota ? ` ${exportQuota.remaining} of ${exportQuota.daily_limit} exports left today.` : ""}</p>
      {lists.length === 0 && <p className="py-6 text-center text-sm text-muted">No lists yet. Select creators and choose Save to list.</p>}
      <div className="space-y-3">
        {lists.map((l) => {
          const mine = l.ownerId === person.id;
          return (
            <div key={l.id} className="rounded-xl border border-line p-3">
              <div className="flex flex-wrap items-center gap-2">
                <p className="text-sm font-medium">{l.name}</p><span className="text-xs text-faint">{l.ids.length} creator{l.ids.length === 1 ? "" : "s"} · {mine ? "yours" : `by ${l.ownerName}`}</span>
                <div className="ml-auto flex items-center gap-2">
                  {mine && canManage ? <Select className="h-8 w-32 text-[13px]" value={l.visibility} onChange={(e) => onVisibility(l, e.target.value)} aria-label="Visibility">{visibilities.map((v) => <option key={v}>{v}</option>)}</Select> : <Chip>{l.visibility}</Chip>}
                  {canExport && <Button size="sm" variant="secondary" disabled={exportQuota?.remaining === 0} title={exportQuota?.remaining === 0 ? "Daily export limit reached" : ""} onClick={() => onExport(l)}><Download size={13} />Export</Button>}
                  {mine && canManage && <button className="rounded p-1 text-faint hover:bg-red-50 hover:text-bad" title="Delete list" onClick={() => onDelete(l)}><Trash2 size={14} /></button>}
                </div>
              </div>
              <ul className="mt-2 flex flex-wrap gap-1.5">
                {l.ids.map((id) => <li key={id}><span className={cn("inline-flex items-center gap-1 rounded-full border border-line bg-soft px-2 py-0.5 text-xs")}>{creatorById(id)?.name}{mine && canManage && <button aria-label={`Remove ${creatorById(id)?.name}`} onClick={() => onRemove(l, id)} className="text-faint hover:text-bad"><X size={11} /></button>}</span></li>)}
              </ul>
            </div>
          );
        })}
      </div>
    </Modal>
  );
}
