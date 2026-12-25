// The invited person's side of a personal manager invite (flow v3 section 6.4): GET /me/manager-invites,
// then accept or decline. Accepting adds the creator's workspace to the account's workspace switcher.
import { useCallback, useEffect, useState } from "react";
import { api } from "../messaging/api.js";
import { useAuth } from "../account/AuthContext.jsx";
import { fmtDate } from "../../lib/data.js";
import { Button, Card, Chip, Empty } from "../../components/ui.jsx";
import { groupLocked } from "./model.js";

export default function ManagerInvites({ onAccepted, compact = false }) {
  const auth = useAuth();
  const [invites, setInvites] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const load = useCallback(() => {
    setError("");
    return api("/me/manager-invites").then((r) => setInvites(r.invites)).catch((e) => { setInvites([]); setError(e.message || "Could not load your invites."); });
  }, []);
  useEffect(() => { load(); }, [load]);

  const answer = async (invite, decision) => {
    setBusy(invite.id + decision); setError("");
    try {
      const result = await api(`/me/manager-invites/${invite.id}/${decision}`, "POST", {});
      setInvites((list) => list.filter((i) => i.id !== invite.id));
      if (decision === "accept") onAccepted?.(result);
      // Reload the account so the new creator workspace shows in the switcher and the badge clears.
      await auth?.refresh?.({ restart: true });
    } catch (e) {
      setError(e.message || "That did not work. Try again.");
      load();
    } finally { setBusy(""); }
  };

  if (invites === null) return <p className="text-sm text-muted">Loading your manager invites…</p>;
  return (
    <div className="space-y-3">
      {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-bad">{error} <button className="ml-1 underline" onClick={load}>Retry</button></p>}
      {invites.length === 0 ? (!compact && <Empty title="No manager invites" text="When a creator invites you to manage their profile, the invite shows here." />) : invites.map((i) => (
        <Card key={i.id} className="p-4" data-testid="manager-invite">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="font-medium">Manage {i.creator_name}{i.creator_handle ? <span className="ml-1 text-sm font-normal text-muted">@{i.creator_handle}</span> : null}</p>
              <p className="text-xs text-muted">Invited by {i.invited_by_name} · {fmtDate(i.invited_at)}{i.invite_expires_at ? ` · answer by ${fmtDate(i.invite_expires_at)}` : ""}</p>
            </div>
            <div className="flex gap-2">
              <Button size="sm" disabled={!!busy} onClick={() => answer(i, "accept")}>{busy === i.id + "accept" ? "Accepting…" : "Accept"}</Button>
              <Button size="sm" variant="secondary" disabled={!!busy} onClick={() => answer(i, "decline")}>Decline</Button>
            </div>
          </div>
          <div className="mt-3 flex flex-wrap gap-2 text-xs">
            <Chip tone="accent">Role: {i.role}</Chip>
            {i.ask_me_first && <Chip tone="warn">Ask me first: binding actions wait for {i.creator_name}</Chip>}
            {i.delegated_signing_enabled && <Chip tone="info">Delegated signing up to {i.delegated_signing_cap} {i.delegated_signing_currency}</Chip>}
            {i.access_ends_at && <Chip>Access ends {fmtDate(i.access_ends_at)}</Chip>}
          </div>
          <details className="mt-3 text-sm" open={!compact}>
            <summary className="cursor-pointer text-xs font-medium text-muted">What this role can do ({i.permissions.length})</summary>
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              {groupLocked(i.permissions).map((g) => (
                <div key={g.module}><p className="text-[11px] font-semibold uppercase tracking-wide text-faint">{g.label}</p><p className="text-[13px]">{g.items.map((p) => p.label).join(", ")}</p></div>
              ))}
            </div>
          </details>
        </Card>
      ))}
    </div>
  );
}
