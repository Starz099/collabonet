import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { api } from "../../features/messaging/api.js";
import { useApp } from "../../store.jsx";
import DisputeEvidence from "../../features/company-ops/DisputeEvidence.jsx";
import { day } from "../../features/company-ops/api.js";
import { ErrorState, Skeleton, useResource } from "../../features/team/common.jsx";
import { Card, Chip, Empty, PageHeader, Row } from "../../components/ui.jsx";

const STATUS = { pending_confirmation: "Waiting for confirmation", evidence_open: "Evidence window open", ai_review: "Mediator reviewing",
  awaiting_responses: "Recommendation sent", panel_review: "With the review panel", resolved: "Resolved", cancelled: "Cancelled" };

// One dispute's evidence and pack, opened from the deal or from an approval request.
export default function DisputeRoom() {
  const { id } = useParams();
  const { session } = useApp();
  const res = useResource(() => api(`/deals/${id}/workspace`), [id]);
  const back = `/brand/deals/${id}`;
  if (res.loading && !res.data) return <Skeleton rows={4} />;
  if (res.error) return <ErrorState what="the dispute" error={res.error} onRetry={res.retry} />;
  const dispute = res.data.dispute;
  if (!dispute) return <Empty title="No dispute on this deal" action={<Link className="type-label-lg text-primary underline" to={back}>Back to the deal</Link>} />;
  const open = dispute.status === "evidence_open" && !!dispute.evidence_closes_at && new Date(dispute.evidence_closes_at) > new Date();
  return (
    <>
      <PageHeader title="Dispute" sub={res.data.title} back={<Link className="type-label-md mb-gutter-sm inline-flex items-center gap-gutter-xs rounded-full border border-card-border bg-surface-container-lowest px-gutter-md py-1.5 text-on-surface transition-colors duration-state-change hover:bg-surface-container-low" to={back}><ArrowLeft size={14} aria-hidden="true" />Back to the deal</Link>} />
      <div className="space-y-gutter-lg">
        <Card className="bg-surface-container-lowest px-gutter-xl py-gutter-xs">
          <Row label="Stage"><Chip tone={dispute.status === "resolved" ? "ok" : "warn"}>{STATUS[dispute.status] || dispute.status}</Chip></Row>
          <Row label="Raised by">{dispute.raised_by_party === "brand" ? "The company" : "The creator"}, {dispute.requested_by_name}</Row>
          {dispute.evidence_closes_at && <Row label="Evidence window closes">{day(dispute.evidence_closes_at)}</Row>}
          {dispute.can_view_details && dispute.summary && <Row label="Opening statement">{dispute.summary}</Row>}
        </Card>
        {dispute.can_view_details ? <DisputeEvidence session={session} dealId={id} disputeId={dispute.id} open={open} /> : <Empty title="Details are hidden for your role" />}
      </div>
    </>
  );
}
