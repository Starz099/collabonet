import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { ALL_EMOJI, EMOJI } from "../../lib/emoji.js";
import { cn } from "../../lib/cn.js";

const RECENT = "collabonet-emoji-recent";
const getRecent = () => { try { return JSON.parse(localStorage.getItem(RECENT) || "[]"); } catch { return []; } };

export function EmojiPicker({ onPick }) {
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("smileys");
  const [recent, setRecent] = useState(getRecent);
  const list = useMemo(() => {
    if (q.trim()) return ALL_EMOJI.filter((x) => x.k.includes(q.trim().toLowerCase()));
    if (cat === "recent") return recent.map((e) => ({ e, k: "" }));
    return EMOJI.find((c) => c.key === cat).list;
  }, [q, cat, recent]);
  const pick = (e) => {
    const next = [e, ...recent.filter((x) => x !== e)].slice(0, 16);
    setRecent(next);
    try { localStorage.setItem(RECENT, JSON.stringify(next)); } catch { /* ignore */ }
    onPick(e);
  };
  const tabs = [...(recent.length ? [{ key: "recent", icon: "🕘", label: "Recent" }] : []), ...EMOJI];
  return (
    <div className="w-80 overflow-hidden rounded-xl border border-card-border bg-surface-container-lowest shadow-card-hover" data-testid="emoji-picker">
      <div className="relative p-2"><Search size={14} className="absolute left-5 top-1/2 -translate-y-1/2 text-on-surface-variant" /><input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search emoji" className="type-body-md h-9 w-full rounded-full border border-card-border bg-surface-container-low pl-9 pr-3 text-on-surface outline-none placeholder:text-on-surface-variant focus:border-primary" /></div>
      {!q && <div className="flex gap-1 border-b border-card-border px-2 pb-1">{tabs.map((c) => <button type="button" key={c.key} title={c.label} onClick={() => setCat(c.key)} className={cn("rounded-md px-2 py-1 text-lg", cat === c.key ? "bg-surface-container" : "opacity-70 hover:opacity-100")}>{c.icon}</button>)}</div>}
      <div className="grid h-52 grid-cols-8 content-start gap-0.5 overflow-y-auto p-2">
        {list.length === 0 ? <p className="col-span-8 py-8 text-center text-sm text-on-surface-variant">No emoji found</p> : list.map((x, i) => <button type="button" key={x.e + i} onClick={() => pick(x.e)} className="rounded-md py-1 text-xl hover:bg-surface-container-low" aria-label={x.k.split(" ")[0] || x.e}>{x.e}</button>)}
      </div>
    </div>
  );
}
