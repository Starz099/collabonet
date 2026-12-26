import { useState } from "react";
import { Link } from "react-router-dom";
import { Globe, MessageSquare, Search } from "lucide-react";
import { Button, Card, Chip, Input } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { canAny } from "../../lib/perms.js";
import { brandsApi } from "./campaigns-api.js";
import { canApproach, linkSummary } from "./campaigns-model.js";
import { Res } from "./campaigns-states.jsx";
import { ApproachDialog, LeadDialog } from "./brands-dialogs.jsx";
import { fmtDay, humanize } from "./model.js";
import { ActionError, useAction } from "./StateViews.jsx";

const TONE = { requested: "warn", linked: "ok", declined: "bad", ended: "muted" };

function BrandCard({ brand, orgId, can, cooldownDays, onChanged }) {
  const [dialog, setDialog] = useState(null);
  const withdraw = useAction();
  const link = brand.link;
  const summary = linkSummary(link, fmtDay);
  return (
    <Card className="space-y-3 p-4" data-testid="brand-card">
      <div className="flex flex-wrap items-start gap-2">
        <div className="min-w-0 flex-1">
          <h3 className="break-words font-semibold">{brand.name}</h3>
          <p className="text-sm text-muted">{[brand.industry, brand.tagline].filter(Boolean).join(" · ")}</p>
        </div>
        {link && <Chip tone={TONE[link.status] || "muted"}>{humanize(link.status)}</Chip>}
      </div>
      {brand.description && <p className="line-clamp-3 break-words text-sm">{brand.description}</p>}
      {brand.website_url && <a className="inline-flex min-h-10 items-center gap-1 break-all text-sm text-accent" href={brand.website_url} target="_blank" rel="noreferrer"><Globe size={13} />{brand.website_url}</a>}
      {summary?.text && <p className="text-sm text-muted">{summary.text}</p>}
      <ActionError error={withdraw.error} />
      <div className="flex flex-wrap gap-2">
        {can.approach && canApproach(brand) && <Button className="min-h-10" onClick={() => setDialog("approach")}>Approach</Button>}
        {can.withdraw && link?.status === "requested" && <Button className="min-h-10" variant="secondary" disabled={withdraw.busy} onClick={() => withdraw.run(async () => { await brandsApi.withdraw(orgId, link.id); onChanged(); })}>{withdraw.busy ? "Withdrawing…" : "Withdraw"}</Button>}
        {can.lead && link && ["requested", "linked"].includes(link.status) && <Button className="min-h-10" variant="secondary" onClick={() => setDialog("lead")}>Change lead</Button>}
        {link?.status === "linked" && link.thread_id && <Link className="inline-flex min-h-10 items-center gap-1 text-sm text-accent" to={`/agency/inbox/${link.thread_id}`}><MessageSquare size={14} />Message</Link>}
      </div>
      {dialog === "approach" && <ApproachDialog orgId={orgId} brand={brand} cooldownDays={cooldownDays} onClose={() => setDialog(null)} onSent={onChanged} />}
      {dialog === "lead" && <LeadDialog orgId={orgId} link={link} brandName={brand.name} onClose={() => setDialog(null)} onDone={onChanged} />}
    </Card>
  );
}

export default function BrandsList({ orgId, session }) {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const res = useResource(() => brandsApi.directory(orgId, { q: term }), [orgId, term]);
  const can = {
    approach: canAny(session, ["org.brands.approach.send"]),
    withdraw: canAny(session, ["org.brands.approach.withdraw"]),
    lead: canAny(session, ["org.brands.lead.change"]),
  };
  return (
    <div className="space-y-4">
      <form className="flex flex-wrap items-center gap-2" role="search" onSubmit={(e) => { e.preventDefault(); setTerm(q.trim()); }}>
        <div className="relative min-w-0 flex-1 basis-56">
          <Search size={14} className="absolute left-3 top-3 text-faint" />
          <Input className="h-10 w-full pl-9" aria-label="Search brands" placeholder="Search brands by name" value={q} maxLength={80} onChange={(e) => setQ(e.target.value)} />
        </div>
        <Button className="min-h-10" type="submit" variant="secondary">Search</Button>
      </form>
      <Res res={res} what="the brand directory" isEmpty={(d) => !d.brands.length}
        empty={{ title: term ? "No brands match your search" : "No brands to approach yet", text: "Brands that accept agency approaches appear here." }}>
        {(d) => <div className="grid gap-3 lg:grid-cols-2">{d.brands.map((b) => <BrandCard key={b.id} brand={b} orgId={orgId} can={can} cooldownDays={d.cooldown_days} onChanged={res.retry} />)}</div>}
      </Res>
    </div>
  );
}
