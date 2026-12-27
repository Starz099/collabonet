import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, ArrowUpDown, Lock } from "lucide-react";
import { motion } from "motion/react";
import { useApp } from "../../store.jsx";
import { creatorById } from "../../lib/data.js";
import { brandScope } from "../../lib/scope.js";
import { brandCan, canSeeDeal, creatorCan } from "../../lib/perms.js";
import { dealTotal, nextAction, STAGES, stageOf } from "../../lib/deal.js";
import { inr } from "../../lib/data.js";
import { Avatar, Chip, Empty, PageHeader, Tabs } from "../../components/ui.jsx";
import { StatusDot } from "../../components/bits.jsx";
import { cn } from "../../lib/cn.js";

const SORTS = {
  stage: { label: "Stage", by: (a, b) => stageOf(a) - stageOf(b) },
  name: { label: "Name", by: (a, b) => a.title.localeCompare(b.title) },
  value: { label: "Value", by: (a, b) => dealTotal(b) - dealTotal(a) },
};

export default function Deals() {
  const { state, session } = useApp();
  const nav = useNavigate();
  const [tab, setTab] = useState("all");
  const [sort, setSort] = useState("stage");
  const isBrand = session.persona === "brand";
  const base = isBrand ? "/brand" : "/creator";
  const all = isBrand ? brandScope(state, session).deals : state.deals.filter((d) => canSeeDeal(session, d));
  const groups = { all: all, live: all.filter((d) => ["draft", "negotiating", "signing", "pending_funding"].includes(d.status)), active: all.filter((d) => ["active", "disputed"].includes(d.status)), done: all.filter((d) => ["completed", "closed"].includes(d.status)) };
  const showAmount = isBrand ? brandCan(session.person, "viewPayments") !== "n" : creatorCan(state, session, "contract") === "y";
  // Sorting by value would leak the order of hidden amounts, so it is offered only when amounts show.
  const sortKeys = Object.keys(SORTS).filter((k) => k !== "value" || showAmount);
  const activeSort = sortKeys.includes(sort) ? sort : "stage";
  const list = [...groups[tab]].sort(SORTS[activeSort].by);
  const nextSort = () => setSort(sortKeys[(sortKeys.indexOf(activeSort) + 1) % sortKeys.length]);
  return (
    <>
      <PageHeader title="Deals" sub="One workspace per contract. Chat, contract, deliverables, payments, activity and reviews all live in the deal." />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "all", label: "All", count: groups.all.length }, { key: "live", label: "Contract and funding", count: groups.live.length }, { key: "active", label: "In execution", count: groups.active.length }, { key: "done", label: "Completed", count: groups.done.length }]}>
        <button type="button" onClick={nextSort} className="type-label-md inline-flex h-9 items-center gap-gutter-sm rounded-lg border border-card-border bg-surface-container-lowest px-gutter-md text-on-surface transition-colors hover:bg-surface-container-low">
          <ArrowUpDown size={16} className="text-on-surface-variant" />Sort: {SORTS[activeSort].label}
        </button>
      </Tabs>
      {list.length === 0 ? <Empty title="No deals here" text={isBrand ? "Accept an application or an invite, then open the deal room from the thread." : "Deals start when a brand accepts your application, or you accept an invite."} /> : (
        <div className="@container">
          <div className="grid grid-cols-1 items-start gap-gutter-lg @min-[800px]:grid-cols-2">
            {list.map((d, n) => {
              const cr = creatorById(d.creatorId);
              const na = nextAction(d);
              const stage = stageOf(d);
              return (
                <motion.div key={d.id} className="min-w-0" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1], delay: Math.min(n, 8) * 0.05 }}>
                <div onClick={() => nav(`${base}/deals/${d.id}`)} className="group flex min-w-0 cursor-pointer flex-col justify-between gap-gutter-md rounded-xl border border-card-border bg-surface-container-lowest p-gutter-lg transition-colors duration-200 hover:border-primary">
                  <div className="flex items-start justify-between gap-gutter-sm">
                    <div className="flex min-w-0 items-center gap-gutter-sm">
                      <Avatar name={(isBrand ? cr.name : d.orgName) || d.title} size={40} className={cn("border-transparent", d.status === "disputed" ? "bg-unread-container text-on-unread-container" : "bg-periwinkle-container text-on-periwinkle-container")} />
                      <div className="min-w-0">
                        <p className="type-title-md text-on-surface">{d.title}</p>
                        <p className="type-body-sm mt-0.5 text-balance text-on-surface-variant tabular-nums">{d.number || d.id} · {isBrand ? `${cr.name} · ${d.branch} · owner ${d.ownerName}` : `${d.orgName}, ${d.branch} · contact ${d.ownerName}`}</p>
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-gutter-xs">
                      {showAmount ? <Chip className="tabular-nums">{inr(dealTotal(d))}</Chip> : <Chip><Lock size={12} />Hidden</Chip>}
                      <StatusDot status={d.status} />
                    </div>
                  </div>
                  <div className="flex flex-col gap-gutter-md border-t border-card-border pt-gutter-md">
                    <div className="flex min-w-0 flex-col gap-1">
                      <span className="type-label-md text-on-surface tabular-nums">Stage {stage + 1}/6 · {STAGES[stage]}</span>
                      <span className="type-body-sm text-on-surface-variant">{na.text}</span>
                    </div>
                    <div className="flex items-center justify-between gap-gutter-md">
                      <div role="img" aria-label={`Stage ${stage + 1} of 6`} className="grid flex-1 grid-cols-6 gap-gutter-xs">
                        {STAGES.map((s, i) => (
                          <span key={s} className="group/seg relative flex h-5 items-center">
                            <span className="block w-full origin-center transition-transform duration-150 ease-out group-hover/seg:scale-y-[1.5]">
                              {i <= stage
                                ? <motion.span className="block h-1.5 origin-left rounded-full bg-primary" initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1], delay: 0.25 + Math.min(n, 8) * 0.05 + i * 0.07 }} />
                                : <span className="block h-1.5 rounded-full bg-surface-container" />}
                            </span>
                            <span aria-hidden className="pointer-events-none absolute left-1/2 top-full z-10 -mt-0.5 -translate-x-1/2 whitespace-nowrap rounded-md bg-primary px-2 py-1 text-xs text-on-primary opacity-0 transition-opacity duration-150 group-hover/seg:opacity-100">{`Step ${i + 1}: ${s} · ${i < stage ? "Done" : i === stage ? "In progress" : "Not started"}`}</span>
                          </span>
                        ))}
                      </div>
                      <Link to={`${base}/deals/${d.id}`} onClick={(e) => e.stopPropagation()} className="type-label-md inline-flex h-9 shrink-0 items-center gap-gutter-xs rounded-lg border border-card-border bg-surface-container-low px-gutter-md text-on-surface transition-colors hover:border-primary hover:bg-primary hover:text-on-primary">Open workspace<ArrowRight size={14} className="transition-transform duration-200 group-hover:translate-x-1" /></Link>
                    </div>
                  </div>
                </div>
                </motion.div>
              );
            })}
          </div>
        </div>
      )}
    </>
  );
}
