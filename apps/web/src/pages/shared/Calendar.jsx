import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { CalendarPlus, ChevronLeft, ChevronRight, Pencil, Plus, Trash2 } from "lucide-react";
import { api } from "../../features/messaging/api.js";
import { useApp } from "../../store.jsx";
import { TODAY } from "../../lib/data.js";
import { isPastDay, today } from "../../lib/dates.js";
import { brandScope } from "../../lib/scope.js";
import { canAny, canSeeDeal } from "../../lib/perms.js";
import { Button, Card, CardHead, Chip, Field, Input, Modal, PageHeader, Tabs, Textarea } from "../../components/ui.jsx";
import { cn } from "../../lib/cn.js";

const KIND = { event: ["Event", "accent"], deliverable: ["Due", "info"], brief: ["Brief deadline", "highlight"], invite: ["Invite expires", "highlight"], task: ["Task", "muted"] };
const fmt = (d) => new Date(d + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const clock = (t) => new Date(`2000-01-01T${t}`).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
const isoOf = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const LATE = "bg-accent-lime text-on-accent-lime";
const TILE = {
  event: "bg-periwinkle-container text-on-periwinkle-container",
  brief: LATE,
  invite: LATE,
  deliverable: "bg-info-container text-on-info-container",
  task: "border border-card-border bg-surface-container-lowest text-on-surface",
};
const LEGEND = [["Events", "bg-periwinkle-container border-on-periwinkle-container/30"], ["Deadlines", "bg-accent-lime border-on-accent-lime/25"], ["Deliverables", "bg-info-container border-on-info-container/30"], ["Tasks", "bg-surface-container-lowest border-on-surface/30"]];
const VIEWS = [{ key: "month", label: "Month" }, { key: "week", label: "Week" }, { key: "agenda", label: "Agenda" }];
const ICON_BTN = "grid size-8 shrink-0 place-items-center rounded-full text-on-surface-variant hover:bg-surface-container";

const px = (el, prop) => parseFloat(getComputedStyle(el)[prop]) || 0;

// Side length for square day cells. The grid takes the full card width; when `fit` is set,
// cells also shrink so every row ends above the bottom of the scroll area (whole month visible).
// `ref` goes on a full-width wrapper whose first child is the grid, directly inside the Card.
function useSquareCells(on, rows, fit) {
  const ref = useRef(null);
  const [box, setBox] = useState(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!on || !el) { setBox(null); return undefined; }
    let scroller = el.parentElement;
    while (scroller && !/(auto|scroll)/.test(getComputedStyle(scroller).overflowY)) scroller = scroller.parentElement;
    const card = el.parentElement;
    const measure = () => {
      const gap = px(el.firstElementChild, "columnGap");
      let cell = ((el.clientWidth - px(el, "paddingLeft") - px(el, "paddingRight") - 6 * gap) / 7) * 0.72; // wide, shallow cells: the grid uses the full card width
      if (fit && scroller) {
        const top = el.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop;
        const below = px(el, "paddingBottom") + px(card, "paddingBottom") + px(card, "borderBottomWidth") + px(card.parentElement, "paddingBottom");
        cell = Math.min(cell, (scroller.clientHeight - top - below - (rows - 1) * gap) / rows);
      }
      cell = Math.floor(Math.max(100, cell));
      setBox((b) => (b && b.cell === cell && b.gap === gap ? b : { cell, gap }));
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    if (scroller) ro.observe(scroller);
    return () => ro.disconnect();
  }, [on, rows, fit]);
  return [ref, box];
}

// How many event chips fit under the date row of a square cell (chip ~42px + 4px gap,
// date row + padding ~40px); leaves room for the "+n more" line when items are cut.
function chipsThatFit(cell, total) {
  const n = Math.max(0, Math.floor((cell - 40) / 46));
  return total > n ? Math.max(0, Math.floor((cell - 60) / 46)) : n;
}

// One unified calendar. Deliverable due dates switch on only when a deal is Active.
// Personal tasks are scheduled from the "Schedule a task" button and are private to the person who added them.
export default function Calendar() {
  const { state, session, act, reload, lastError } = useApp();
  const isBrand = session.persona === "brand";
  const base = isBrand ? "/brand" : "/creator";
  const [cursor, setCursor] = useState(() => new Date(TODAY + "T00:00:00"));
  const [open, setOpen] = useState(false);
  const [view, setView] = useState("month");
  const blank = { title: "", date: TODAY, time: "", note: "" };
  const [form, setForm] = useState(blank);
  const upd = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const canAdd = isBrand ? canAny(session, ["org.calendar.entries.create"]) : canAny(session, ["creator.calendar.entries.create"]);
  const canEdit = isBrand ? canAny(session, ["org.calendar.entries.edit"]) : canAny(session, ["creator.calendar.entries.edit"]);
  const [editing, setEditing] = useState(null);
  const [editError, setEditError] = useState(null);
  const save = async () => {
    setEditError(null);
    if (await act("TASK_ADD", { task: form })) { setOpen(false); setForm(blank); }
    else setEditError(lastError() || "The task was not saved.");
  };
  // Editing changes the entry on the server (org.calendar.entries.edit); a reload then shows the stored result.
  const saveEdit = async () => {
    setEditError(null);
    try {
      await api(`/organizations/${session.orgId}/calendar/${editing}`, "PATCH", {
        title: form.title, description: form.note.trim() || null, all_day: !form.time,
        starts_at: new Date(`${form.date}T${form.time || "00:00"}:00`).toISOString() });
      setEditing(null); setOpen(false); setForm(blank); await reload();
    } catch (e) { setEditError(e.message || "The entry could not be saved."); }
  };
  const startEdit = (x) => { setForm({ title: x.title, date: x.date, time: x.time || "", note: x.note || "" }); setEditing(x.id); setEditError(null); setOpen(true); };
  const closeDialog = () => { setOpen(false); setEditing(null); };

  const items = useMemo(() => {
    const out = [];
    if (isBrand) {
      const sc = brandScope(state, session);
      sc.events.filter((e) => !["draft", "cancelled"].includes(e.status)).forEach((e) => out.push({ date: e.date, label: e.title, kind: "event", at: e.startsAt, to: `${base}/events/${e.id}` }));
      sc.briefs.filter((b) => b.status === "open").forEach((b) => out.push({ date: b.deadline, label: b.title, kind: "brief", to: `${base}/briefs/${b.id}` }));
    } else {
      state.events.forEach((e) => { if (e.attendees.some((a) => a.creatorId === session.creatorId && a.status === "confirmed")) out.push({ date: e.date, label: e.title, kind: "event", at: e.startsAt, to: `${base}/invites` }); });
      state.invites.filter((i) => i.creatorId === session.creatorId && i.status === "invited").forEach((i) => out.push({ date: i.expires, label: `Reply to ${i.kind} ${i.refId}`, kind: "invite", to: `${base}/invites` }));
    }
    state.deals.filter((d) => canSeeDeal(session, d) && d.status === "active" && (!isBrand || brandScope(state, session).deals.includes(d))).forEach((d) =>
      d.deliverables.filter((x) => !["approved", "rejected"].includes(x.status)).forEach((x) => out.push({ date: x.due, label: `${x.title}, ${d.title}`, kind: "deliverable", to: `${base}/deals/${d.id}` })));
    const me = isBrand ? session.person.id : session.creatorId;
    (state.tasks || []).filter((t) => t.persona === session.persona && t.ownerId === me).forEach((t) => out.push({ date: t.date, label: t.time ? `${t.time} ${t.title}` : t.title, kind: "task", id: t.id, note: t.note, title: t.title, time: t.time }));
    return out;
  }, [state, session, isBrand, base]);

  const y = cursor.getFullYear(), m = cursor.getMonth();
  const week = view === "week";
  const lead = week ? (cursor.getDay() + 6) % 7 : (new Date(y, m, 1).getDay() + 6) % 7;
  const start = week ? new Date(y, m, cursor.getDate() - lead) : new Date(y, m, 1 - lead);
  const size = week ? 7 : Math.ceil((lead + new Date(y, m + 1, 0).getDate()) / 7) * 7;
  const [gridRef, box] = useSquareCells(view !== "agenda", size / 7, !week);
  const cells = Array.from({ length: size }, (_, i) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + i));
  const step = (n) => setCursor(week ? new Date(y, m, cursor.getDate() + 7 * n) : new Date(y, m + n, 1));
  const heading = week
    ? `${fmt(isoOf(cells[0]))} to ${fmt(isoOf(cells[6]))} ${cells[6].getFullYear()}`
    : cursor.toLocaleDateString("en-IN", { month: "long", year: "numeric" });
  const month = items.filter((i) => i.date.startsWith(isoOf(new Date(y, m, 1)).slice(0, 7))).sort((a, b) => a.date.localeCompare(b.date));
  const addOn = (date) => { setForm({ ...blank, date }); setEditing(null); setEditError(null); setOpen(true); };

  const tileChip = (x, k) => {
    const cls = cn("block min-w-0 rounded-md px-2 py-1", TILE[x.kind]);
    const body = (
      <>
        <span className="type-label-sm block truncate">{x.kind === "task" ? x.title : x.label}</span>
        <span className="type-body-sm hidden truncate @min-[640px]:block">{x.kind === "task" && x.time ? clock(x.time) : x.at ? new Date(x.at).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }) : x.kind === "deliverable" ? "Deliverable" : KIND[x.kind][0]}</span>
      </>
    );
    return x.to
      ? <Link key={k} to={x.to} title={x.label} className={cn(cls, "hover:opacity-80")}>{body}</Link>
      : <span key={k} title={x.note || x.label} className={cls}>{body}</span>;
  };

  const agenda = month.length === 0 ? <p className="type-body-md px-gutter-xl py-gutter-lg text-on-surface-variant">Nothing scheduled.</p> : (
    <ul className="divide-y divide-card-border">
      {month.map((x, i) => x.kind === "task" ? (
        <li key={i} className="flex items-center gap-gutter-md px-gutter-xl py-gutter-md">
          <span className="type-label-md w-12 shrink-0 tabular-nums text-on-surface-variant">{fmt(x.date)}</span>
          <span className="min-w-0 flex-1"><span className="type-title-md block truncate text-on-surface">{x.label}</span>{x.note && <span className="type-body-sm block truncate text-on-surface-variant">{x.note}</span>}</span>
          <Chip tone={KIND.task[1]}>{KIND.task[0]}</Chip>
          {canEdit && isBrand && <button type="button" aria-label="Edit task" onClick={() => startEdit(x)} className={cn(ICON_BTN, "hover:text-on-surface")}><Pencil size={14} /></button>}
          {canEdit && <button type="button" aria-label="Remove task" onClick={() => act("TASK_DELETE", { taskId: x.id })} className={cn(ICON_BTN, "hover:text-bad")}><Trash2 size={14} /></button>}
        </li>
      ) : (
        <li key={i}><Link to={x.to} className="flex items-center gap-gutter-md px-gutter-xl py-gutter-md hover:bg-surface-container-low"><span className="type-label-md w-12 shrink-0 tabular-nums text-on-surface-variant">{fmt(x.date)}</span><span className="type-title-md min-w-0 flex-1 truncate text-on-surface">{x.label}</span><Chip tone={KIND[x.kind][1]}>{KIND[x.kind][0]}</Chip></Link></li>
      ))}
    </ul>
  );

  return (
    <>
      <PageHeader title="Calendar" />
      <div className="mb-gutter-lg flex flex-wrap items-center justify-between gap-gutter-md">
        <div className="flex items-center gap-gutter-sm">
          <Button variant="secondary" aria-label={week ? "Previous week" : "Previous month"} className="size-10 rounded-lg px-0" onClick={() => step(-1)}><ChevronLeft size={18} /></Button>
          <h2 className="type-headline-md px-gutter-sm tabular-nums text-on-surface">{heading}</h2>
          <Button variant="secondary" aria-label={week ? "Next week" : "Next month"} className="size-10 rounded-lg px-0" onClick={() => step(1)}><ChevronRight size={18} /></Button>
        </div>
        {canAdd && <Button size="lg" className="h-10 rounded-lg px-gutter-lg type-label-lg" onClick={() => { setForm(blank); setOpen(true); }}><CalendarPlus size={18} />Schedule a task</Button>}
      </div>

      <Card className="@container p-gutter-lg">
        <Tabs tabs={VIEWS} value={view} onChange={setView} className="mb-gutter-md">
          <div className="flex flex-wrap items-center gap-gutter-lg">
            {LEGEND.map(([label, dot]) => <span key={label} className="type-label-md inline-flex items-center gap-2 text-on-surface-variant"><span aria-hidden="true" className={cn("size-2.5 rounded-full border", dot)} />{label}</span>)}
          </div>
        </Tabs>
        {view === "agenda" ? (
          <>
            <h3 className="type-title-lg px-gutter-xl pb-gutter-xs text-on-surface">This month</h3>
            {agenda}
          </>
        ) : (
          <>
            <div className="mb-gutter-sm grid grid-cols-7 gap-1 px-gutter-lg pt-gutter-sm text-center @min-[640px]:gap-gutter-sm">{["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <div key={d} className="type-label-md py-1 uppercase text-on-surface-variant">{d}</div>)}</div>
            <div ref={gridRef} className="px-gutter-lg pb-gutter-lg">
            <div className="grid grid-cols-7 gap-1 @min-[640px]:gap-gutter-sm" style={box ? { gridTemplateColumns: "repeat(7, minmax(0, 1fr))", gridAutoRows: `${box.cell}px` } : undefined}>
              {cells.map((day) => {
                const date = isoOf(day);
                if (!week && day.getMonth() !== m) return <div key={date} className="min-h-[100px] min-w-0 rounded-lg bg-surface-container-low/60 p-gutter-sm"><span className="type-label-md tabular-nums text-on-surface-variant">{day.getDate()}</span></div>;
                const list = items.filter((x) => x.date === date);
                const today = date === TODAY;
                const weekend = day.getDay() === 0 || day.getDay() === 6;
                const shown = list.slice(0, box ? chipsThatFit(box.cell, list.length) : 2);
                return (
                  <div key={date} className={cn("group flex min-h-[100px] min-w-0 flex-col justify-between gap-gutter-xs overflow-hidden rounded-lg border p-1 transition-colors @min-[640px]:p-gutter-sm", !today && "hover:border-primary/40", today ? "border-on-periwinkle-container/30 bg-periwinkle-container" : cn("border-card-border", weekend ? "bg-surface-container-low/40" : "bg-surface-container-lowest"))}>
                    <div className="flex min-h-6 items-center justify-between gap-1">
                      <span className={cn("type-label-md tabular-nums", today ? "grid size-6 place-items-center rounded-full bg-primary text-on-primary" : weekend ? "text-on-surface-variant" : "text-on-surface")}>{day.getDate()}</span>
                      {today
                        ? <span className="type-label-sm hidden rounded-full bg-accent-lime px-2 py-0.5 text-on-accent-lime @min-[640px]:inline">Today</span>
                        : canAdd && <button type="button" aria-label={`Add task on ${fmt(date)}`} onClick={() => addOn(date)} className="rounded-full text-on-surface-variant opacity-0 transition-opacity hover:text-on-surface focus-visible:opacity-100 group-hover:opacity-100"><Plus size={15} /></button>}
                    </div>
                    {list.length > 0 && (
                      <div className="flex min-w-0 flex-col gap-gutter-xs">
                        {shown.map(tileChip)}
                        {list.length > shown.length && <span className="type-label-sm text-on-surface-variant">+{list.length - shown.length} more</span>}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
            </div>
          </>
        )}
      </Card>

      {view !== "agenda" && (
        <Card className="mt-gutter-lg overflow-hidden">
          <CardHead title="This month" />
          {agenda}
        </Card>
      )}
      <p className="type-body-sm mt-gutter-md text-on-surface-variant">Events, brief deadlines and deliverable due dates in one place. Due dates appear once a deal is Active.</p>
      <Modal open={open} onClose={closeDialog} title={editing ? "Edit task" : "Schedule a task"} footer={<><Button variant="secondary" onClick={closeDialog}>Cancel</Button><Button disabled={!form.title.trim() || (!editing && isPastDay(form.date))} onClick={editing ? saveEdit : save}>{editing ? "Save changes" : "Add to calendar"}</Button></>}>
        <div className="space-y-3">
          <Field label="Task"><Input value={form.title} onChange={upd("title")} placeholder="e.g. Review shoot moodboard" autoFocus /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Date"><Input type="date" min={today()} value={form.date} onChange={upd("date")} /></Field>
            <Field label="Time (optional)"><Input type="time" value={form.time} onChange={upd("time")} /></Field>
          </div>
          <Field label="Note (optional)"><Textarea value={form.note} onChange={upd("note")} placeholder="Anything to remember" /></Field>
          {editError && <p role="alert" className="type-body-md text-bad">{editError}</p>}
        </div>
      </Modal>
    </>
  );
}
