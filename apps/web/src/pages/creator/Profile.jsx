import { useState } from "react";
import { BadgeCheck, Lock } from "lucide-react";
import { useApp } from "../../store.jsx";
import { creatorById } from "../../lib/data.js";
import { authorize } from "../../lib/perms.js";
import { useCreatorExtras } from "../../features/creator-profile/api.js";
import { DetailsCard, MediaCard, PlatformsCard, RateSuggestionsCard, VisibilityCard } from "../../features/creator-profile/ProfileExtras.jsx";
import ConsentRequests from "../../features/company-ops/ConsentRequests.jsx";
import { Button, Card, CardHead, Chip, Field, Input, PageHeader, Row, Textarea } from "../../components/ui.jsx";

// The Media Kit: what brands see. Rates and the private floor are creator-only; a manager can suggest a rate.
// Each part (details, platforms, portfolio, photo) needs its own permission, so a manager sees what they lack as disabled.
export default function Profile() {
  const { state, session, act } = useApp();
  const cr = creatorById(session.creatorId);
  const prof = state.creatorSettings.profile;
  const extras = useCreatorExtras(session.creatorId, state.creatorSettings);
  const [port, setPort] = useState(prof.portfolio.join("\n"));
  const [rates, setRates] = useState(prof.rates);
  const [floor, setFloor] = useState(prof.floor);
  const portfolio = authorize(state, session, { type: "PROFILE_PORTFOLIO_SAVE" });
  const rateAuth = authorize(state, session, { type: "RATES_SAVE" });
  const shared = { extras, state, session, act };
  // Remount a card when what it shows was saved, so its fields start from the saved values.
  const sig = (...parts) => JSON.stringify(parts);
  return (
    <>
      <PageHeader title="Profile" sub="Your Media Kit, platforms, rates, portfolio and verification." actions={cr.verified ? <Chip tone="ok"><BadgeCheck size={12} />Verified</Chip> : <Chip tone="muted">Not verified</Chip>} />
      {!session.isManager && <ConsentRequests creatorId={session.creatorId} />}
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="soft-load space-y-6">
          {extras.loaded && <DetailsCard key={sig(extras.profile?.headline, extras.profile?.city, extras.profile?.bio, extras.profile?.languages, extras.options.languages.length)} {...shared} />}
          {extras.loaded && <PlatformsCard key={sig(extras.platforms.map((p) => [p.platform, p.handle, p.profile_url]), extras.options.platforms.length)} {...shared} />}
          <Card>
            <CardHead title="Portfolio" sub={portfolio.ok ? "Public to every brand member." : portfolio.reason} />
            <div className="space-y-4 p-5">
              <Field label="Portfolio, one per line" hint="Title | https://link"><Textarea value={port} disabled={!portfolio.ok} onChange={(e) => setPort(e.target.value)} /></Field>
              <Button disabled={!portfolio.ok} title={portfolio.ok ? "" : portfolio.reason} onClick={() => act("PROFILE_PORTFOLIO_SAVE", { lines: port.split("\n").map((x) => x.trim()).filter(Boolean) })}>Save portfolio</Button>
            </div>
          </Card>
          <Card>
            <CardHead title="Rates" sub={rateAuth.ok ? "Public rates show on your Media Kit." : "Creator-only. A manager can suggest, not change."} />
            <div className="space-y-4 p-5">
              <div className="grid gap-3 sm:grid-cols-3">{Object.entries(rates).map(([k, v]) => <Field key={k} label={k}><Input type="number" disabled={!rateAuth.ok} value={v} onChange={(e) => setRates({ ...rates, [k]: Number(e.target.value) })} /></Field>)}</div>
              <Field label="Private rate floor" hint="Never visible to a manager or a brand.">{rateAuth.ok ? <Input type="number" value={floor} onChange={(e) => setFloor(Number(e.target.value))} /> : <div className="flex h-9 items-center gap-2 rounded-lg border border-line bg-soft px-3 text-sm text-muted"><Lock size={13} />Hidden</div>}</Field>
              <Button disabled={!rateAuth.ok} onClick={() => act("RATES_SAVE", { rates, floor })}>Save rates</Button>
            </div>
          </Card>
          {extras.loaded && <RateSuggestionsCard key={sig(extras.suggestions.map((s) => [s.id, s.status]))} currency={prof.floorCurrency || "INR"} {...shared} />}
        </div>
        <div className="soft-load space-y-6">
          {extras.loaded && <MediaCard key={sig(extras.media.avatar?.file_id, extras.media.avatar?.url, extras.media.cover?.file_id, extras.media.cover?.url)} {...shared} />}
          {extras.loaded && <VisibilityCard {...shared} />}
          <Card className="px-5 py-2 divide-y divide-line">
            <Row label="Name">{cr.name}</Row><Row label="Handle">{cr.handle}</Row><Row label="City">{cr.city}</Row><Row label="Genres">{cr.genres.join(", ")}</Row>
            {cr.platforms.map(([p, n], i) => <Row key={`${p}:${i}`} label={p}>{Intl.NumberFormat("en-IN").format(n)}</Row>)}
            <Row label="Rating">{cr.rating} from {cr.deals} deals</Row>
          </Card>
          <Card>
            <CardHead title="Verification" />
            <ul className="space-y-2 p-5 text-sm">{[...(cr.verified ? ["Identity verified"] : []), ...cr.platforms.map(([p]) => `${p} connected`)].map((x, i) => <li key={`${x}:${i}`} className="flex items-center gap-2"><BadgeCheck size={14} className="text-accent" />{x}</li>)}<li className="flex items-center gap-2 text-muted"><Lock size={13} />Payout and tax details are creator-only and hidden from managers</li></ul>
          </Card>
        </div>
      </div>
    </>
  );
}
