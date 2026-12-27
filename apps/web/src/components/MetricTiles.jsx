// The dashboard number tiles shared by every role's home. A tile is plain data, so a new role or metric only supplies a
// tile list and never touches this file:
//   { key, label, icon, value, live, sub, to, load, all, empty }
// - value: the number (or a node). Tiles with `countFromLoad` take it from the loaded rows instead.
// - load:  async () => rows of { id, title, meta[], note, chip, to }. When present the tile is a button that opens a
//          dialog listing the rows; otherwise a tile with `to` links there, and a tile with neither is static.
// - all:   the "Open full list" link in the dialog (defaults to `to`).
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Tag, Plus } from "lucide-react";
import { Chip, Modal, Tile } from "./ui.jsx";
import { Reveal } from "./PageLayout.jsx";
import { NumberTicker } from "./magicui/number-ticker.jsx";
import { ErrorState, Skeleton } from "../features/team/common.jsx";
import { safeLink } from "../features/company/api.js";

const TILE_CLASS = "flex h-full flex-col p-gutter-md [&>p:first-of-type]:mt-auto [&>p:first-of-type]:pt-gutter-md";
const BUTTON_CLASS = "block h-full w-full rounded-xl text-left outline-none focus-visible:ring-2 focus-visible:ring-primary";

export default function MetricTiles({ tiles = [], home = "/", testId, scope }) {
  const [counts, setCounts] = useState({});
  const [open, setOpen] = useState(null);
  const [view, setView] = useState({ rows: null, loading: false, error: null });
  const byKey = Object.fromEntries(tiles.map((t) => [t.key, t]));
  const loadKey = tiles.map((t) => `${t.key}:${t.countFromLoad ? 1 : 0}`).join("|");

  // Counts for tiles that derive them from their list. A refusal keeps the tile's own value.
  useEffect(() => {
    let live = true;
    tiles.filter((t) => t.load && t.countFromLoad).forEach((t) => {
      t.load().then((rows) => { if (live) setCounts((c) => ({ ...c, [t.key]: rows.length })); }).catch(() => {});
    });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadKey, scope]);

  const show = async (key) => {
    setOpen(key);
    setView({ rows: null, loading: true, error: null });
    try {
      const rows = await byKey[key].load();
      setCounts((c) => ({ ...c, [key]: rows.length }));
      setView({ rows, loading: false, error: null });
    } catch (error) { setView({ rows: null, loading: false, error }); }
  };

  const tile = open ? byKey[open] : null;
  const fullList = tile && safeLink(tile.all || tile.to);

  return (
    <>
      <div className="@container">
        <div className="grid grid-cols-2 items-stretch gap-gutter-md @min-[520px]:grid-cols-4" data-testid={testId}>
          {tiles.map((t, i) => {
            const raw = counts[t.key] ?? t.value ?? 0;
            const live = t.live ?? (typeof raw === "number" && raw > 0 && Boolean(t.waiting));
            const value = typeof raw === "number" ? <NumberTicker value={raw} /> : raw;
            const body = (
              <Tile icon={t.icon || Tag} live={live} badge={live ? <Plus size={14} /> : "â€“"} value={value} label={t.label} sub={t.sub} className={TILE_CLASS} />
            );
            let node;
            if (t.load) {
              node = (
                <button type="button" onClick={() => show(t.key)} aria-haspopup="dialog" className={BUTTON_CLASS}
                  aria-label={`${t.label}: ${typeof raw === "number" ? raw : ""}. Show details`.replace(": .", ".")}>{body}</button>
              );
            } else if (t.to && safeLink(t.to)) {
              node = <Link to={safeLink(t.to)} className={BUTTON_CLASS}>{body}</Link>;
            } else node = <div className="h-full">{body}</div>;
            return <Reveal key={t.key} delay={i * 0.05} grow>{node}</Reveal>;
          })}
        </div>
      </div>

      <Modal open={Boolean(tile)} onClose={() => setOpen(null)} wide title={tile ? `${tile.label}${view.rows ? ` (${view.rows.length})` : ""}` : ""}
        footer={fullList && <Link to={fullList} onClick={() => setOpen(null)} className="type-label-lg rounded-full bg-accent-lime px-4 py-2 text-on-accent-lime">Open full list</Link>}>
        {view.loading && <Skeleton rows={3} />}
        {view.error && <ErrorState what={tile?.label.toLowerCase()} error={view.error} onRetry={() => show(open)} />}
        {view.rows && view.rows.length === 0 && <p className="type-body-md text-on-surface-variant">{tile?.empty || "Nothing here right now."}</p>}
        {view.rows && view.rows.length > 0 && (
          <ul className="divide-y divide-card-border">
            {view.rows.map((r) => {
              const to = safeLink(r.to) || fullList || home;
              return (
                <li key={r.id}>
                  <Link to={to} onClick={() => setOpen(null)} className="flex items-start justify-between gap-gutter-md py-gutter-md hover:bg-surface-container-low">
                    <span className="min-w-0">
                      <span className="type-title-md block truncate text-on-surface">{r.title}</span>
                      {r.meta?.filter(Boolean).length > 0 && <span className="type-body-sm block text-on-surface-variant">{r.meta.filter(Boolean).join(" Â· ")}</span>}
                      {r.note && <span className="type-body-sm mt-1 line-clamp-2 block text-on-surface-variant">{r.note}</span>}
                    </span>
                    {r.chip && <Chip tone="muted" className="shrink-0 capitalize">{r.chip}</Chip>}
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </Modal>
    </>
  );
}
