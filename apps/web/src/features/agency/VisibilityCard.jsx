import { useEffect, useRef, useState } from "react";
import { Lock } from "lucide-react";
import { Card, CardHead, Empty, Toggle } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { creatorAgencyApi } from "./api.js";
import { applyToggle, disabledHint, isSwitchDisabled } from "./model.js";
import { Resource } from "./StateViews.jsx";

function Body({ creatorId, data }) {
  const [view, setView] = useState(data);
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState({});
  const latest = useRef(data);
  useEffect(() => { setView(data); latest.current = data; }, [data]);
  const commit = (next) => { latest.current = next; setView(next); };

  const change = async (key, value) => {
    const before = latest.current;
    setErrors((e) => ({ ...e, [key]: "" }));
    setBusy((b) => ({ ...b, [key]: true }));
    commit({ ...before, switches: applyToggle(before.switches, key, value) });
    try {
      commit(await creatorAgencyApi.setVisibility(creatorId, { [key]: value }));
    } catch (error) {
      commit(before);
      setErrors((e) => ({ ...e, [key]: error?.message || "Could not save. Try again." }));
    } finally {
      setBusy((b) => ({ ...b, [key]: false }));
    }
  };

  if (!view.representation_id) return <Empty title="You do not work with an agency, so there is nothing to share" text="If you start working with an agency, you choose here what it can see." />;
  return (
    <>
      <ul className="divide-y divide-line" data-testid="visibility-switches">
        {view.switches.map((sw) => {
          const disabled = isSwitchDisabled(view.switches, sw);
          const hint = disabledHint(view.switches, sw);
          return (
            <li key={sw.key} className="space-y-1 px-4 py-4 sm:px-5" data-testid={`switch-${sw.key}`}>
              <div className="flex items-start gap-3">
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{sw.label}</p>
                  <p className="text-sm text-muted">Shows: {sw.shows}</p>
                  <p className="text-sm text-muted">Never includes: {sw.never_includes}</p>
                </div>
                <span className="grid min-h-10 min-w-10 place-items-center"><Toggle checked={!!sw.enabled} disabled={disabled || !!busy[sw.key]} onChange={(v) => change(sw.key, v)} /></span>
              </div>
              {hint && <p className="text-xs text-muted">{hint}</p>}
              {errors[sw.key] && <p role="alert" className="text-sm text-bad">{errors[sw.key]}</p>}
            </li>
          );
        })}
      </ul>
      {view.confidential_deals?.length > 0 && (
        <div className="space-y-2 border-t border-line px-4 py-4 sm:px-5" data-testid="confidential-deals">
          <p className="flex items-start gap-2 text-sm"><Lock size={14} className="mt-0.5 shrink-0 text-muted" /><span>The brand marked these contracts confidential, so the agency does not see their terms or amounts.</span></p>
          <ul className="space-y-1 text-sm text-muted">{view.confidential_deals.map((d) => <li key={d.id}>{d.title} ({d.brand_name})</li>)}</ul>
        </div>
      )}
      <p className="border-t border-line px-4 py-3 text-xs text-muted sm:px-5">Chat, payout details, tax and identity are never shared with an agency.</p>
    </>
  );
}

export default function VisibilityCard({ creatorId }) {
  const res = useResource(() => creatorAgencyApi.visibility(creatorId), [creatorId]);
  const name = res.data?.agency_name;
  return (
    <Card>
      <CardHead title={name ? `What ${name} can see` : "What your agency can see"} sub="Everything starts off. Changes save as soon as you flip a switch." />
      <Resource res={res} what="what your agency can see">{(d) => <Body creatorId={creatorId} data={d} />}</Resource>
    </Card>
  );
}
