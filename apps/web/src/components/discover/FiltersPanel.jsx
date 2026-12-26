import { useState } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, motion } from "motion/react";
import { ChevronDown, Lock, Plus, X } from "lucide-react";
import { FILTER_BY_ID, GROUPS, advCount, optionsFor } from "../../lib/discover.js";
import { Button } from "../ui.jsx";
import { FilterEditor } from "./FilterControls.jsx";
import { cn } from "../../lib/cn.js";

const Mode = ({ mode, onToggle }) => (
  <button type="button" onClick={onToggle} title="Mandatory removes creators who do not match. Preferred only ranks them higher." className="inline-flex overflow-hidden rounded-md border border-line text-[11px]">
    <span className={cn("px-1.5 py-0.5", mode === "mandatory" ? "bg-ink text-white" : "text-muted")}>Mandatory</span>
    <span className={cn("px-1.5 py-0.5", mode === "preferred" ? "bg-ink text-white" : "text-muted")}>Preferred</span>
  </button>
);

function FilterRow({ entry, filters, setFilter, toggleMode, search }) {
  const { def, locked } = entry;
  const cur = filters.find((f) => f.id === def.id);
  return (
    <div className={cn("py-3", locked && "opacity-70")}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="text-[13px] font-medium">{def.label}</span>
        {cur && <span className="ml-auto"><Mode mode={cur.mode} onToggle={() => toggleMode(def.id)} /></span>}
      </div>
      {locked
        ? <p className="flex items-center gap-1.5 text-xs text-muted"><Lock size={12} />{locked}</p>
        : <FilterEditor def={def} value={cur?.value} onChange={(v) => setFilter(def.id, v)} options={optionsFor(def, search.options)} limits={search.limits} currency={search.currency} advancedLocked={!search.can.advanced} />}
    </div>
  );
}

function AdvGroup({ node, onChange, onRemove, depth, entries, search }) {
  const addable = entries.filter((e) => !e.locked);
  const setItems = (items) => onChange({ ...node, items });
  return (
    <div className={cn("rounded-xl border border-line p-3", depth > 0 && "bg-soft/50")}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <div className="inline-flex overflow-hidden rounded-md border border-line text-xs" role="group" aria-label="Combine with">
          {["AND", "OR"].map((op) => <button key={op} type="button" onClick={() => onChange({ ...node, op })} className={cn("px-2.5 py-1", node.op === op ? "bg-ink text-white" : "bg-white text-muted")}>{op === "AND" ? "All of" : "Any of"}</button>)}
        </div>
        <select aria-label="Add condition" className="h-8 rounded-lg border border-line bg-white px-2 text-xs" value="" onChange={(e) => { if (e.target.value) setItems([...node.items, { id: e.target.value, value: undefined, mode: "mandatory" }]); }}>
          <option value="">Add condition…</option>
          {addable.map((e) => <option key={e.def.id} value={e.def.id}>{e.def.label}</option>)}
        </select>
        {depth < 2 && <button type="button" onClick={() => setItems([...node.items, { op: "OR", items: [] }])} className="inline-flex items-center gap-1 text-xs text-accent"><Plus size={12} />Group</button>}
        {onRemove && <button type="button" onClick={onRemove} className="ml-auto text-faint hover:text-bad" aria-label="Remove group"><X size={14} /></button>}
      </div>
      {node.items.length === 0 && <p className="text-xs text-faint">Empty. Add a condition or a nested group.</p>}
      <div className="space-y-2">
        {node.items.map((it, i) => it.items ? (
          <AdvGroup key={i} node={it} depth={depth + 1} entries={entries} search={search} onChange={(n) => setItems(node.items.map((o, j) => (j === i ? n : o)))} onRemove={() => setItems(node.items.filter((_, j) => j !== i))} />
        ) : (
          <div key={i} className="rounded-lg border border-line bg-white p-2.5">
            <div className="mb-1.5 flex items-center justify-between"><span className="text-xs font-medium">{FILTER_BY_ID[it.id].label}</span><button type="button" onClick={() => setItems(node.items.filter((_, j) => j !== i))} className="text-faint hover:text-bad" aria-label="Remove condition"><X size={13} /></button></div>
            <FilterEditor def={FILTER_BY_ID[it.id]} value={it.value} options={optionsFor(FILTER_BY_ID[it.id], search.options)} limits={search.limits} currency={search.currency} onChange={(v) => setItems(node.items.map((o, j) => (j === i ? { ...o, value: v } : o)))} />
          </div>
        ))}
      </div>
    </div>
  );
}

export default function FiltersPanel({ open, onClose, entries, filters, setFilter, toggleMode, search, count, excludes, setExcludes, adv, setAdv, onClear, platforms }) {
  const [tab, setTab] = useState("filters");
  const [openKeys, setOpenKeys] = useState(["quick"]);
  const groups = [{ key: "quick", label: "Quick filters" }, ...GROUPS];
  const active = (g) => filters.filter((f) => entries.some((e) => e.def.id === f.id && e.def.group === g)).length;
  const toggleKey = (k) => setOpenKeys((o) => (o.includes(k) ? o.filter((x2) => x2 !== k) : [...o, k]));
  const hasPlatform = platforms.length > 0;

  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 flex justify-end bg-black/30" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
          <motion.aside role="dialog" aria-label="All filters" initial={{ x: 40, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 40, opacity: 0 }} transition={{ duration: 0.2 }}
            className="flex h-full w-full flex-col bg-white shadow-xl sm:max-w-lg" onMouseDown={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
              <div><h2 className="text-[15px] font-semibold">All filters</h2><p className="text-xs text-muted">OR inside a filter, AND across filters. Filters only use data your role may see, and run on every creator, not only the ones on screen.</p></div>
              <button onClick={onClose} className="rounded-md p-1 text-muted hover:bg-soft" aria-label="Close"><X size={16} /></button>
            </div>
            <div className="flex gap-1 border-b border-line px-4">
              {[["filters", "Filters"], ["advanced", `Advanced${advCount(adv) ? ` (${advCount(adv)})` : ""}`]].map(([k, l]) => (
                <button key={k} onClick={() => setTab(k)} className={cn("-mb-px border-b-2 px-3 py-2 text-sm", tab === k ? "border-ink font-medium" : "border-transparent text-muted hover:text-ink")}>{l}</button>
              ))}
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-5 py-3">
              {tab === "filters" ? (
                <>
                  {groups.map((g) => {
                    const list = entries.filter((e) => e.def.group === g.key);
                    if (!list.length) return null;
                    const isOpen = openKeys.includes(g.key);
                    const n = active(g.key);
                    return (
                      <section key={g.key} className="border-b border-line last:border-0">
                        <button type="button" onClick={() => toggleKey(g.key)} aria-expanded={isOpen} className="flex w-full items-center gap-2 py-3 text-left text-sm font-medium">
                          {g.label}{n > 0 && <span className="rounded-full bg-accent px-1.5 text-[11px] text-white">{n}</span>}
                          <ChevronDown size={14} className={cn("ml-auto text-faint transition-transform", isOpen && "rotate-180")} />
                        </button>
                        {isOpen && (
                          <div className="divide-y divide-line pb-2">
                            {list.map((e) => <FilterRow key={e.def.id} entry={e} filters={filters} setFilter={setFilter} toggleMode={toggleMode} search={search} />)}
                            {g.key === "channels" && !hasPlatform && <p className="py-3 text-xs text-faint">Pick a platform to judge engagement, views and audience size on that platform alone.</p>}
                          </div>
                        )}
                      </section>
                    );
                  })}
                  {search.can.advanced && (search.options.exclude || []).length > 0 && (
                    <section className="py-3">
                      <p className="mb-2 text-sm font-medium">Exclude</p>
                      <div className="space-y-1.5">
                        {search.options.exclude.map((e) => (
                          <label key={e.value} className="flex items-center gap-2 text-[13px]"><input type="checkbox" className="size-4 accent-[#0f6b5c]" checked={excludes.includes(e.value)} onChange={() => setExcludes((cur) => (cur.includes(e.value) ? cur.filter((i) => i !== e.value) : [...cur, e.value]))} />{e.label}</label>
                        ))}
                      </div>
                    </section>
                  )}
                  <p className="pb-3 text-[11px] text-faint">Not filterable by design: a creator's age, gender, religion, caste, ethnicity, disability, health or marital status, private rate floors, and dispute history. Audience breakdowns are allowed and labeled as audience data.</p>
                </>
              ) : (
                <div className="space-y-3 py-1">
                  <p className="text-xs text-muted">Build a nested rule, for example "Hindi AND (Instagram OR YouTube) AND (Mumbai OR Delhi)". Conditions here work on top of your chips.</p>
                  {search.can.advanced
                    ? <AdvGroup node={adv} depth={0} entries={entries} search={search} onChange={setAdv} />
                    : <p className="flex items-center gap-1.5 text-xs text-muted"><Lock size={12} />Advanced rules need advanced search permission.</p>}
                  {advCount(adv) > 0 && <Button size="sm" variant="ghost" onClick={() => setAdv({ op: "AND", items: [] })}>Clear advanced rule</Button>}
                </div>
              )}
            </div>
            <div className="flex items-center justify-between gap-2 border-t border-line bg-bg px-5 py-3">
              <Button variant="ghost" size="sm" onClick={onClear}>Clear all</Button>
              <Button onClick={onClose}>Show {count} result{count === 1 ? "" : "s"}</Button>
            </div>
          </motion.aside>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}
