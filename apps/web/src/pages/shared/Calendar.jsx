import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { CalendarPlus, ChevronLeft, ChevronRight, Pencil, Trash2 } from "lucide-react";
import { api } from "../../features/messaging/api.js";
import { useApp } from "../../store.jsx";
import { TODAY } from "../../lib/data.js";
import { brandScope } from "../../lib/scope.js";
import { canAny, canSeeDeal } from "../../lib/perms.js";
import { Button, Card, Chip, Field, Input, Modal, PageHeader, Textarea } from "../../components/ui.jsx";
import { ShimmerButton } from "../../components/magicui/shimmer-button.jsx";
import { cn } from "../../lib/cn.js";

const KIND = { event: ["Event", "accent"], deliverable: ["Due", "warn"], brief: ["Brief deadline", "info"], invite: ["Invite expires", "muted"], task: ["Task", "ok"] };
const fmt = (d) => new Date(d + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });

// One unified calendar. Deliverable due dates switch on only when a deal is Active.
// Personal tasks are scheduled from the "Schedule a task" button and are private to the person who added them.
export default function Calendar() {
  const { state, session, act, reload, lastError } = useApp();
  const isBrand = session.persona === "brand";
  const base = isBrand ? "/brand" : "/creator";
  const [cursor, setCursor] = useState(() => new Date(TODAY + "T00:00:00"));
  const [open, setOpen] = useState(false);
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
      sc.events.filter((e) => !["draft", "cancelled"].includes(e.status)).forEach((e) => out.push({ date: e.date, label: e.title, kind: "event", to: `${base}/events/${e.id}` }));
      sc.briefs.filter((b) => b.status === "open").forEach((b) => out.push({ date: b.deadline, label: b.title, kind: "brief", to: `${base}/briefs/${b.id}` }));
    } else {
      state.events.forEach((e) => { if (e.attendees.some((a) => a.creatorId === session.creatorId && a.status === "confirmed")) out.push({ date: e.date, label: e.title, kind: "event", to: `${base}/invites` }); });
      state.invites.filter((i) => i.creatorId === session.creatorId && i.status === "invited").forEach((i) => out.push({ date: i.expires, label: `Reply to ${i.kind} ${i.refId}`, kind: "invite", to: `${base}/invites` }));
    }
    state.deals.filter((d) => canSeeDeal(session, d) && d.status === "active" && (!isBrand || brandScope(state, session).deals.includes(d))).forEach((d) =>
      d.deliverables.filter((x) => !["approved", "rejected"].includes(x.status)).forEach((x) => out.push({ date: x.due, label: `${x.title}, ${d.title}`, kind: "deliverable", to: `${base}/deals/${d.id}` })));
    const me = isBrand ? session.person.id : session.creatorId;
    (state.tasks || []).filter((t) => t.persona === session.persona && t.ownerId === me).forEach((t) => out.push({ date: t.date, label: t.time ? `${t.time} ${t.title}` : t.title, kind: "task", id: t.id, note: t.note, title: t.title, time: t.time }));
    return out;
  }, [state, session, isBrand, base]);

  const y = cursor.getFullYear(), m = cursor.getMonth();
  const first = new Date(y, m, 1);
  const lead = (first.getDay() + 6) % 7;
  const days = new Date(y, m + 1, 0).getDate();
  const cells = [...Array(lead).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)];
  const iso = (d) => `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
  const month = items.filter((i) => i.date.startsWith(iso(1).slice(0, 7))).sort((a, b) => a.date.localeCompare(b.date));
  const chipCls = (kind) => cn("mb-0.5 block truncate rounded px-1 py-0.5 text-[11px]", kind === "event" ? "bg-accent-soft text-accent" : kind === "deliverable" ? "bg-amber-50 text-warn" : kind === "task" ? "bg-green-50 text-ok" : "bg-soft text-muted");
  return (
    <>
      <PageHeader title="Calendar" sub="Events, brief deadlines and deliverable due dates in one place. Due dates appear once a deal is Active." actions={
        <div className="flex items-center gap-2">
          {canAdd && <ShimmerButton onClick={() => { setForm(blank); setOpen(true); }} className="h-8 px-3 py-0 text-xs"><CalendarPlus size={14} />Schedule a task</ShimmerButton>}
          <div className="flex items-center gap-1"><Button size="sm" variant="secondary" onClick={() => setCursor(new Date(y, m - 1, 1))}><ChevronLeft size={14} /></Button><span className="w-32 text-center text-sm font-medium">{cursor.toLocaleDateString("en-IN", { month: "long", year: "numeric" })}</span><Button size="sm" variant="secondary" onClick={() => setCursor(new Date(y, m + 1, 1))}><ChevronRight size={14} /></Button></div>
        </div>
      } />
      <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
        <Card className="overflow-hidden">
          <div className="grid grid-cols-7 border-b border-line bg-bg text-center text-xs text-muted">{["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <div key={d} className="py-2">{d}</div>)}</div>
          <div className="grid grid-cols-7">
            {cells.map((d, i) => {
              const list = d ? items.filter((x) => x.date === iso(d)) : [];
              return (
                <div key={i} className={cn("min-h-20 border-b border-r border-line p-1.5 text-xs", !d && "bg-bg", d && iso(d) === TODAY && "bg-accent-soft")}>
                  {d && <span className={cn("mb-1 block", iso(d) === TODAY ? "font-semibold text-accent" : "text-muted")}>{d}</span>}
                  {list.slice(0, 2).map((x, k) => x.to
                    ? <Link key={k} to={x.to} className={chipCls(x.kind)}>{x.label}</Link>
                    : <span key={k} title={x.note || x.label} className={chipCls(x.kind)}>{x.label}</span>)}
                  {list.length > 2 && <span className="text-[11px] text-faint">+{list.length - 2} more</span>}
                </div>
              );
            })}
          </div>
        </Card>
        <Card>
          <div className="border-b border-line px-5 py-3.5 text-sm font-semibold">This month</div>
          {month.length === 0 ? <p className="p-5 text-sm text-muted">Nothing scheduled.</p> : (
            <ul className="divide-y divide-line">
              {month.map((x, i) => x.kind === "task" ? (
                <li key={i} className="flex items-center gap-3 px-5 py-3 text-sm">
                  <span className="w-12 text-xs text-muted">{fmt(x.date)}</span>
                  <span className="min-w-0 flex-1"><span className="block truncate">{x.label}</span>{x.note && <span className="block truncate text-xs text-muted">{x.note}</span>}</span>
                  <Chip tone={KIND.task[1]}>{KIND.task[0]}</Chip>
                  {canEdit && isBrand && <button aria-label="Edit task" onClick={() => startEdit(x)} className="rounded-md p-1 text-muted hover:bg-soft hover:text-ink"><Pencil size={14} /></button>}
                  {canEdit && <button aria-label="Remove task" onClick={() => act("TASK_DELETE", { taskId: x.id })} className="rounded-md p-1 text-muted hover:bg-soft hover:text-bad"><Trash2 size={14} /></button>}
                </li>
              ) : (
                <li key={i}><Link to={x.to} className="flex items-center gap-3 px-5 py-3 text-sm hover:bg-soft"><span className="w-12 text-xs text-muted">{fmt(x.date)}</span><span className="min-w-0 flex-1 truncate">{x.label}</span><Chip tone={KIND[x.kind][1]}>{KIND[x.kind][0]}</Chip></Link></li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      <Modal open={open} onClose={closeDialog} title={editing ? "Edit task" : "Schedule a task"} footer={<><Button variant="secondary" onClick={closeDialog}>Cancel</Button><Button disabled={!form.title.trim()} onClick={editing ? saveEdit : save}>{editing ? "Save changes" : "Add to calendar"}</Button></>}>
        <div className="space-y-3">
          <Field label="Task"><Input value={form.title} onChange={upd("title")} placeholder="e.g. Review shoot moodboard" autoFocus /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Date"><Input type="date" value={form.date} onChange={upd("date")} /></Field>
            <Field label="Time (optional)"><Input type="time" value={form.time} onChange={upd("time")} /></Field>
          </div>
          <Field label="Note (optional)"><Textarea value={form.note} onChange={upd("note")} placeholder="Anything to remember" /></Field>
          {editError && <p role="alert" className="text-sm text-bad">{editError}</p>}
        </div>
      </Modal>
    </>
  );
}
