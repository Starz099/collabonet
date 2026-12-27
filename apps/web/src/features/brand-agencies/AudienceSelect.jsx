import { useState } from "react";
import { useApp } from "../../store.jsx";
import { can } from "../../lib/perms.js";
import { Card, Field, Select } from "../../components/ui.jsx";
import { ActionError, useAction } from "../agency/StateViews.jsx";
import { brandAgencyApi } from "./api.js";
import { AUDIENCES, PERM, audienceBody, audienceHelp } from "./model.js";

// "Who can see this brief". Hidden unless the role holds org.agencies.brief.set_access. The API checks it again.
export default function AudienceSelect({ brief }) {
  const { session } = useApp();
  const [value, setValue] = useState(brief.audience || "open");
  const [saved, setSaved] = useState(false);
  const act = useAction();
  if (!can(session, PERM.setAccess)) return null;
  const change = async (next) => {
    const previous = value;
    setValue(next); setSaved(false);
    const ok = await act.run(async () => { await brandAgencyApi.setAudience(session.orgId, brief.id, audienceBody(next)); });
    if (ok) setSaved(true); else setValue(previous);
  };
  return (
    <Card className="mb-gutter-xl space-y-gutter-sm p-gutter-xl" data-testid="audience">
      <Field label="Who can see this brief">
        <Select className="min-h-10" value={value} disabled={act.busy} onChange={(e) => change(e.target.value)}>
          {AUDIENCES.map((a) => <option key={a.value} value={a.value}>{a.label}</option>)}
        </Select>
      </Field>
      <p className="type-body-md text-on-surface" aria-live="polite">{audienceHelp(value)}{saved ? " Saved." : ""}</p>
      <ul className="type-body-sm space-y-0.5 text-on-surface-variant">{AUDIENCES.map((a) => <li key={a.value}><strong>{a.label}:</strong> {a.help}</li>)}</ul>
      <ActionError error={act.error} />
    </Card>
  );
}
