import { useState } from "react";
import { Flag, MessageSquareReply, Star } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../messaging/api.js";
import { Button, Card, CardHead, Chip, Empty, Field, Modal, Select, Textarea } from "../../components/ui.jsx";
import { ErrorState, FormError, NoAccess, Skeleton, useResource } from "../team/common.jsx";
import { canAny } from "../../lib/perms.js";
import { day, failure } from "./api.js";

const Stars = ({ n }) => <span className="inline-flex items-center gap-0.5 text-amber-500" aria-label={`${n} out of 5`}>{Array.from({ length: 5 }, (_, i) => <Star key={i} size={13} fill={i < n ? "currentColor" : "none"} />)}</span>;

// Reviews creators left for the company (revealed only), with a public reply and abuse report. The reply and report
// window is the company's review window in days, counted from the reveal. Reviews belong to the company and branch.
export default function ReceivedReviews({ session }) {
  const orgId = session.orgId;
  const base = `/organizations/${orgId}/reviews`;
  const canView = canAny(session, ["org.reviews.received.view"]);
  const res = useResource(() => (canView ? api(base) : Promise.resolve(null)), [base, canView]);
  const waiting = useResource(() => (canAny(session, ["org.reviews.review.draft"]) ? api(base + "/awaiting") : Promise.resolve(null)), [base]);
  const [dialog, setDialog] = useState(null);
  const [text, setText] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  if (!canView && !canAny(session, ["org.reviews.review.draft"])) return <NoAccess text="Your role cannot see reviews." />;
  const close = () => { setDialog(null); setText(""); setReason(""); setError(null); };
  const submit = async () => {
    setBusy(true); setError(null);
    try {
      if (dialog.kind === "reply") await api(`${base}/${dialog.review.id}/reply`, "PUT", { body: text });
      else await api(`${base}/${dialog.review.id}/report`, "POST", { reason_code: reason, ...(text.trim() ? { details: text } : {}) });
      close(); res.retry();
    } catch (e) { setError(failure(e)); } finally { setBusy(false); }
  };

  return (
    <div className="soft-load space-y-gutter-lg">
      {waiting.data?.awaiting?.length > 0 && (
        <Card>
          <CardHead title="Waiting for your review" sub={`You have ${waiting.data.window_days} days after a deal ends. Reviews are shown together once both sides have written, or when the window closes.`} />
          <ul className="divide-y divide-card-border">
            {waiting.data.awaiting.map((d) => (
              <li key={d.id} className="type-body-md flex flex-wrap items-center gap-gutter-md px-gutter-xl py-gutter-md text-on-surface">
                <span className="min-w-0 flex-1"><b>{d.title}</b> <span className="text-on-surface-variant">with {d.creator_name}, until {day(d.closes_at)}</span></span>
                {d.can_submit ? <Link className="underline underline-offset-2" to={`/brand/deals/${d.id}`}>Write the review</Link> : <Chip tone="muted">You can draft, not submit</Chip>}
              </li>
            ))}
          </ul>
        </Card>
      )}
      {!canView ? <NoAccess text="Your role cannot see received reviews." /> : res.loading && !res.data ? <Skeleton rows={3} /> : res.error ? <ErrorState what="reviews" error={res.error} onRetry={res.retry} /> : (
        res.data.reviews.length === 0 ? <Empty title="No reviews yet" text="Creator reviews appear here after both sides have written, or when the review window closes." /> : (
          <div className="space-y-gutter-md">
            {res.data.reviews.map((r) => (
              <Card key={r.id} className="p-gutter-xl">
                <div className="type-body-md flex flex-wrap items-center gap-gutter-sm text-on-surface"><Stars n={r.rating} /><b className="type-title-md">{r.creator_name}</b><span className="text-on-surface-variant">on {r.deal_title}{r.branch ? `, ${r.branch}` : ""} · {day(r.submitted_at)}</span>
                  {r.report_status && <Chip tone="warn">Reported ({r.report_status})</Chip>}</div>
                <p className="type-body-md mt-gutter-sm whitespace-pre-wrap text-on-surface">{r.body}</p>
                {r.reply_body && <div className="type-body-md mt-gutter-md rounded-lg bg-surface-container-low p-gutter-md text-on-surface"><p className="type-label-md text-on-surface-variant">Public reply from the company · {day(r.reply_updated_at)}</p><p className="mt-1 whitespace-pre-wrap">{r.reply_body}</p></div>}
                <div className="mt-gutter-md flex flex-wrap items-center gap-gutter-sm">
                  {r.can_reply && <Button size="sm" variant="secondary" onClick={() => { setText(r.reply_body || ""); setDialog({ kind: "reply", review: r }); }}><MessageSquareReply size={14} />{r.reply_body ? "Edit reply" : "Reply publicly"}</Button>}
                  {r.can_report && <Button size="sm" variant="secondary" onClick={() => setDialog({ kind: "report", review: r })}><Flag size={14} />Report abuse</Button>}
                  <span className="type-body-sm text-on-surface-variant">{r.window_open ? `You can reply or report until ${day(r.window_closes_at)}.` : `The ${res.data.window_days}-day window closed ${day(r.window_closes_at)}.`}</span>
                </div>
              </Card>
            ))}
          </div>
        )
      )}
      <Modal open={!!dialog} onClose={close} title={dialog?.kind === "reply" ? "Reply publicly" : "Report abuse"}
        footer={<><Button variant="secondary" onClick={close}>Cancel</Button><Button disabled={busy || !(dialog?.kind === "reply" ? text.trim() : reason)} onClick={submit}>{dialog?.kind === "reply" ? "Post reply" : "Send report"}</Button></>}>
        <div className="space-y-3">
          {dialog?.kind === "reply" ? <p className="type-body-md text-on-surface-variant">Everyone who sees the review sees this reply, signed by the company. It never names you.</p> : (
            <Field label="Reason"><Select value={reason} onChange={(e) => setReason(e.target.value)}><option value="">Choose a reason</option>{res.data?.report_reasons.map((x) => <option key={x.code} value={x.code}>{x.label}</option>)}</Select></Field>
          )}
          <Field label={dialog?.kind === "reply" ? "Reply" : "Details (optional)"}><Textarea value={text} onChange={(e) => setText(e.target.value)} /></Field>
          <FormError error={error} />
        </div>
      </Modal>
    </div>
  );
}
