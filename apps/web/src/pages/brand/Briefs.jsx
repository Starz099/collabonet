import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Plus } from "lucide-react";
import { useApp } from "../../store.jsx";
import { CREATORS, ORG, creatorById, fmtDate, inr } from "../../lib/data.js";
import { brandScope } from "../../lib/scope.js";
import { isPastDay, today } from "../../lib/dates.js";
import { authorize, brandMay, canAny } from "../../lib/perms.js";
import { outreachChip } from "../../lib/outreach.js";
import { Button, Card, CardHead, Chip, Confirm, Empty, Field, Input, Modal, PageHeader, Row, Select, Tabs, Textarea } from "../../components/ui.jsx";
import { StatusChip } from "../../components/bits.jsx";
import { InviteModal, OutreachChip } from "../../components/InviteFlow.jsx";
import { ProposeContract } from "../../components/TermsForm.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";
import { BriefAttachments, BriefToolbar, ShortlistButton, useApplicants } from "../../features/briefs-events/BriefTools.jsx";
import AudienceSelect from "../../features/brand-agencies/AudienceSelect.jsx";
import { BriefExtraFields, DeliverableFormats, briefExtrasBody, briefExtrasOf, useBriefOptions } from "../../features/briefs-events/FindWorkFields.jsx";

export const briefTone = { draft: "muted", pending_approval: "warn", open: "ok", filled: "info", closed: "muted" };

function BriefEditor({ open, onClose }) {
  const { act, session, lastError } = useApp();
  const p = session.person;
  const owner = !!session.workspace?.owner;
  const [f, setF] = useState({ title: "", description: "", deliverables: "", budget: 20000, deadline: "", genre: "", platforms: ["instagram"], needed: 1, branch: p.branch || ORG.branches[0] || "" });
  const options = useBriefOptions();
  const [extra, setExtra] = useState(briefExtrasOf());
  const [formats, setFormats] = useState({});
  const [saving, setSaving] = useState({ busy: false, error: "" });
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const titles = f.deliverables.split(",").map((t) => t.trim()).filter(Boolean);
  const ok = f.title.trim() && f.deliverables.trim() && f.deadline && !isPastDay(f.deadline) && f.budget > 0;
  // Close only once the draft is saved; on failure keep the form and say why.
  const save = async () => {
    setSaving({ busy: true, error: "" });
    const saved = await act("BRIEF_SAVE", { brief: { ...f, budget: Number(f.budget), needed: Number(f.needed), extra: briefExtrasBody(extra), formats } });
    setSaving({ busy: false, error: saved ? "" : lastError() || "The brief was not saved. Check the fields and try again." });
    if (saved) onClose();
  };
  return (
    <Modal open={open} onClose={onClose} wide title="New brief" footer={<>{saving.error && <span role="alert" className="mr-auto text-xs text-bad">{saving.error}</span>}<Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!ok || saving.busy} onClick={save}>{saving.busy ? "Saving..." : "Save draft"}</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Title" className="sm:col-span-2"><Input value={f.title} onChange={(e) => set("title", e.target.value)} /></Field>
        <Field label="Description" className="sm:col-span-2"><Textarea value={f.description} onChange={(e) => set("description", e.target.value)} /></Field>
        <Field label="Deliverables" hint="Comma separated. They prefill the contract." className="sm:col-span-2"><Input value={f.deliverables} onChange={(e) => set("deliverables", e.target.value)} placeholder="2 reels, 1 story set" /></Field>
        <Field label="Budget (₹)" hint={!owner && Number.isFinite(p.limits.approval) ? `Publishing above your approval limit of ${inr(p.limits.approval)} needs a Branch or Brand Manager.` : undefined}><Input type="number" value={f.budget} onChange={(e) => set("budget", e.target.value)} /></Field>
        <Field label="Deadline"><Input type="date" min={today()} value={f.deadline} onChange={(e) => set("deadline", e.target.value)} /></Field>
        <Field label="Genre"><Select value={f.genre} onChange={(e) => set("genre", e.target.value)}><option value="">Select a genre</option>{options.genres.map((g) => <option key={g.id} value={g.name}>{g.name}</option>)}</Select></Field>
        <Field label="Creators needed"><Input type="number" min={1} value={f.needed} onChange={(e) => set("needed", e.target.value)} /></Field>
        <Field label="Platforms" className="sm:col-span-2">
          <div className="flex flex-wrap gap-4 pt-1.5 text-sm">{options.platforms.map(({ value, label }) => <label key={value} className="flex items-center gap-2"><input type="checkbox" className="accent-ink" checked={f.platforms.includes(value)} onChange={(e) => set("platforms", e.target.checked ? [...f.platforms, value] : f.platforms.filter((x) => x !== value))} />{label}</label>)}</div>
        </Field>
        {p.scope === "org" && <Field label="Branch"><Select value={f.branch} onChange={(e) => set("branch", e.target.value)}>{ORG.branches.map((b) => <option key={b}>{b}</option>)}</Select></Field>}
        <BriefExtraFields value={extra} onChange={setExtra} />
        <DeliverableFormats titles={titles} formats={formats} onChange={setFormats} />
      </div>
    </Modal>
  );
}

export function BriefList() {
  const { state, session } = useApp();
  const p = session.person;
  const [edit, setEdit] = useState(false);
  const [tab, setTab] = useState("all");
  const all = brandScope(state, session).briefs;
  const list = tab === "all" ? all : tab === "draft" ? all.filter((b) => ["draft", "pending_approval"].includes(b.status)) : all.filter((b) => b.status === tab);
  const count = (s) => all.filter((b) => b.status === s).length;
  return (
    <>
      <PageHeader title="Briefs" sub="Campaigns that work both ways: creators apply, and you invite more." actions={brandMay(p, "draftBrief") && <Button onClick={() => setEdit(true)}><Plus size={15} />New brief</Button>} />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "all", label: "All", count: all.length }, { key: "open", label: "Open", count: count("open") }, { key: "draft", label: "Drafts", count: count("draft") + count("pending_approval") }, { key: "filled", label: "Filled", count: count("filled") }, { key: "closed", label: "Closed", count: count("closed") }]} />
      {list.length === 0 ? <Empty title="No briefs here" /> : (
        <div className="grid gap-4 md:grid-cols-2">
          {list.map((b, i) => {
            const apps = state.applications.filter((a) => a.briefId === b.id);
            const inv = state.invites.filter((x) => x.refId === b.id);
            return (
              <BlurFade key={b.id} delay={i * 0.04}>
                <Link to={`/brand/briefs/${b.id}`}>
                  <Card className="lift h-full p-5">
                    <div className="flex items-start justify-between gap-2"><h3 className="font-medium">{b.title}</h3><Chip tone={briefTone[b.status]}>{b.status.replace("_", " ")}</Chip></div>
                    <p className="mt-1 line-clamp-2 text-sm text-muted">{b.description}</p>
                    <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted"><span>{b.branch}</span><span>{inr(b.budget)}</span><span>Due {fmtDate(b.deadline)}</span><span>{apps.length} applied · {inv.length} invited</span><span>Owner {b.ownerName}</span></div>
                  </Card>
                </Link>
              </BlurFade>
            );
          })}
        </div>
      )}
      <BriefEditor open={edit} onClose={() => setEdit(false)} />
    </>
  );
}

export function BriefDetail() {
  const { id } = useParams();
  const { state, session, act } = useApp();
  const nav = useNavigate();
  const p = session.person;
  const b = state.briefs.find((x) => x.id === id);
  const [tab, setTab] = useState("people");
  const [confirmClose, setConfirmClose] = useState(false);
  const [pick, setPick] = useState(false);
  const [inviteId, setInviteId] = useState(null);
  const [propose, setPropose] = useState(null);
  const applicants = useApplicants(id);
  if (!b) return <Empty title="Brief not found" action={<Link to="/brand/briefs" className="draw text-sm">Back to briefs</Link>} />;

  const rows = [
    ...state.applications.filter((a) => a.briefId === b.id).map((a) => ({ key: a.id, kind: "applied", creatorId: a.creatorId, status: a.status, text: a.pitch, rate: a.rate, ref: a })),
    ...state.invites.filter((i) => i.refId === b.id).map((i) => ({ key: i.id, kind: "invited", creatorId: i.creatorId, status: i.status, text: `Invited by ${i.fromName}, ${i.branch}`, ref: i })),
  ];
  const mineOrManager = b.ownerId === p.id || (state.claims && Object.values(state.claims).some((c) => c.delegations.some((d) => d.briefId === b.id && d.personId === p.id)));
  const canHandle = brandMay(p, "handleApplications") && mineOrManager;
  // The owner can also publish a brief that is stuck on their own approval request (nobody else can decide it).
  const isOwner = !!session.workspace?.owner;
  const canPublish = (b.status === "draft" || (b.status === "pending_approval" && isOwner && b.ownerId === p.id)) && brandMay(p, "publishBrief") && (canAny(session, ["org.briefs.brief.publish"]) || b.ownerId === p.id);
  const threadOf = (cid) => state.threads.find((t) => t.creatorId === cid && t.source?.refId === b.id);

  return (
    <>
      <PageHeader
        back={<Link to="/brand/briefs" className="mb-2 inline-flex items-center gap-1 text-xs text-muted hover:text-ink"><ArrowLeft size={12} />Briefs</Link>}
        title={b.title}
        sub={`${b.branch} · owner ${b.ownerName} · ${inr(b.budget)} budget · due ${fmtDate(b.deadline)}`}
        actions={<>
          <Chip tone={briefTone[b.status]}>{b.status.replace("_", " ")}</Chip>
          <BriefToolbar brief={b} />
          {canPublish && <Button onClick={() => act("BRIEF_PUBLISH", { briefId: b.id })}>{canAny(session, ["org.briefs.brief.publish"]) ? "Publish" : "Request approval to publish"}</Button>}
          {b.status === "open" && brandMay(p, "claimInvite") && <Button variant="secondary" onClick={() => setPick(true)}>Invite creators</Button>}
          {["open", "filled"].includes(b.status) && canAny(session, ["org.briefs.brief.close"]) && <Button variant="danger" onClick={() => setConfirmClose(true)}>Close brief</Button>}
        </>}
      />
      {b.status === "pending_approval" && <p className="mb-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-warn">Waiting for approval. The budget is above the drafter's cap of {inr(b.cap)}. Find it in Approvals.</p>}
      <AudienceSelect brief={b} key={b.id + b.audience} />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "people", label: "Applicants & invitees", count: rows.length }, { key: "overview", label: "Overview" }]} />
      {tab === "overview" ? (
        <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
          <Card className="p-5"><p className="text-sm">{b.description}</p><p className="mt-4 text-xs font-medium text-muted">Deliverables</p><p className="text-sm">{b.deliverables}</p></Card>
          <Card className="px-5 py-2 divide-y divide-line"><Row label="Genre">{b.genre}</Row><Row label="Platforms">{b.platforms.join(", ")}</Row><Row label="Creators needed">{b.needed}</Row><Row label="Budget cap">{inr(b.cap)}</Row></Card>
          <BriefAttachments briefId={b.id} />
        </div>
      ) : rows.length === 0 ? <Empty title="No applicants or invitees yet" text="Creators apply from Find Work. You can also invite any creator directly." /> : (
        <Card className="divide-y divide-line">
          {rows.map((r) => {
            const cr = creatorById(r.creatorId);
            const th = threadOf(r.creatorId);
            return (
              <div key={r.key} className="flex flex-wrap items-center gap-3 px-5 py-4">
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-2 text-sm font-medium">{cr.name}<Chip tone="muted">{r.kind === "applied" ? "Applied" : "Invited"}</Chip><StatusChip status={r.status} /></p>
                  <p className="mt-0.5 line-clamp-2 text-sm text-muted">{r.text}{r.rate ? ` · asks ${inr(r.rate)}` : ""}</p>
                </div>
                {r.kind === "applied" && r.status === "applied" && <ShortlistButton applicant={applicants.rows[r.ref.id]} toggle={applicants.toggle} allowed={applicants.canShortlist} />}
                {r.kind === "applied" && r.status === "applied" && canHandle && <><Button size="sm" onClick={() => act("APPLICATION_DECIDE", { applicationId: r.ref.id, creatorId: cr.id, accept: true })}>Accept</Button><Button size="sm" variant="secondary" onClick={() => act("APPLICATION_DECIDE", { applicationId: r.ref.id, creatorId: cr.id, accept: false })}>Reject</Button></>}
                {r.kind === "invited" && r.status === "invited" && brandMay(p, "claimInvite") && <Button size="sm" variant="secondary" onClick={() => act("INVITE_WITHDRAW", { inviteId: r.ref.id })}>Withdraw</Button>}
                {r.status === "accepted" && th && <>
                  <Button size="sm" variant="secondary" onClick={() => nav(`/brand/inbox/${th.id}`)}>Open chat</Button>
                  {authorize(state, session, { type: "DEAL_CREATE", threadId: th.id }).ok && <Button size="sm" onClick={() => setPropose(th)}>Open deal room</Button>}
                </>}
              </div>
            );
          })}
        </Card>
      )}
      <Confirm open={confirmClose} onClose={() => setConfirmClose(false)} danger title="Close this brief?" text="Open applications are rejected and pending invites expire. This cannot be undone." cta="Close brief" onConfirm={() => act("BRIEF_CLOSE", { briefId: b.id })} />
      <Modal open={pick} onClose={() => setPick(false)} wide title="Invite creators to this brief">
        <ul className="divide-y divide-line">
          {CREATORS.filter((c) => !rows.some((r) => r.creatorId === c.id && ["invited", "applied", "accepted"].includes(r.status))).map((c) => {
            const chip = outreachChip(state, c.id, p);
            return <li key={c.id} className="flex items-center gap-3 py-2.5 text-sm"><span className="flex-1 font-medium">{c.name}</span><OutreachChip chip={chip} /><Button size="sm" disabled={["cooldown", "unassigned"].includes(chip.kind)} onClick={() => { setPick(false); setInviteId(c.id); }}>Invite</Button></li>;
          })}
        </ul>
      </Modal>
      <InviteModal creatorId={inviteId} presetKind="brief" presetRef={b.id} onClose={() => setInviteId(null)} />
      <ProposeContract thread={propose} onClose={() => setPropose(null)} />
    </>
  );
}
