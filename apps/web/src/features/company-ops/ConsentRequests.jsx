import { useState } from "react";
import { api } from "../messaging/api.js";
import { Button, Card, CardHead } from "../../components/ui.jsx";
import { ErrorState, FormError, useResource } from "../team/common.jsx";

// A brand's case study that names this creator is published only after the creator agrees.
export default function ConsentRequests({ creatorId }) {
  const path = `/creators/${creatorId}/portfolio-consents`;
  const res = useResource(() => api(path), [path]);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState("");

  if (res.error) return <ErrorState what="case study requests" error={res.error} onRetry={res.retry} />;
  const requests = res.data?.requests || [];
  if (!requests.length) return null;

  const answer = async (id, decision) => {
    setBusy(id);
    setError(null);
    try {
      await api(`${path}/${id}`, "POST", { decision });
      await res.retry();
    } catch (e) {
      setError(e);
    }
    setBusy("");
  };

  return (
    <Card className="mb-gutter-xl overflow-hidden">
      <CardHead title="Case study requests" sub="Brands publish these only if you agree." />
      <div className="divide-y divide-card-border">
        {requests.map((r) => (
          <div key={r.id} className="type-body-md space-y-gutter-sm px-gutter-xl py-gutter-lg">
            <p><b>{r.organization_name}</b>: {r.draft_title || r.title}</p>
            {(r.draft_body || r.body) && <p className="text-on-surface-variant">{r.draft_body || r.body}</p>}
            <div className="flex gap-gutter-sm">
              <Button size="sm" disabled={busy === r.id} onClick={() => answer(r.id, "granted")}>Allow</Button>
              <Button size="sm" variant="secondary" disabled={busy === r.id} onClick={() => answer(r.id, "declined")}>Refuse</Button>
            </div>
          </div>
        ))}
        {error && <div className="px-gutter-xl py-gutter-sm"><FormError error={error} /></div>}
      </div>
    </Card>
  );
}
