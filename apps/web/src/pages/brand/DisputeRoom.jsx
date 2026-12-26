import { Link, useParams } from "react-router-dom";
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
  if (!dispute) return <Empty title="No dispute on this deal" action={<Link className="text-accent" to={back}>Back to the deal</Link>} />;
  const open = dispute.status === "evidence_open" && !!dispute.evidence_closes_at && new Date(dispute.evidence_closes_at) > new Date();
  return (
    <>
      <PageHeader title="Dispute" sub={res.data.title} back={<Link className="mb-2 inline-block text-sm text-accent" to={back}>Back to the deal</Link>} />
      <div className="space-y-6">
        <Card className="divide-y divide-line px-5 py-2">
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
