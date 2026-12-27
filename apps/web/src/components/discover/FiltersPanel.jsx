import { useState } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, motion } from "motion/react";
import { ChevronDown, Copy, Lock, Plus, X } from "lucide-react";
import { FILTER_BY_ID, GROUPS, advCount, optionsFor } from "../../lib/discover.js";
import { Button, Select } from "../ui.jsx";
import { FilterEditor } from "./FilterControls.jsx";
import { cn } from "../../lib/cn.js";

// The company Discover catalogue. Other searches (creator Find Work) pass their own `catalog` with the same shape.
const DISCOVER = {
  byId: FILTER_BY_ID, groups: [{ key: "quick", label: "Quick filters" }, ...GROUPS], advCount, optionsFor,
  title: "All filters",
  help: "OR inside a filter, AND across filters. Filters only use data your role may see, and run on every creator, not only the ones on screen.",
  modes: { mandatory: "Mandatory", preferred: "Preferred", tip: "Mandatory removes creators who do not match. Preferred only ranks them higher." },
  advancedHelp: 'Build a nested rule, for example "Hindi AND (Instagram OR YouTube) AND (Mumbai OR Delhi)". Conditions here work on top of your chips.',
  footnote: "Not filterable by design: a creator's age, gender, religion, caste, ethnicity, disability, health or marital status, private rate floors, and dispute history. Audience breakdowns are allowed and labeled as audience data.",
  show: (n) => `Show ${n} result${n === 1 ? "" : "s"}`,
  maxDepth: 2,
};

const Mode = ({ mode, onToggle, labels }) => (
  <button type="button" onClick={onToggle} title={labels.tip} aria-label={`${labels.mandatory} or ${labels.preferred}: ${mode === "mandatory" ? labels.mandatory : labels.preferred}`} className="inline-flex overflow-hidden rounded-md border border-line text-[11px]">
    <span className={cn("px-1.5 py-0.5", mode === "mandatory" ? "bg-ink text-white" : "text-muted")}>{labels.mandatory}</span>
    <span className={cn("px-1.5 py-0.5", mode === "preferred" ? "bg-ink text-white" : "text-muted")}>{labels.preferred}</span>
  </button>
);

const clone = (x) => JSON.parse(JSON.stringify(x));
const NotToggle = ({ on, onClick, label }) => (
  <button type="button" aria-pressed={on} onClick={onClick} title={on ? "Exclusion on. Tap to include again." : "Exclude this condition."}
    className={cn("rounded-md border px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide", on ? "border-bad/40 bg-bad/10 text-bad" : "border-line text-faint hover:text-ink")}>{label}</button>
);

// The condition picker: flat by default (Discover), grouped by the catalogue's sections for Find Work.
function ConditionPicker({ addable, catalog, onPick }) {
  const option = (e) => <option key={e.def.id} value={e.def.id}>{e.def.label}</option>;
  const groups = catalog.groupConditions
    ? catalog.groups.map((g) => ({ ...g, items: addable.filter((e) => e.def.group === g.key) })).filter((g) => g.items.length)
    : [];
  const grouped = new Set(groups.flatMap((g) => g.items.map((e) => e.def.id)));
  const other = addable.filter((e) => !grouped.has(e.def.id));
  return (
    <Select aria-label="Add condition" className="h-8 max-w-44 rounded-lg border border-line bg-white px-2 text-xs" value="" onChange={(e) => { if (e.target.value) onPick(e.target.value); }}>
      <option value="">Add condition…</option>
      {catalog.groupConditions
        ? <>{groups.map((g) => <optgroup key={g.key} label={g.label}>{g.items.map(option)}</optgroup>)}{other.length > 0 && <optgroup label="Other">{other.map(option)}</optgroup>}</>
        : addable.map(option)}
    </Select>
  );
}

function FilterRow({ entry, filters, setFilter, toggleMode, search, catalog }) {
  const { def, locked } = entry;
  const cur = filters.find((f) => f.id === def.id);
  return (
    <div className={cn("py-3", locked && "opacity-70")}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="text-[13px] font-medium">{def.label}</span>
        {entry.count != null && <span className="text-[11px] text-faint">{entry.count}</span>}
        {cur && <span className="ml-auto"><Mode mode={cur.mode} onToggle={() => toggleMode(def.id)} labels={catalog.modes} /></span>}
      </div>
      {locked
        ? <p className="flex items-center gap-1.5 text-xs text-muted"><Lock size={12} />{locked}</p>
        : <FilterEditor def={def} value={cur?.value} onChange={(v) => setFilter(def.id, v)} options={catalog.optionsFor(def, search.options)} limits={search.limits} currency={search.currency} advancedLocked={!search.can.advanced} />}
    </div>
  );
}

function AdvGroup({ node, onChange, onRemove, onDuplicate, depth, entries, search, catalog }) {
  const addable = entries.filter((e) => !e.locked);
  const setItems = (items) => onChange({ ...node, items });
  const duplicate = (i) => setItems([...node.items.slice(0, i + 1), clone(node.items[i]), ...node.items.slice(i + 1)]);
  const add = (id) => {
    // A yes/no filter is complete as soon as it is added, so it works immediately instead of vanishing.
    const value = catalog.byId[id]?.kind === "toggle" ? true : undefined;
    setItems([...node.items, { id, value, mode: "mandatory" }]);
  };
  return (
    <div className={cn("rounded-xl border p-3", node.negate ? "border-bad/30 bg-bad/5" : "border-line", depth > 0 && !node.negate && "bg-soft/50")}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <div className="inline-flex overflow-hidden rounded-md border border-line text-xs" role="group" aria-label="Combine with">
          {["AND", "OR"].map((op) => <button key={op} type="button" aria-pressed={node.op === op} onClick={() => onChange({ ...node, op })} className={cn("px-2.5 py-1", node.op === op ? "bg-ink text-white" : "bg-white text-muted")}>{op === "AND" ? "All of" : "Any of"}</button>)}
        </div>
        {catalog.advancedTools && <NotToggle on={!!node.negate} onClick={() => onChange({ ...node, negate: !node.negate })} label="Not" />}
        <ConditionPicker addable={addable} catalog={catalog} onPick={add} />
        {depth < catalog.maxDepth && <button type="button" onClick={() => setItems([...node.items, { op: "OR", items: [] }])} className="inline-flex items-center gap-1 text-xs text-accent"><Plus size={12} />Group</button>}
        <span className="ml-auto flex items-center gap-1">
          {catalog.advancedTools && onDuplicate && <button type="button" onClick={onDuplicate} className="text-faint hover:text-ink" aria-label="Duplicate group"><Copy size={13} /></button>}
          {onRemove && <button type="button" onClick={onRemove} className="text-faint hover:text-bad" aria-label="Remove group"><X size={14} /></button>}
        </span>
      </div>
      {node.items.length === 0 && <p className="text-xs text-faint">Empty. Add a condition or a nested group.</p>}
      <div className="space-y-2">
        {node.items.map((it, i) => it.items ? (
          <AdvGroup key={i} node={it} depth={depth + 1} entries={entries} search={search} catalog={catalog} onDuplicate={() => duplicate(i)}
            onChange={(n) => setItems(node.items.map((o, j) => (j === i ? n : o)))} onRemove={() => setItems(node.items.filter((_, j) => j !== i))} />
        ) : (
          <div key={i} className={cn("rounded-lg border bg-white p-2.5", it.negate ? "border-bad/30" : "border-line")}>
            <div className="mb-1.5 flex items-center gap-1.5">
              {it.negate && <span className="text-[10px] font-bold uppercase text-bad">not</span>}
              <span className="min-w-0 flex-1 text-xs font-medium">{catalog.byId[it.id].label}</span>
              {catalog.advancedTools && <NotToggle on={!!it.negate} onClick={() => setItems(node.items.map((o, j) => (j === i ? { ...o, negate: !o.negate } : o)))} label="Not" />}
              {catalog.advancedTools && <button type="button" onClick={() => duplicate(i)} className="text-faint hover:text-ink" aria-label={`Duplicate ${catalog.byId[it.id].label}`}><Copy size={13} /></button>}
              <button type="button" onClick={() => setItems(node.items.filter((_, j) => j !== i))} className="text-faint hover:text-bad" aria-label="Remove condition"><X size={13} /></button>
            </div>
            <FilterEditor def={catalog.byId[it.id]} value={it.value} options={catalog.optionsFor(catalog.byId[it.id], search.options)} limits={search.limits} currency={search.currency} onChange={(v) => setItems(node.items.map((o, j) => (j === i ? { ...o, value: v } : o)))} />
          </div>
        ))}
      </div>
    </div>
  );
}

export default function FiltersPanel({ open, onClose, entries, filters, setFilter, toggleMode, search, count, excludes = [], setExcludes, adv, setAdv, onClear, platforms = [], catalog = DISCOVER, pending = false }) {
  const [tab, setTab] = useState("filters");
  const [openKeys, setOpenKeys] = useState([catalog.groups[0]?.key || "quick"]);
  const groups = catalog.groups;
  const active = (g) => filters.filter((f) => entries.some((e) => e.def.id === f.id && e.def.group === g)).length;
  const toggleKey = (k) => setOpenKeys((o) => (o.includes(k) ? o.filter((x2) => x2 !== k) : [...o, k]));
  const hasPlatform = platforms.length > 0;
  const nAdv = catalog.advCount(adv);

  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 flex justify-end bg-black/30" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.18, ease: "easeOut" }} onMouseDown={onClose}>
          <motion.aside role="dialog" aria-modal="true" aria-label={catalog.title} initial={{ x: 40, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 40, opacity: 0 }} transition={{ duration: 0.2, ease: "easeOut" }}
            className="flex h-full w-full flex-col bg-white shadow-xl sm:max-w-lg" onMouseDown={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
              <div><h2 className="text-[15px] font-semibold">{catalog.title}</h2><p className="text-xs text-muted">{catalog.help}</p></div>
              <button onClick={onClose} className="rounded-md p-1 text-muted hover:bg-soft" aria-label="Close"><X size={16} /></button>
            </div>
            <div className="flex gap-1 border-b border-line px-4" role="tablist">
              {[["filters", "Filters"], ["advanced", `Advanced${nAdv ? ` (${nAdv})` : ""}`]].map(([k, l]) => (
                <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cn("-mb-px border-b-2 px-3 py-2 text-sm", tab === k ? "border-ink font-medium" : "border-transparent text-muted hover:text-ink")}>{l}</button>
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
                            {list.map((e) => <FilterRow key={e.def.id} entry={e} filters={filters} setFilter={setFilter} toggleMode={toggleMode} search={search} catalog={catalog} />)}
                            {g.key === "channels" && !hasPlatform && <p className="py-3 text-xs text-faint">Pick a platform to judge engagement, views and audience size on that platform alone.</p>}
                          </div>
                        )}
                      </section>
                    );
                  })}
                  {search.can.advanced && (search.options.exclude || []).length > 0 && setExcludes && (
                    <section className="py-3">
                      <p className="mb-2 text-sm font-medium">Exclude</p>
                      <div className="space-y-1.5">
                        {search.options.exclude.map((e) => (
                          <label key={e.value} className="flex items-center gap-2 text-[13px]"><input type="checkbox" className="size-4 accent-ink" checked={excludes.includes(e.value)} onChange={() => setExcludes((cur) => (cur.includes(e.value) ? cur.filter((i) => i !== e.value) : [...cur, e.value]))} />{e.label}</label>
                        ))}
                      </div>
                    </section>
                  )}
                  {catalog.footnote && <p className="pb-3 text-[11px] text-faint">{catalog.footnote}</p>}
                </>
              ) : (
                <div className="space-y-3 py-1">
                  <p className="text-xs text-muted">{catalog.advancedHelp}</p>
                  {catalog.sentence && <p className="rounded-lg bg-accent-soft px-3 py-2 text-[13px] text-accent" aria-live="polite">{catalog.sentence(adv) || "Add a condition below to build a rule."}</p>}
                  {catalog.templates?.length > 0 && (
                    <div className="rounded-xl border border-line bg-soft/50 p-3">
                      <p className="mb-2 text-xs font-medium">Start from</p>
                      <div className="flex flex-wrap gap-1.5">
                        {catalog.templates.map((t) => <button key={t.label} type="button" onClick={() => setAdv(clone(t.rule))} className="press rounded-full border border-line bg-white px-3 py-1 text-xs hover:border-accent hover:text-accent">{t.label}</button>)}
                      </div>
                    </div>
                  )}
                  {search.can.advanced
                    ? <AdvGroup node={adv} depth={0} entries={entries} search={search} catalog={catalog} onChange={setAdv} />
                    : <p className="flex items-center gap-1.5 text-xs text-muted"><Lock size={12} />Advanced rules need advanced search permission.</p>}
                  {nAdv > 0 && <Button size="sm" variant="ghost" onClick={() => setAdv({ op: "AND", items: [] })}>Clear advanced rule</Button>}
                </div>
              )}
            </div>
            <div className="sticky bottom-0 flex items-center justify-between gap-2 border-t border-line bg-bg px-5 py-3">
              <Button variant="ghost" size="sm" onClick={onClear}>Clear all</Button>
              <Button onClick={onClose} aria-live="polite" className={cn(pending && "opacity-80")}>{catalog.show(count)}</Button>
            </div>
          </motion.aside>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}
