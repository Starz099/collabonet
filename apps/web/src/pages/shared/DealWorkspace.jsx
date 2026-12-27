import { Fragment, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ArrowUpRight, Building2, Check, Download, FileSignature, Lock, SendHorizontal, ShieldAlert, ShieldCheck, User } from "lucide-react";
import { useApp } from "../../store.jsx";
import { TODAY, creatorById, fmtDate, inr } from "../../lib/data.js";
import { authorize, canSeeDeal, creatorCan } from "../../lib/perms.js";
import { STATUS_LABEL, brandSigned, dealTotal, disputeEligibility, fundingStatus, heldAmount, latest, milestones, nextAction, releaseFor, releasedAmount, allDeliverablesDone, allReleased } from "../../lib/deal.js";
import { exportDealPack } from "../../lib/export.js";
import { Avatar, Biometric, Button, Card, CardHead, Chip, Confirm, Empty, Field, Input, Modal, Row, Tabs, Textarea } from "../../components/ui.jsx";
import { Pipeline, StatusDot } from "../../components/bits.jsx";
import { ShellTitle } from "../../components/ShellTitle.jsx";
import { TermsForm } from "../../components/TermsForm.jsx";
import { demoMode } from "../../auth.js";
import { cn } from "../../lib/cn.js";
import DealRoom from "../../features/deal-room/DealRoom.jsx";
import { roomApi, useLoad } from "../../features/deal-room/api.js";
import { PATTERN } from "../../components/chatPattern.js";

const DELIV_TONE = { not_started: "muted", in_progress: "info", submitted: "warn", under_review: "warn", changes_requested: "bad", approved: "ok", rejected: "bad", disputed: "bad" };
const FUND_TONE = { unfunded: "muted", held: "info", partially_released: "info", released: "ok", frozen: "bad", refunded: "muted", split: "accent" };
const DISPUTE_LABEL = { pending: "Waiting for confirmation", evidence: "Evidence window open", recommended: "AI recommendation", panel: "With the review panel", resolved: "Resolved" };
const DISPUTE_GROUND = { deadline_missed: "Deadline missed", revision_rounds_exhausted: "Revision rounds used up", unresponsive: "Unresponsive" };

function diffVersions(prev, cur) {
  if (!prev) return [];
  const out = [];
  if (prev.total !== cur.total) out.push(["Total", inr(prev.total), inr(cur.total)]);
  if (prev.rounds !== cur.rounds) out.push(["Revision rounds", prev.rounds, cur.rounds]);
  cur.deliverables.forEach((d) => {
    const o = prev.deliverables.find((x) => x.id === d.id);
    if (!o) out.push([`Deliverable ${d.id}`, "none", d.title]);
    else {
      if (o.title !== d.title) out.push([`${d.id} title`, o.title, d.title]);
      if (o.due !== d.due) out.push([`${d.id} due date`, o.due, d.due]);
    }
  });
  prev.deliverables.forEach((o) => { if (!cur.deliverables.find((d) => d.id === o.id)) out.push([`Deliverable ${o.id}`, o.title, "removed"]); });
  return out;
}

// Line-art chat background, the same as the Inbox. It is only a mask, so the colour comes from a theme token.
const timeOf = (m) => (m.t?.length > 10 ? new Date(m.t).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }).toUpperCase() : "");
const dayOf = (m) => {
  if (!m.t) return "";
  const d = new Date(m.t);
  return d.toDateString() === new Date().toDateString() ? "Today" : d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
};
const DayPill = ({ children }) => <p className="type-label-sm mx-auto w-fit max-w-[80%] shrink-0 rounded-full border border-card-border bg-surface-container-lowest px-3 py-1 text-center text-on-surface-variant shadow-card">{children}</p>;

function Message({ m, mine }) {
  if (m.from === "system") return <DayPill>{m.text}</DayPill>;
  return (
    <div className={cn("flex items-start gap-gutter-sm", mine && "flex-row-reverse")}>
      <Avatar name={m.by || "?"} size={32} className={mine ? "border-primary bg-primary text-on-primary" : undefined} />
      <div className={cn("max-w-[80%] min-w-0 rounded-xl border border-card-border px-gutter-lg py-gutter-md shadow-card", mine ? "rounded-tr-none bg-periwinkle-container text-on-periwinkle-container" : "rounded-tl-none bg-surface-container-lowest text-on-surface")}>
        <div className="flex items-center justify-between gap-gutter-lg">
          <span className="type-label-sm">{mine ? m.by : m.label || m.by}</span>
          <span className="type-body-sm text-on-surface-variant tabular-nums">{timeOf(m)}</span>
        </div>
        <p className="type-body-md mt-1 break-words whitespace-pre-wrap">{m.text}</p>
      </div>
    </div>
  );
}

const SideHead = ({ icon: Icon, tone, title }) => (
  <div className="flex items-center gap-gutter-sm border-b border-card-border pb-gutter-md">
    <span className={cn("grid size-8 place-items-center rounded-full", tone)}><Icon size={17} /></span>
    <h2 className="type-title-lg text-on-surface">{title}</h2>
  </div>
);
const Person = ({ name, dark }) => <span className="inline-flex items-center gap-gutter-sm"><Avatar name={name} size={24} className={dark ? "border-primary bg-primary text-on-primary" : "border-transparent bg-periwinkle-container text-on-periwinkle-container"} />{name}</span>;

// A confidential contract: only the deal owner, backup owner, people on the deal, authorized signatories and
// company-wide contract viewers see its terms and amounts. The API leaves those fields out for everyone else.
const Restricted = ({ what }) => (
  <Card className="px-6 py-10 text-center" role="status">
    <Chip tone="warn">Restricted</Chip>
    <p className="type-title-md mt-3">{what} are restricted</p>
    <p className="mx-auto mt-1 max-w-md type-body-md text-on-surface-variant">This contract is marked confidential. Ask the deal owner to add you to the deal if you need to see it.</p>
  </Card>
);

const LockedTab = ({ name, creatorOnly, onRequest }) => (
  <Card className="p-8 text-center"><Lock className="mx-auto mb-3 text-on-surface-variant" size={20} /><p className="type-title-md">{name} is locked</p><p className="mx-auto mt-1 max-w-md type-body-md text-on-surface-variant">{creatorOnly ? "This is creator-only. A manager can prepare or draft but never decides." : "Your manager scope does not include this."}</p>{!creatorOnly && <Button className="mt-4" variant="secondary" onClick={onRequest}>Request access</Button>}</Card>
);

export default function DealWorkspace() {
  const { id } = useParams();
  const { state, session, act, actor } = useApp();
  const deal = state.deals.find((d) => d.id === id);
  const [tab, setTab] = useState("overview");
  const [bio, setBio] = useState(null);
  const [modal, setModal] = useState(null);
  const [text, setText] = useState("");
  const [link, setLink] = useState("");
  const [rating, setRating] = useState(5);
  const [editTerms, setEditTerms] = useState(false);
  const [confirmDispute, setConfirmDispute] = useState(false);
  const [evidence, setEvidence] = useState("");
  const isBrand = session.persona === "brand";
  // Only the deal owner or an approver may review. The API reports that in the room capabilities.
  const caps = useLoad(() => (isBrand && id ? roomApi.capabilities(id).catch(() => null) : Promise.resolve(null)), [id, isBrand]);
  const apiMayReview = caps.data?.can?.review_approve === true;
  const base = isBrand ? "/brand" : "/creator";
  if (!deal || !canSeeDeal(session, deal)) return <Empty title="Deal not found" text="It may belong to another branch or owner. Cross-branch data is limited to a status chip." action={<Link to={`${base}/deals`} className="draw type-body-md">Back to deals</Link>} />;

  const cr = creatorById(deal.creatorId);
  const v = latest(deal);
  const prev = deal.contract.versions[deal.contract.versions.length - 2];
  const thread = state.threads.find((t) => t.id === deal.threadId);
  const na = nextAction(deal);
  const fs = fundingStatus(deal);
  const A = (type, extra = {}) => authorize(state, session, { type, dealId: deal.id, ...extra });
  const okTo = (type, extra) => A(type, extra).ok;
  const side = isBrand ? "brand" : "creator";
  const seeTerms = isBrand ? !deal.restricted : creatorCan(state, session, "contract") === "y";
  const seePay = isBrand ? true : creatorCan(state, session, "payStatus") === "y";
  const seeAmounts = isBrand ? true : creatorCan(state, session, "payAmounts") === "y";
  const money = (n) => (seeAmounts && seeTerms ? inr(n) : "Hidden");
  const seeChat = isBrand ? true : creatorCan(state, session, "chat") === "y";
  const request = (permission_key, label) => act("ACCESS_REQUEST", { permission_key, label, dealId: deal.id });
  const elig = disputeEligibility(deal);
  const dispute = deal.dispute;
  // Only one dispute per deal is open at a time; a pending request already counts.
  const openDispute = !!dispute && dispute.apiStatus !== "resolved";
  const canRaise = elig.ok && !openDispute && okTo("DISPUTE_RAISE");
  const done = ["completed", "closed"].includes(deal.status);

  const tabs = [
    { key: "overview", label: "Overview" },
    { key: "chat", label: "Chat", locked: !seeChat },
    { key: "contract", label: "Contract", locked: !seeTerms },
    { key: "deliverables", label: "Deliverables", locked: !seePay && !isBrand },
    { key: "payments", label: "Payments", locked: !seePay && !isBrand },
    { key: "activity", label: "Activity" },
    ...(dispute ? [{ key: "dispute", label: "Dispute" }] : []),
    { key: "reviews", label: "Feedback & reviews", disabled: !done },
    { key: "people", label: "People & access" },
    { key: "room", label: "Deal room" },
  ];

  const run = (label, detail, fn) => setBio({ label, detail, fn });
  const submitText = async (type, extra) => { if (await act(type, { dealId: deal.id, ...extra })) { setModal(null); setText(""); setLink(""); } };

  // ---------- tab bodies ----------
  const myTurn = na.who === side || na.who === "both";
  const canReviewContract = ["draft", "negotiating", "signing"].includes(deal.status) && seeTerms && !deal.restricted;
  const overview = (
    <div className="@container">
      <div className="grid grid-cols-1 items-start gap-gutter-lg @min-[800px]:grid-cols-12">
        <div className="flex min-w-0 flex-col gap-gutter-lg @min-[800px]:col-span-8">
          <Card className="flex flex-col gap-gutter-lg p-gutter-xl">
            <h2 className="type-title-lg text-on-surface">Pipeline</h2>
            <Pipeline deal={deal} />
            <div className={cn("flex flex-wrap items-center justify-between gap-gutter-md rounded-lg border border-card-border p-gutter-lg", myTurn ? "bg-periwinkle-container" : "bg-surface-container-low")}>
              <div className="min-w-0 flex-1">
                <p className="type-label-md text-on-surface-variant">{myTurn ? "Your next action" : `Waiting for the ${na.who}`}</p>
                <p className="type-title-md mt-1 text-on-surface">{na.text}</p>
              </div>
              {canReviewContract && <Button variant="highlight" onClick={() => setTab("contract")}>Review contract</Button>}
            </div>
            {canRaise && <Button className="self-start" variant="danger" size="sm" onClick={() => setConfirmDispute(true)}><ShieldAlert size={14} />Raise dispute</Button>}
            {deal.status === "active" && openDispute && <p className="type-body-sm text-on-surface-variant">A dispute is waiting for confirmation. See the Dispute tab.</p>}
            {deal.status === "active" && !elig.ok && !openDispute && <p className="type-body-sm text-on-surface-variant">{elig.reason}</p>}
            {deal.status === "active" && isBrand && allDeliverablesDone(deal) && allReleased(deal) && okTo("DEAL_COMPLETE") && <Button className="self-start" onClick={() => act("DEAL_COMPLETE", { dealId: deal.id })}><Check size={14} />Mark complete</Button>}
          </Card>
          <Card className="p-gutter-xl">
            <h2 className="type-title-lg text-on-surface">Source</h2>
            <p className="type-body-md mt-gutter-sm text-on-surface-variant">Opened from {deal.source.kind} <b className="font-medium text-on-surface">{deal.source.title}</b>. Brief, event and chat details prefill the contract so nothing is re-typed.</p>
          </Card>
        </div>
        <Card className="min-w-0 px-gutter-xl py-gutter-sm @min-[800px]:col-span-4">
          <Row label="Brand">{deal.orgName}, {deal.branch}</Row>
          <Row label="Brand contact">{deal.ownerName}</Row>
          <Row label="Creator">{cr.name}</Row>
          <Row label="Value">{deal.restricted ? <Chip tone="muted">Restricted</Chip> : money(dealTotal(deal))}</Row>
          <Row label="Funding"><Chip tone={FUND_TONE[fs]}>{fs.replace("_", " ")}</Chip></Row>
          <Row label="Next due">{fmtDate(deal.deliverables.filter((d) => !["approved", "rejected"].includes(d.status)).map((d) => d.due).sort()[0] || v.deliverables[0]?.due)}</Row>
        </Card>
      </div>
    </div>
  );

  const chat = !seeChat ? <LockedTab name="Chat" onRequest={() => request("creator.inbox.messages.read", "Chat")} /> : (
    <Card className="flex flex-col overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-gutter-md border-b border-card-border px-gutter-xl py-gutter-lg">
        <div className="min-w-0">
          <h2 className="type-title-lg text-on-surface">Thread</h2>
          <p className="type-body-sm mt-0.5 text-on-surface-variant">The same thread as the Inbox, reused as this deal's Chat tab.</p>
        </div>
        {thread && <Link className="type-label-md inline-flex shrink-0 items-center gap-gutter-xs rounded-full border border-card-border bg-surface-container-low px-gutter-md py-1.5 text-on-surface transition-colors hover:bg-surface-container" to={`${base}/inbox/${thread.id}`}>Open in Inbox<ArrowUpRight size={14} /></Link>}
      </div>
      <div className="relative h-[max(360px,calc(100vh-400px))] bg-surface-container-low">
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-outline-variant opacity-70" style={{ maskImage: PATTERN, maskSize: "180px 180px" }} />
        <div className="relative flex h-full flex-col gap-gutter-lg overflow-y-auto p-gutter-xl">
          {thread?.messages.map((m, i) => (
            <Fragment key={m.id}>
              {dayOf(m) && (i === 0 || dayOf(m) !== dayOf(thread.messages[i - 1])) && <DayPill>{dayOf(m)}</DayPill>}
              <Message m={m} mine={m.from === "me" || m.from === side} />
            </Fragment>
          ))}
        </div>
      </div>
      <form className="border-t border-card-border p-gutter-md" onSubmit={async (e) => { e.preventDefault(); if (thread && text.trim() && (await act("MESSAGE", { threadId: thread.id, text }))) setText(""); }}>
        <div className="flex items-center gap-gutter-sm rounded-full border border-card-border bg-surface-container-low p-1.5 pl-gutter-lg focus-within:border-primary">
          <input className="type-body-md min-w-0 flex-1 bg-transparent text-on-surface outline-none placeholder:text-on-surface-variant" value={text} onChange={(e) => setText(e.target.value)} placeholder="Write a message" aria-label="Write a message" />
          <Button variant="highlight" disabled={!text.trim() || !thread}>Send<SendHorizontal size={15} /></Button>
        </div>
      </form>
    </Card>
  );

  const sigRow = (label, sig, miss) => (
    <div className="flex items-center justify-between rounded-lg border border-card-border bg-surface-container-lowest px-4 py-3 type-body-md">
      <div><p className="type-title-md">{label}</p><p className="type-body-sm text-on-surface-variant">{sig ? `${sig.by} · ${sig.capacity} · ${fmtDate(sig.at)}` : miss}</p></div>
      {sig ? <Chip tone="ok"><Check size={11} />Signed</Chip> : <Chip tone="warn">Pending</Chip>}
    </div>
  );
  const c = deal.contract;
  const contract = deal.restricted ? <Restricted what="The contract terms" /> : !seeTerms ? <LockedTab name="Contract" onRequest={() => request("creator.contracts.terms.view", "Contract terms")} /> : (
    <div className="space-y-gutter-lg">
      <Card>
        <CardHead title={`Version ${v.v}`} sub={`By ${v.by === "brand" ? "the brand" : "the creator"} · ${fmtDate(v.at)}${c.locked ? " · signed snapshot locked" : ""}`} action={<Chip tone={c.locked ? "ok" : "info"}>{c.locked ? "Locked" : STATUS_LABEL[deal.status]}</Chip>} />
        <div className="grid gap-gutter-lg p-5 md:grid-cols-2">
          <div className="space-y-1 type-body-md"><Row label="Total">{inr(v.total)}</Row><Row label="Included revision rounds">{v.rounds}</Row><Row label="Payee">{v.payee}</Row><Row label="Dispute clause">AI mediation, then human review</Row>{v.note && <p className="pt-2 type-body-sm text-on-surface-variant">Note: {v.note}</p>}</div>
          <div>
            <p className="mb-1 type-label-md text-on-surface-variant">Deliverables and milestones</p>
            <ul className="divide-y divide-card-border type-body-md">{v.deliverables.map((d) => { const m = v.milestones.find((x) => x.deliverableId === d.id); return <li key={d.id} className="flex justify-between py-1.5"><span>{d.title}<span className="block type-body-sm text-on-surface-variant">Due {fmtDate(d.due)}</span></span><span className="text-on-surface-variant">{m ? inr(m.amount) : ""}</span></li>; })}</ul>
          </div>
        </div>
        {prev && <div className="border-t border-card-border px-5 py-3"><p className="mb-1 type-label-md text-on-surface-variant">Changes from version {prev.v}</p>{diffVersions(prev, v).length ? <ul className="type-body-md">{diffVersions(prev, v).map(([f, a, b]) => <li key={f}><span className="text-on-surface-variant">{f}:</span> <s className="text-on-surface-variant">{a}</s> → <b>{b}</b></li>)}</ul> : <p className="type-body-md text-on-surface-variant">No term changes.</p>}</div>}
      </Card>

      {deal.status === "draft" && (isBrand ? (
        c.pendingApproval ? <p className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 type-body-md text-warn">Waiting for internal approval. Total {inr(v.total)} is above the drafter's approval limit. Check Approvals.</p> :
        okTo("CONTRACT_SEND") ? <Button onClick={() => setEditTerms(true)}>Edit and send to creator</Button> : <p className="type-body-md text-on-surface-variant">The deal owner finishes this draft.</p>
      ) : <p className="type-body-md text-on-surface-variant">The brand is still preparing the first version.</p>)}

      {deal.status === "negotiating" && (c.turn === side ? (
        <Card className="flex flex-wrap items-center gap-3 p-4">
          <p className="mr-auto type-title-md">{isBrand ? "The creator countered." : "A version is waiting for you."}</p>
          <Button onClick={() => act("CONTRACT_ACCEPT", { dealId: deal.id, label: "Accept contract version" })}>Accept version {v.v}</Button>
          <Button variant="secondary" disabled={!okTo(isBrand ? "CONTRACT_SEND" : "CONTRACT_COUNTER")} onClick={() => setEditTerms(true)}>{isBrand ? "Edit and send a new version" : "Counter with changes"}</Button>
        </Card>
      ) : <p className="type-body-md text-on-surface-variant">Waiting for the {c.turn} to respond to version {v.v}.</p>)}

      {["signing", "pending_funding", "active", "disputed", "completed", "closed"].includes(deal.status) && (
        <div className="space-y-2">
          <p className="type-label-md text-on-surface-variant">Signatures</p>
          {sigRow("Creator", c.signatures.creator, "Not signed yet")}
          {c.signatures.brand.map((s, i) => <div key={i}>{sigRow(i ? "Brand, second signatory" : "Brand, authorized signatory", s, "")}</div>)}
          {!brandSigned(deal) && sigRow(c.signatures.brand.length ? "Brand, second signatory" : "Brand, authorized signatory", null, c.signatures.brand.length ? `Total ${inr(v.total)} is above the first signer's limit. A second signatory is required.` : "Needs an Authorized Signatory within their signing limit")}
          {deal.status === "signing" && (
            <div className="flex gap-2 pt-1">
              {!isBrand && !c.signatures.creator && <Button disabled={!okTo("SIGN_CREATOR")} title={okTo("SIGN_CREATOR") ? "" : A("SIGN_CREATOR").reason} onClick={() => run("Sign the contract", "Your signature binds you to version " + v.v + ".", () => act("SIGN_CREATOR", { dealId: deal.id, label: "Sign the contract" }))}><FileSignature size={14} />Sign as creator</Button>}
              {isBrand && !brandSigned(deal) && <Button disabled={!okTo("SIGN_BRAND") || c.signatures.brand.some((s) => s.by === actor.name)} title={okTo("SIGN_BRAND") ? "" : A("SIGN_BRAND").reason} onClick={() => run("Sign for the brand", `You sign as authorized signatory with a limit of ${inr(actor.limits.signing)}. The capacity is recorded.`, () => act("SIGN_BRAND", { dealId: deal.id }))}><FileSignature size={14} />Sign for the brand</Button>}
            </div>
          )}
        </div>
      )}
      {deal.contract.versions.length > 1 && (
        <Card><CardHead title="Version history" /><ul className="divide-y divide-card-border type-body-md">{[...deal.contract.versions].reverse().map((x) => <li key={x.v} className="flex justify-between px-5 py-2.5"><span>Version {x.v} by {x.by}</span><span className="text-on-surface-variant">{inr(x.total)} · {fmtDate(x.at)}</span></li>)}</ul></Card>
      )}
    </div>
  );

  const deliverables = (!seePay && !isBrand) ? <LockedTab name="Deliverables" onRequest={() => request("creator.deliverables.list.view", "Deliverables")} /> : (
    <div className="space-y-4">
      {deal.status === "pending_funding" || ["draft", "negotiating", "signing"].includes(deal.status) ? <p className="rounded-lg bg-surface-container-low px-4 py-3 type-body-md text-on-surface-variant">Deliverables switch on when the deal is Active: both signatures and a protected payment hold.</p> : null}
      {deal.deliverables.map((d) => (
        <Card key={d.id} className="p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div><p className="type-title-md">{d.title}</p><p className="type-body-sm text-on-surface-variant">Due {fmtDate(d.due)}{d.due && d.due < TODAY && !["approved", "rejected"].includes(d.status) ? " · overdue" : ""} · revision round {d.revisionsUsed} of {v.rounds}</p><p className="mt-1 type-body-sm text-on-surface-variant">Acceptance: {d.criteria}</p></div>
            <Chip tone={DELIV_TONE[d.status]}>{d.status.replace("_", " ")}</Chip>
          </div>
          {d.submissions.map((s) => <p key={s.id} className="mt-3 rounded-lg bg-surface-container-low px-3 py-2 type-body-md"><b>{s.by}</b> submitted <a className="draw text-on-surface" href={s.link} target="_blank" rel="noreferrer">{s.link}</a> {s.note && <span className="text-on-surface-variant">· {s.note}</span>}</p>)}
          {d.comments.map((cm) => <p key={cm.id} className="mt-2 type-body-md text-warn">{cm.by}: {cm.text}</p>)}
          {deal.status === "active" && (
            <div className="mt-4 flex flex-wrap gap-2">
              {!isBrand && d.status === "not_started" && <Button size="sm" variant="secondary" disabled={!okTo("SUBMIT_DELIVERABLE")} onClick={() => act("DELIVERABLE_START", { dealId: deal.id, deliverableId: d.id })}>Start</Button>}
              {!isBrand && ["not_started", "in_progress", "changes_requested"].includes(d.status) && <Button size="sm" disabled={!okTo("SUBMIT_DELIVERABLE")} title={okTo("SUBMIT_DELIVERABLE") ? "" : A("SUBMIT_DELIVERABLE").reason} onClick={() => setModal({ kind: "submit", d })}>{d.status === "changes_requested" ? "Resubmit" : "Submit file or link"}</Button>}
              {isBrand && d.status === "submitted" && okTo("REVIEW_DELIVERABLE") && apiMayReview && <Button size="sm" variant="secondary" onClick={() => act("REVIEW_DELIVERABLE", { dealId: deal.id, deliverableId: d.id, decision: "open" })}>Open review</Button>}
              {isBrand && ["submitted", "under_review"].includes(d.status) && okTo("REVIEW_DELIVERABLE") && apiMayReview && <><Button size="sm" onClick={() => act("REVIEW_DELIVERABLE", { dealId: deal.id, deliverableId: d.id, decision: "approve" })}>Approve</Button><Button size="sm" variant="secondary" onClick={() => setModal({ kind: "changes", d })}>Request changes</Button></>}
              {isBrand && d.status === "approved" && <span className="type-body-sm text-on-surface-variant">Approved by {d.approvedBy}. Release is a separate step in Payments.</span>}
            </div>
          )}
        </Card>
      ))}
      {canRaise && <Button variant="danger" size="sm" onClick={() => setConfirmDispute(true)}><ShieldAlert size={14} />Raise dispute</Button>}
    </div>
  );

  const payments = deal.restricted ? <Restricted what="Payment amounts" /> : (!seePay && !isBrand) ? <LockedTab name="Payments" onRequest={() => request("creator.money.status.view", "Payments")} /> : (
    <div className="space-y-gutter-lg">
      <div className="grid gap-4 sm:grid-cols-4">
        {[["Total", money(dealTotal(deal))], ["Held", money(heldAmount(deal))], ["Released", money(releasedAmount(deal))], ...(deal.money?.refunded ? [["Refunded", money(deal.money.refunded)]] : []), ["Status", <Chip key="s" tone={FUND_TONE[fs]}>{fs.replace("_", " ")}</Chip>]].map(([l, x]) => <Card key={l} className="p-4"><p className="type-body-sm text-on-surface-variant">{l}</p><p className="mt-1 type-title-lg">{x}</p></Card>)}
      </div>
      <Card>
        <CardHead title="Milestones" sub="Each approval releases its linked milestone. Funds go only to the payee named in the signed contract." />
        <ul className="divide-y divide-card-border">
          {milestones(deal).map((m) => {
            const rel = releaseFor(deal, m.id);
            const d = deal.deliverables.find((x) => x.id === m.deliverableId);
            return (
              <li key={m.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5 type-body-md">
                <div className="min-w-0 flex-1"><p className="type-title-md">{m.label}</p><p className="type-body-sm text-on-surface-variant">{money(m.amount)} · {d ? `deliverable ${d.status.replace("_", " ")}` : ""}</p></div>
                <Chip tone={m.funded ? "info" : "muted"}>{m.funded ? "Held" : "Not funded"}</Chip>
                {rel && <Chip tone={rel.status === "released" ? "ok" : rel.status === "awaiting_second" ? "warn" : "info"}>{rel.status === "released" ? "Released" : rel.status === "awaiting_second" ? "Needs second approver" : "Approved, ready to release"}</Chip>}
                {isBrand && rel?.status === "ready" && <Button size="sm" disabled={!okTo("RELEASE") || deal.status !== "active"} title={okTo("RELEASE") ? "" : A("RELEASE").reason} onClick={() => run("Release funds", `Release ${inr(rel.amount)} to the creator's payout account. Above your release limit this goes to a second approver.`, () => act("RELEASE", { dealId: deal.id, milestoneId: m.id }))}>Release</Button>}
                {isBrand && deal.status === "active" && !m.funded && deal.fundMode === "milestone" && okTo("FUND") && <Button size="sm" variant="secondary" onClick={() => run("Fund milestone", `Place a protected hold of ${inr(m.amount)}.`, () => act("FUND", { dealId: deal.id, mode: "milestone", milestoneId: m.id }))}>Fund</Button>}
              </li>
            );
          })}
        </ul>
      </Card>
      {isBrand && deal.status === "pending_funding" && (
        <Card className="p-5">
          <p className="type-title-md">Place the protected payment hold</p>
          <p className="mt-1 type-body-md text-on-surface-variant">The deal turns Active when the hold is in place. Only Finance or an authorized funder can do this.</p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button disabled={!okTo("FUND")} title={okTo("FUND") ? "" : A("FUND").reason} onClick={() => run("Place protected hold", `Hold the full ${inr(dealTotal(deal))}.`, () => act("FUND", { dealId: deal.id, mode: "full" }))}>Hold 100% ({inr(dealTotal(deal))})</Button>
            <Button variant="secondary" disabled={!okTo("FUND")} onClick={() => run("Place protected hold", `Hold the first milestone, ${inr(milestones(deal)[0].amount)}. Fund the rest as work progresses.`, () => act("FUND", { dealId: deal.id, mode: "milestone" }))}>Hold per milestone</Button>
          </div>
          {!okTo("FUND") && <p className="mt-3 type-body-sm text-on-surface-variant">{A("FUND").reason}</p>}
        </Card>
      )}
      {!isBrand && deal.status === "pending_funding" && <p className="rounded-lg bg-surface-container-low px-4 py-3 type-body-md text-on-surface-variant">Waiting for the brand to place the protected payment hold. Work starts when it is in place.</p>}
      <Card className="px-5 py-2"><Row label="Payee">{v.payee}</Row><Row label="Wording">Protected payment hold, released on approval</Row></Card>
    </div>
  );

  const activity = (
    <Card className="divide-y divide-card-border">
      {state.audit.filter((a) => a.dealId === deal.id).map((a) => (
        <div key={a.id} className="px-5 py-3 type-body-md"><p><b>{a.actor}</b> <span className="text-on-surface-variant">({a.role}{a.onBehalfOf ? `, on behalf of ${a.onBehalfOf}` : ""})</span> {a.text}</p><p className="type-body-sm text-on-surface-variant">{new Date(a.t).toLocaleString("en-IN")} · Web</p></div>
      ))}
      {!state.audit.some((a) => a.dealId === deal.id) && <p className="p-5 type-body-md text-on-surface-variant">No activity yet.</p>}
    </Card>
  );

  const disputeTab = dispute && (() => {
    const ai = dispute.ai;
    const myDecision = dispute.decisions[side];
    const open = dispute.apiStatus === "evidence_open";
    const decider = isBrand && ["owner", "brand_manager"].includes(session.person.role);
    return (
      <div className="space-y-gutter-lg">
        <Card className="p-5">
          <div className="flex items-start justify-between gap-3"><div><p className="type-title-md">Dispute {dispute.status === "pending" ? "requested" : "raised"} by the {dispute.side}{DISPUTE_GROUND[dispute.kind] ? ` · ${DISPUTE_GROUND[dispute.kind]}` : ""}</p><p className="mt-1 type-body-md text-on-surface-variant">{dispute.hidden ? "Dispute details are hidden for your scope. The creator can turn them on in Team & Manager." : dispute.reason}</p></div><Chip tone={dispute.status === "resolved" ? "ok" : dispute.status === "pending" ? "warn" : "bad"}>{dispute.apiStatus === "ai_review" ? "AI review" : DISPUTE_LABEL[dispute.status] || dispute.status}</Chip></div>
          {dispute.status === "pending"
            ? <p className="mt-3 type-body-sm text-on-surface-variant">{isBrand ? `Requested by ${dispute.requestedBy || "a colleague"}. An Owner or Brand Manager confirms it in Approvals before the funds freeze.` : "The brand asked for this dispute. It opens, and the funds freeze, once an Owner or Brand Manager at the brand confirms it."}{decider && <> <Link className="draw" to="/brand/approvals">Open Approvals</Link></>}</p>
            : dispute.status !== "resolved" && <p className="mt-3 type-body-sm text-on-surface-variant">Funds are frozen: {money(dispute.amount ?? heldAmount(deal))} held.{open && dispute.closesAt ? ` The evidence window closes ${fmtDate(dispute.closesAt)}.` : ""}</p>}
          <div className="mt-4"><Button size="sm" variant="secondary" onClick={() => exportDealPack(state, deal)}><Download size={14} />Export contract, chat and timeline (PDF)</Button></div>
        </Card>
        {dispute.status === "evidence" && (
          <Card className="p-5">
            <p className="type-title-md mb-3">Evidence and statements</p>
            {dispute.hidden ? <p className="mb-3 type-body-md text-on-surface-variant">Statements are hidden for your scope.</p> : ["brand", "creator"].map((s) => <div key={s} className="mb-3"><p className="type-label-md text-on-surface-variant">{s === "brand" ? "Brand" : "Creator"}</p>{dispute.evidence[s].length ? dispute.evidence[s].map((e) => <p key={e.id} className="type-body-md">{e.text} <span className="type-body-sm text-on-surface-variant">· {e.by}</span></p>) : <p className="type-body-md text-on-surface-variant">Nothing yet.</p>}</div>)}
            {open ? (
              <>
                <div className="flex gap-2"><Input value={evidence} onChange={(e) => setEvidence(e.target.value)} placeholder="Add a statement or evidence note" /><Button variant="secondary" disabled={!evidence.trim() || !okTo("DISPUTE_EVIDENCE")} onClick={async () => { if (await act("DISPUTE_EVIDENCE", { dealId: deal.id, side, text: evidence })) setEvidence(""); }}>Add</Button></div>
                <Button className="mt-4" disabled={!okTo("DISPUTE_AI")} title={okTo("DISPUTE_AI") ? "" : A("DISPUTE_AI").reason} onClick={() => act("DISPUTE_AI", { dealId: deal.id })}>Close evidence window and run the AI mediator</Button>
              </>
            ) : <p className="type-body-md text-on-surface-variant">The evidence window is closed. The AI mediator is reviewing the case.</p>}
          </Card>
        )}
        {ai && (
          <Card className="p-5">
            <p className="type-title-md">AI mediator</p>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">{[["Creator compliance", ai.scores.creator], ["Brand compliance", ai.scores.brand]].map(([l, sc]) => <div key={l}><div className="flex justify-between type-body-md"><span>{l}</span><b>{sc}</b></div><div className="mt-1 h-1.5 rounded-full bg-surface-container-low"><div className="h-full rounded-full bg-primary" style={{ width: `${sc}%` }} /></div></div>)}</div>
            <p className="mt-4 type-body-md">{ai.summary}</p>
            <p className="mt-1 type-body-md text-on-surface-variant">Recommended: {ai.creatorPct}% to the creator ({money(Math.round(ai.amount * ai.creatorPct / 100))}), {100 - ai.creatorPct}% back to the brand. Confidence {ai.confidence}.</p>
            {dispute.status === "recommended" && (
              <div className="mt-4 space-y-2">
                <p className="type-body-sm text-on-surface-variant">Brand: {dispute.decisions.brand === null ? "waiting" : dispute.decisions.brand ? "accepted" : "rejected"} · Creator: {dispute.decisions.creator === null ? "waiting" : dispute.decisions.creator ? "accepted" : "rejected"}</p>
                {myDecision === null ? (
                  <div className="flex gap-2"><Button disabled={!okTo("DISPUTE_DECIDE")} title={okTo("DISPUTE_DECIDE") ? "" : A("DISPUTE_DECIDE").reason} onClick={() => run("Accept the AI outcome", "Accepting is binding when the other side accepts too.", () => act("DISPUTE_DECIDE", { dealId: deal.id, side, accept: true }))}>Accept</Button><Button variant="secondary" disabled={!okTo("DISPUTE_DECIDE")} onClick={() => act("DISPUTE_DECIDE", { dealId: deal.id, side, accept: false })}>Reject</Button></div>
                ) : <p className="type-body-md text-on-surface-variant">You {myDecision ? "accepted" : "rejected"}. Waiting for the other side.</p>}
                {!okTo("DISPUTE_DECIDE") && <p className="type-body-sm text-on-surface-variant">{A("DISPUTE_DECIDE").reason}</p>}
              </div>
            )}
          </Card>
        )}
        {dispute.status === "panel" && <Card className="p-5"><p className="type-title-md">With the human review panel</p><p className="mt-1 type-body-md text-on-surface-variant">Confidence was low, the amount is high, or a side rejected the recommendation. The panel decision is final for both sides.</p>{demoMode && <Button className="mt-4" variant="secondary" disabled={!okTo("DISPUTE_PANEL")} onClick={() => act("DISPUTE_PANEL", { dealId: deal.id })}>Simulate the panel decision (staff)</Button>}</Card>}
        {dispute.status === "resolved" && <Card className="p-5"><p className="type-title-md">Resolved</p><p className="mt-1 type-body-md text-on-surface-variant">{dispute.outcome ? `${money(dispute.outcome.toCreator)} to the creator, ${money(dispute.outcome.toBrand)} back to the brand.` : "The outcome was applied."} Both sides can now leave feedback.</p></Card>}
      </div>
    );
  })();

  // The other side's review stays { hidden: true } until both are in or the window closes.
  const R = deal.reviews;
  const otherSide = side === "brand" ? "creator" : "brand";
  const shown = (s) => !!R[s] && !R[s].hidden;
  const revealed = R.revealed || (shown("brand") && shown("creator"));
  const mine = R[side];
  const reviewCard = (s) => (
    <Card key={s} className="p-5">
      <p className="type-body-sm text-on-surface-variant">{s === "brand" ? "Brand review" : "Creator review"}{shown(s) ? ` · ${R[s].by}` : ""}</p>
      {shown(s) ? <><p className="type-title-md mt-1">{"★".repeat(R[s].rating)}</p><p className="mt-2 type-body-md">{R[s].text}</p></> : <p className="mt-2 type-body-md text-on-surface-variant">Not submitted before the review window closed.</p>}
    </Card>
  );
  const reviews = !done ? <Empty title="Reviews unlock when the deal ends" /> : (
    <div className="space-y-gutter-lg">
      {revealed ? (
        <div className="grid gap-4 sm:grid-cols-2">{["brand", "creator"].map((s) => reviewCard(s))}</div>
      ) : mine ? <Card className="p-5"><p className="type-title-md">Your review is saved</p><p className="mt-1 type-body-md text-on-surface-variant">It is revealed together with the {otherSide === "creator" ? "creator's" : "brand's"} review{R.closesAt ? `, or when the review window closes on ${fmtDate(R.closesAt)}` : ""}. Waiting for the other side.</p></Card> : (
        <Card className="p-5">
          <p className="type-title-md">{isBrand ? "Review the creator" : "Review the brand"}</p>
          {R[otherSide]?.hidden && <p className="mt-1 type-body-sm text-on-surface-variant">The {otherSide} has already submitted a review. Both are revealed when you submit yours.</p>}
          {isBrand && <p className="mt-1 type-body-sm text-on-surface-variant">Reviews belong to the brand and branch. Employee names are never public.</p>}
          <div className="mt-3 flex gap-1">{[1, 2, 3, 4, 5].map((n) => <button key={n} onClick={() => setRating(n)} className={cn("text-xl", n <= rating ? "text-on-surface" : "text-card-border")}>★</button>)}</div>
          <Textarea className="mt-3" value={text} onChange={(e) => setText(e.target.value)} placeholder="How was working together?" />
          <Button className="mt-3" disabled={!text.trim() || !okTo("REVIEW_SUBMIT")} title={okTo("REVIEW_SUBMIT") ? "" : A("REVIEW_SUBMIT").reason} onClick={async () => { if (await act("REVIEW_SUBMIT", { dealId: deal.id, side, rating, text })) setText(""); }}>Submit review</Button>
          {!okTo("REVIEW_SUBMIT") && <p className="mt-2 type-body-sm text-on-surface-variant">{A("REVIEW_SUBMIT").reason}</p>}
        </Card>
      )}
    </div>
  );

  const people = (
    <div className="@container">
      <div className="grid grid-cols-1 items-start gap-gutter-lg @min-[700px]:grid-cols-2">
        <Card className="p-gutter-xl">
          <SideHead icon={Building2} tone="bg-periwinkle-container text-on-periwinkle-container" title="Brand side" />
          <Row label="Organization">{deal.orgName}, {deal.branch}</Row>
          <Row label="Deal owner">{deal.ownerName && <Person name={deal.ownerName} dark />}</Row>
          <Row label="Named backup">{deal.backupName}</Row>
          <Row label="Signatories">{c.signatures.brand.length ? c.signatures.brand.map((s) => s.by).join(", ") : <Chip tone="muted">Not signed yet</Chip>}</Row>
        </Card>
        <Card className="p-gutter-xl">
          <SideHead icon={User} tone="bg-info-container text-on-info-container" title="Creator side" />
          <Row label="Creator"><Person name={cr.name} /></Row>
          <Row label="Payee (read-only)"><span className="inline-flex items-center gap-gutter-xs"><ShieldCheck size={15} className="shrink-0" />{v.payee}</span></Row>
          {state.creatorSettings.managers.filter((m) => m.status === "active").map((m) => <Row key={m.key} label="Manager">{m.name} <Chip tone="accent">Authorized by creator</Chip>{!isBrand && <span className="type-body-sm block text-on-surface-variant">{m.role}{m.toggles.delegatedSigning ? `, delegated signing to ${inr(m.toggles.signCap)}` : ""}{m.toggles.askFirst ? ", ask first" : ""}</span>}</Row>)}
        </Card>
      </div>
    </div>
  );

  const room = <DealRoom dealId={deal.id} />;
  const body = { overview, chat, contract, deliverables, payments, activity, dispute: disputeTab && <>{isBrand && <Link to={`${base}/deals/${deal.id}/dispute`} className="mb-3 inline-block type-title-md text-on-surface">Evidence files and dispute pack</Link>}{disputeTab}</>, reviews, people, room }[tab];
  return (
    <>
      <ShellTitle>
        <Link to={`${base}/deals`} className="type-label-md inline-flex items-center gap-gutter-xs rounded-full border border-card-border bg-surface-container-lowest px-gutter-md py-1.5 text-on-surface transition-colors hover:bg-surface-container-low"><ArrowLeft size={14} />Deals</Link>
      </ShellTitle>
      <header className="mb-gutter-lg flex flex-wrap items-center justify-between gap-gutter-md">
        <div className="flex min-w-0 items-center gap-gutter-md">
          <Avatar name={(isBrand ? cr.name : deal.orgName) || deal.title} size={48} className="border-transparent bg-periwinkle-container text-on-periwinkle-container" />
          <div className="min-w-0">
            <h1 className="type-headline-lg text-balance text-on-surface">{deal.title}</h1>
            <p className="type-body-md mt-0.5 text-on-surface-variant tabular-nums">{`${deal.number || deal.id} · ${isBrand ? cr.name : deal.orgName} · ${deal.branch}`}</p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-gutter-sm">
          {deal.confidential && <Chip tone="warn">Confidential</Chip>}
          <StatusDot status={deal.status} focusable />
        </div>
      </header>
      <Tabs value={tab} onChange={setTab} tabs={tabs} size="sm" className="[&_[role=tablist]]:flex-wrap [&_[role=tablist]]:rounded-xl" />
      {body}

      <Modal open={editTerms} onClose={() => setEditTerms(false)} wide title={isBrand ? "Edit contract terms" : "Counter with changes"}>
        <TermsForm initial={{ ...v }} submitLabel={isBrand ? "Send to the creator" : "Send counter"} onCancel={() => setEditTerms(false)} hint={isBrand ? `Above ${inr(actor.limits?.approval)} your version goes to internal approval first.` : "Change a term and send it back. The field-level diff is shown to the brand."}
          onSubmit={async (terms) => { if (await act(isBrand ? "CONTRACT_SEND" : "CONTRACT_COUNTER", { dealId: deal.id, terms })) setEditTerms(false); }} />
      </Modal>
      <Modal open={modal?.kind === "submit"} onClose={() => setModal(null)} title={`Submit: ${modal?.d?.title}`} footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button disabled={!link.trim()} onClick={() => submitText("SUBMIT_DELIVERABLE", { deliverableId: modal.d.id, link, note: text, label: `Submit ${modal.d.title}` })}>Submit</Button></>}>
        <div className="space-y-3"><Field label="File or link"><Input value={link} onChange={(e) => setLink(e.target.value)} placeholder="https://" /></Field><Field label="Note"><Textarea value={text} onChange={(e) => setText(e.target.value)} /></Field></div>
      </Modal>
      <Modal open={modal?.kind === "changes"} onClose={() => setModal(null)} title={`Request changes: ${modal?.d?.title}`} footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={() => submitText("REVIEW_DELIVERABLE", { deliverableId: modal.d.id, decision: "changes", comment: text })}>Send</Button></>}>
        <Field label="What should change?" hint={`Round ${modal?.d?.revisionsUsed + 1} of ${v.rounds}.`}><Textarea value={text} onChange={(e) => setText(e.target.value)} /></Field>
      </Modal>
      <ConfirmRaise open={confirmDispute} onClose={() => setConfirmDispute(false)} reason={elig.reason} onSubmit={async (reason) => { if (await act("DISPUTE_RAISE", { dealId: deal.id, reason })) { setTab("dispute"); return true; } return false; }} />
      <Biometric open={!!bio} onClose={() => setBio(null)} title={bio?.label} detail={bio?.detail} onConfirm={() => bio?.fn()} />
    </>
  );
}

function ConfirmRaise({ open, onClose, reason, onSubmit }) {
  const [t, setT] = useState("");
  return (
    <Modal open={open} onClose={onClose} title="Raise a dispute" footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant="danger" disabled={!t.trim()} onClick={async () => { if (await onSubmit(t)) { onClose(); setT(""); } }}>Raise dispute</Button></>}>
      <p className="mb-3 type-body-md text-on-surface-variant">Raising a dispute freezes the funds and opens an evidence window. Eligible because: {reason}.</p>
      <Field label="What went wrong?"><Textarea value={t} onChange={(e) => setT(e.target.value)} /></Field>
    </Modal>
  );
}
