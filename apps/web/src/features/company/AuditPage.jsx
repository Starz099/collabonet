import { Fragment, useCallback, useEffect, useState } from "react";
import { Download, Search } from "lucide-react";
import { useApp } from "../../store.jsx";
import { audit, download } from "./api.js";
import { stepUp } from "../account/step-up.js";
import { Button, Card, Chip, Empty, Input, PageHeader, Select } from "../../components/ui.jsx";
import { ShellHeading, ShellTitle } from "../../components/ShellTitle.jsx";
import { ErrorState, Skeleton, TABLE, useResource } from "../team/common.jsx";

const BLANK = { category: "", action: "", actor_id: "", entity_type: "", q: "", date_from: "", date_to: "" };
const TONE = { activity: "muted", money: "info", security: "accent" };
const when = (iso) => new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });

// Audit log with filters and export (flow v3, 10.17). The server limits rows to the categories and branches the
// person's keys allow; export needs its own key and a fresh verification.
export default function AuditPage() {
  const { session } = useApp();
  const orgId = session.orgId;
  const filterRes = useResource(() => audit.filters(orgId), [orgId]);
  const [filters, setFilters] = useState(BLANK);
  const [rows, setRows] = useState({ items: [], next: null, loading: true, error: null });
  const [open, setOpen] = useState(null);
  const [exporting, setExporting] = useState(false);
  const [message, setMessage] = useState(null);

  const load = useCallback(async (offset = 0) => {
    setRows((r) => ({ ...r, loading: true, error: null }));
    try {
      const r = await audit.list(orgId, { ...filters, offset });
      setRows((s) => ({ items: offset ? [...s.items, ...r.entries] : r.entries, next: r.next_offset, loading: false, error: null }));
    } catch (error) {
      setRows((s) => ({ ...s, loading: false, error }));
    }
  }, [orgId, filters]);
  useEffect(() => { load(0); }, [load]);

  const set = (key) => (e) => setFilters((f) => ({ ...f, [key]: e.target.value }));
  const f = filterRes.data;

  const doExport = async () => {
    setExporting(true);
    setMessage(null);
    try {
      const proof = await stepUp("export_data", "organization", orgId);
      const body = Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
      const r = await audit.export(orgId, { ...body, step_up_event_id: proof });
      download(r.filename, r.content, r.content_type);
      setMessage({ ok: true, text: `Exported ${r.row_count} rows${r.truncated ? " (the export limit was reached)" : ""}. This export is logged.` });
      load(0);
    } catch (error) {
      setMessage({ ok: false, text: error.message });
    } finally {
      setExporting(false);
    }
  };

  if (filterRes.loading && !f) return <><PageHeader title="Audit log" /><Skeleton /></>;
  if (filterRes.error) return <><PageHeader title="Audit log" /><ErrorState what="the audit log" error={filterRes.error} onRetry={filterRes.retry} /></>;

  return (
    <>
      {/* Export sits at the right of the shell's top row, next to the branch chip. */}
      <ShellTitle>
        <ShellHeading>Audit log</ShellHeading>
        {f.can_export && <Button variant="secondary" className="type-label-md ml-auto" onClick={doExport} disabled={exporting}><Download size={15} />{exporting ? "Exporting…" : "Export CSV"}</Button>}
      </ShellTitle>
      {message && <p role="status" className={`type-body-md mb-gutter-md ${message.ok ? "text-ok" : "text-bad"}`}>{message.text}</p>}
      <div className="@container mb-gutter-lg">
        <Card className="space-y-gutter-md p-gutter-lg">
          <div className="grid gap-gutter-sm @min-[520px]:grid-cols-2 @min-[820px]:grid-cols-4">
            <label className="relative block"><Search size={16} className="absolute top-3 left-3.5 text-on-surface-variant" /><Input aria-label="Search" className="pl-10" placeholder="Search action or person" value={filters.q} onChange={set("q")} /></label>
            <Select aria-label="Category" value={filters.category} onChange={set("category")}>
              <option value="">All categories</option>
              {f.categories.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
            </Select>
            <Select aria-label="Action" value={filters.action} onChange={set("action")}>
              <option value="">Any action</option>
              {f.actions.map((a) => <option key={a} value={a}>{a}</option>)}
            </Select>
            <Select aria-label="Person" value={filters.actor_id} onChange={set("actor_id")}>
              <option value="">Anyone</option>
              {f.actors.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </Select>
          </div>
          <div className="flex flex-wrap items-center gap-gutter-md">
            <Select aria-label="Record type" className="w-auto min-w-32" value={filters.entity_type} onChange={set("entity_type")}>
              <option value="">Any record</option>
              {f.entity_types.map((t) => <option key={t} value={t}>{t.replaceAll("_", " ")}</option>)}
            </Select>
            <label className="type-label-md flex items-center gap-gutter-sm text-on-surface-variant">From<Input type="date" className="w-40" value={filters.date_from} onChange={set("date_from")} /></label>
            <label className="type-label-md flex items-center gap-gutter-sm text-on-surface-variant">To<Input type="date" className="w-40" value={filters.date_to} onChange={set("date_to")} /></label>
            <Button variant="ghost" className="type-label-md ml-auto" onClick={() => setFilters(BLANK)}>Clear filters</Button>
          </div>
        </Card>
      </div>
      {rows.error ? <ErrorState what="audit entries" error={rows.error} onRetry={() => load(0)} />
        : rows.loading && !rows.items.length ? <Skeleton />
          : !rows.items.length ? <Empty title="No entries" text="Nothing matches these filters." />
            : (
              <Card className="overflow-x-auto">
                <table className="type-body-md w-full">
                  <thead><tr className={TABLE.head}>
                    <th className={TABLE.th}>When</th><th className={TABLE.th}>Person</th>
                    <th className={TABLE.th}>Action</th><th className={TABLE.th}>Category</th><th className={TABLE.th} />
                  </tr></thead>
                  <tbody className={TABLE.body}>
                    {rows.items.map((e) => (
                      <Fragment key={e.id}>
                        <tr>
                          <td className={`${TABLE.td} whitespace-nowrap text-on-surface-variant`}>{when(e.occurred_at)}</td>
                          <td className={`${TABLE.td} type-title-md`}>{e.actor_name || "System"}{e.actor_capacity === "manager_on_behalf" && <span className="type-body-sm font-normal text-on-surface-variant"> (manager)</span>}</td>
                          <td className={`${TABLE.td} font-mono text-[13px]`}>{e.action}</td>
                          <td className={TABLE.td}><Chip tone={TONE[e.category] || "muted"}>{f.categories.find((c) => c.key === e.category)?.label || e.category}</Chip></td>
                          <td className={`${TABLE.td} text-right`}><Button size="sm" variant="ghost" aria-expanded={open === e.id} onClick={() => setOpen(open === e.id ? null : e.id)}>Details</Button></td>
                        </tr>
                        {open === e.id && (
                          <tr><td colSpan={5} className="type-body-sm bg-surface-container-low px-gutter-lg py-gutter-md">
                            <p className="mb-1 text-on-surface-variant">{e.entity_type.replaceAll("_", " ")} {e.entity_id || ""}</p>
                            <pre className="whitespace-pre-wrap break-words">{JSON.stringify(e.metadata || {}, null, 2)}</pre>
                          </td></tr>
                        )}
                      </Fragment>
                    ))}
                  </tbody>
                </table>
                {rows.next != null && <div className="border-t border-card-border p-gutter-md text-center"><Button variant="secondary" size="sm" disabled={rows.loading} onClick={() => load(rows.next)}>Show older entries</Button></div>}
              </Card>
            )}
      <p className="type-body-sm mt-gutter-lg text-on-surface-variant">Who did what, and when. Entries are append-only. You see the categories and branches your role allows.</p>
    </>
  );
}
