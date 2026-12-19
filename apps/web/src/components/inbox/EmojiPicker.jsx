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
    <div className="w-80 overflow-hidden rounded-xl border border-[#e9edef] border border-[#e9edef] bg-white shadow-2xl" data-testid="emoji-picker">
      <div className="relative p-2"><Search size={14} className="absolute left-4 top-4.5 text-[#667781]" /><input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search emoji" className="h-8 w-full rounded-lg bg-[#f0f2f5] pl-8 pr-2 text-sm text-[#111b21] outline-none placeholder:text-[#667781]" /></div>
      {!q && <div className="flex gap-1 border-b border-[#e9edef] px-2 pb-1">{tabs.map((c) => <button type="button" key={c.key} title={c.label} onClick={() => setCat(c.key)} className={cn("rounded-md px-2 py-1 text-lg", cat === c.key ? "bg-black/10" : "opacity-70 hover:opacity-100")}>{c.icon}</button>)}</div>}
      <div className="grid h-52 grid-cols-8 content-start gap-0.5 overflow-y-auto p-2">
        {list.length === 0 ? <p className="col-span-8 py-8 text-center text-sm text-[#667781]">No emoji found</p> : list.map((x, i) => <button type="button" key={x.e + i} onClick={() => pick(x.e)} className="rounded-md py-1 text-xl hover:bg-black/5" aria-label={x.k.split(" ")[0] || x.e}>{x.e}</button>)}
      </div>
    </div>
  );
}
