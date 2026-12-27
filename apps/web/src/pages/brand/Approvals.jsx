import { useState } from "react";
import { Link } from "react-router-dom";
import { useApp } from "../../store.jsx";
import { fmtDate, inr } from "../../lib/data.js";
import { canAny, canDecideApproval } from "../../lib/perms.js";
import ApprovalPolicy from "../../features/company-ops/ApprovalPolicy.jsx";
import { brandScope } from "../../lib/scope.js";
import { Biometric, Button, Card, Chip, Empty, PageHeader, Tabs } from "../../components/ui.jsx";
import { StatusChip } from "../../components/bits.jsx";

const TYPE = { publish: "Publish", contract: "Contract", release: "Release", handoff: "Handoff", dispute: "Dispute" };

export default function Approvals() {
  const { state, session, act } = useApp();
  const [tab, setTab] = useState("pending");
  const [bio, setBio] = useState(null);
  const all = brandScope(state, session).approvals;
  const list = all.filter((a) => (tab === "pending" ? a.status === "pending" : a.status !== "pending"));
  const showPolicy = canAny(session, ["org.approvals.queue.view", "org.approvals.policy.edit"]);
  const decide = (a, approve) => act("APPROVAL_DECIDE", { approvalId: a.id, approve });
  return (
    <>
      <PageHeader title="Approvals" />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "pending", label: "Pending", count: all.filter((a) => a.status === "pending").length }, { key: "done", label: "Decided" }, ...(showPolicy ? [{ key: "policy", label: "Policy" }] : [])]} />
      {tab === "policy" ? <ApprovalPolicy session={session} /> : list.length === 0 ? <Empty title={tab === "pending" ? "Nothing waiting" : "No decisions yet"} /> : (
        <Card className="divide-y divide-card-border overflow-hidden">
          {list.map((a) => {
            const can = canDecideApproval(state, session, a);
            return (
              <div key={a.id} className="flex flex-wrap items-center gap-gutter-md px-gutter-xl py-gutter-lg">
                <div className="min-w-0 flex-1">
                  <p className="type-title-md flex flex-wrap items-center gap-gutter-sm"><Chip tone="accent">{TYPE[a.type]}</Chip>{a.title}</p>
                  <p className="type-body-md mt-1 text-on-surface-variant">{a.detail}</p>
                  <p className="type-body-sm mt-1 text-on-surface-variant">Requested by {a.requesterName}{a.branch ? `, ${a.branch}` : ""} · {fmtDate(a.at)}{a.amount ? ` · ${inr(a.amount)}` : ""}{a.decidedBy ? ` · ${a.status} by ${a.decidedBy}` : ""}</p>
                </div>
                {a.type === "dispute" && a.dealId && canAny(session, ["org.disputes.details.view"]) && <Link className="type-label-lg inline-flex h-8 items-center rounded-full px-gutter-md text-on-surface underline underline-offset-4 hover:bg-surface-container-low" to={`/brand/deals/${a.dealId}/dispute`}>Evidence</Link>}
                {a.status !== "pending" && <StatusChip status={a.status} />}
                {a.status === "pending" && (can ? (
                  <><Button size="sm" onClick={() => (["release", "dispute"].includes(a.type) ? setBio(a) : decide(a, true))}>Approve</Button><Button size="sm" variant="secondary" onClick={() => decide(a, false)}>Reject</Button></>
                ) : <span className="type-body-sm text-on-surface-variant">{a.requesterId === session.person.id ? "Waiting for an approver" : "Not yours to decide"}</span>)}
              </div>
            );
          })}
        </Card>
      )}
      <p className="type-body-sm mt-gutter-lg text-on-surface-variant">Spend, publish, signing, release and handoff requests. You see what your role can decide, and what you asked for.</p>
      <Biometric open={!!bio} onClose={() => setBio(null)} title="Confirm with biometrics" detail={bio?.type === "release" ? `Second approval to release ${inr(bio?.amount)}.` : "Confirming a dispute freezes the funds."} onConfirm={() => decide(bio, true)} />
    </>
  );
}
