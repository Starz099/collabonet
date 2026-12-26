import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { inr } from "../../lib/data.js";
import { MIN_DEALS, fmtK, profileOf, shortDate, stateLabel, totalFollowers } from "../../lib/discover.js";
import { fmtLong } from "../../lib/outreach.js";
import { Avatar } from "../ui.jsx";
import { NotShared, Src } from "./parts.jsx";

const Cell = ({ children, src, at }) => <div>{children}<div><Src src={src} at={at} /></div></div>;
const na = <NotShared />;

// Side by side, same metrics, rates only where shared. Source and freshness on every cell.
// Generic use (creator Find Work): pass `title`, `columns` [{ id, name, sub }] and `rows` [{ label, cells }]. On phones
// the columns snap, one per screen, so you swipe between them.
export default function CompareModal({ creators, x, chipOf, canRates, onClose, title, columns, rows: given, note }) {
  if (columns && given) return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/30 sm:items-center sm:p-4" onMouseDown={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} className="max-h-[92vh] w-full max-w-4xl overflow-auto rounded-t-2xl border border-line bg-white shadow-xl sm:rounded-2xl" onMouseDown={(e) => e.stopPropagation()}>
        <div className="sticky top-0 z-10 flex items-center justify-between border-b border-line bg-white px-5 py-3.5"><h2 className="text-[15px] font-semibold">{title}</h2><button onClick={onClose} className="rounded-md p-1 text-muted hover:bg-soft" aria-label="Close"><X size={16} /></button></div>
        <div className="fw-snap flex overflow-x-auto sm:grid sm:overflow-visible" style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}>
          {columns.map((c, ci) => (
            <section key={c.id} aria-label={c.name} className="w-full shrink-0 border-line px-4 py-3 sm:w-auto sm:border-l sm:first:border-l-0">
              <h3 className="text-sm font-semibold">{c.name}</h3>{c.sub && <p className="text-xs text-muted">{c.sub}</p>}
              <dl className="mt-3 divide-y divide-line">
                {given.map((r) => <div key={r.label} className="py-2"><dt className="text-[11px] font-medium uppercase tracking-wide text-faint">{r.label}</dt><dd className="mt-0.5 text-[13px]">{r.cells[ci]}</dd></div>)}
              </dl>
              <p className="mt-2 text-center text-[11px] text-faint sm:hidden">{ci + 1} of {columns.length}. Swipe to compare.</p>
            </section>
          ))}
        </div>
        {note && <p className="border-t border-line px-5 py-3 text-xs text-faint">{note}</p>}
      </div>
    </div>,
    document.body,
  );
  if (!creators.length) return null;
  const rows = [
    ["Followers", (c, p) => <Cell src="C" at={p.sync}>{fmtK(totalFollowers(c, x.platforms))}<span className="text-xs text-muted"> {x.platforms.length ? x.platforms.join(", ") : "all platforms"}</span></Cell>],
    ["Engagement rate", (c, p) => { const v = (x.platforms.length ? x.platforms : c.platforms.map((i) => i[0])).map((n) => p.metrics?.[n]).filter(Boolean); return <Cell src="C" at={v[0]?.at}>{v.length ? `${(v.reduce((s, m) => s + m.er, 0) / v.length).toFixed(1)}%` : na}</Cell>; }],
    ["Average views", (c, p) => { const v = (x.platforms.length ? x.platforms : c.platforms.map((i) => i[0])).map((n) => p.metrics?.[n]).filter(Boolean); return <Cell src="C" at={v[0]?.at}>{v.length ? fmtK(Math.round(v.reduce((s, m) => s + m.views, 0) / v.length)) : na}</Cell>; }],
    ["Growth, 90 days", (c, p) => { const v = Object.values(p.metrics || {}); return <Cell src="C" at={v[0]?.at}>{v.length ? `${(v.reduce((s, m) => s + m.growth, 0) / v.length).toFixed(1)}%` : na}</Cell>; }],
    ["Top audience location", (c, p) => { const g = p.aud && Object.entries(p.aud.geo).sort((a, b) => b[1] - a[1])[0]; return <Cell src="C" at={p.aud?.at}>{g ? `${g[1]}% ${g[0]}` : na}</Cell>; }],
    ["Audience authenticity", (c, p) => <Cell src="E" at={p.aud?.at}>{p.aud?.auth ? `${p.aud.auth[0]}–${p.aud.auth[1]}%` : na}</Cell>],
    ["Collaborations", (c, p) => <Cell src="S">{p.collabs ? p.collabs.completed : na}</Cell>],
    ["On-time delivery", (c, p) => <Cell src="S">{p.collabs?.completed >= MIN_DEALS && p.rel ? `${p.rel.onTime}%` : <NotShared>Not enough history</NotShared>}</Cell>],
    ["Availability", (c, p) => <Cell src="D" at={p.sync}>{p.avail ? `${p.avail.status}, from ${shortDate(p.avail.from)}` : na}</Cell>],
    ["Starting-from rate", (c, p) => <Cell src="D" at={p.sync}>{!canRates ? <span className="text-faint">Needs permission</span> : p.band ? Object.entries(p.band).map(([k, v]) => <div key={k}>{k} from {inr(v)}</div>) : <NotShared>Rate not shared</NotShared>}</Cell>],
    ["Category restriction", (c, p) => <Cell src="D" at={p.sync}>{p.exclusivity ? <span className="text-warn">{p.exclusivity}</span> : "None declared"}</Cell>],
    ["Relationship", (c) => { const ch = chipOf(c.id); return <Cell src="S">{stateLabel(ch.kind)}{ch.cooldownUntil && <div className="text-xs text-muted">until {fmtLong(ch.cooldownUntil)}</div>}</Cell>; }],
  ];
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4" onMouseDown={onClose}>
      <div role="dialog" aria-label="Compare creators" className="max-h-[90vh] w-full max-w-5xl overflow-auto rounded-2xl border border-line bg-white shadow-xl" onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-line px-5 py-3.5"><h2 className="text-[15px] font-semibold">Compare {creators.length} creators</h2><button onClick={onClose} className="rounded-md p-1 text-muted hover:bg-soft" aria-label="Close"><X size={16} /></button></div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] border-collapse text-left">
            <thead>
              <tr className="border-b border-line">
                <th className="w-40 px-3 py-3" />
                {creators.map((c) => <th key={c.id} className="px-3 py-3 text-left"><div className="flex items-center gap-2"><Avatar name={c.name} size={28} /><div><p className="text-sm font-medium">{c.name}</p><p className="text-xs font-normal text-muted">{c.city}</p></div></div></th>)}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map(([label, fn]) => (
                <tr key={label}><th scope="row" className="px-3 py-2 align-top text-xs font-medium text-muted">{label}</th>{creators.map((c) => <td key={c.id} className="px-3 py-2 align-top text-[13px]">{fn(c, profileOf(c.id))}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="border-t border-line px-5 py-3 text-xs text-faint">Unlike metrics are not combined. Rates show only where the creator shared them and your role may see them.</p>
      </div>
    </div>,
    document.body,
  );
}
