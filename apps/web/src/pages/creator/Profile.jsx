import { useState } from "react";
import { BadgeCheck, Lock } from "lucide-react";
import { useApp } from "../../store.jsx";
import { creatorById } from "../../lib/data.js";
import { authorize } from "../../lib/perms.js";
import { Button, Card, CardHead, Chip, Field, Input, PageHeader, Row, Textarea } from "../../components/ui.jsx";

// The Media Kit: what brands see. Rates and the private floor are creator-only.
export default function Profile() {
  const { state, session, act } = useApp();
  const cr = creatorById(session.creatorId);
  const prof = state.creatorSettings.profile;
  const [bio, setBio] = useState(prof.bio);
  const [port, setPort] = useState(prof.portfolio.join("\n"));
  const [rates, setRates] = useState(prof.rates);
  const [floor, setFloor] = useState(prof.floor);
  const kit = authorize(state, session, { type: "PROFILE_SAVE" });
  const rateAuth = authorize(state, session, { type: "RATES_SAVE" });
  return (
    <>
      <PageHeader title="Profile" sub="Your Media Kit, platforms, rates, portfolio and verification." actions={cr.verified ? <Chip tone="ok"><BadgeCheck size={12} />Verified</Chip> : <Chip tone="muted">Not verified</Chip>} />
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-6">
          <Card>
            <CardHead title="Media Kit" sub={kit.ok ? "Bio and portfolio are public to every brand member." : kit.reason} />
            <div className="space-y-4 p-5">
              <Field label="Bio"><Textarea value={bio} disabled={!kit.ok} onChange={(e) => setBio(e.target.value)} /></Field>
              <Field label="Portfolio, one per line" hint="Title | https://link"><Textarea value={port} disabled={!kit.ok} onChange={(e) => setPort(e.target.value)} /></Field>
              <Button disabled={!kit.ok} onClick={() => act("PROFILE_SAVE", { patch: { bio, portfolio: port.split("\n").map((x) => x.trim()).filter(Boolean) }, label: "Edit Media Kit" })}>Save Media Kit</Button>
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
        </div>
        <div className="space-y-6">
          <Card className="px-5 py-2 divide-y divide-line">
            <Row label="Name">{cr.name}</Row><Row label="Handle">{cr.handle}</Row><Row label="City">{cr.city}</Row><Row label="Genres">{cr.genres.join(", ")}</Row>
            {cr.platforms.map(([p, n]) => <Row key={p} label={p}>{Intl.NumberFormat("en-IN").format(n)}</Row>)}
            <Row label="Rating">{cr.rating} from {cr.deals} deals</Row>
          </Card>
          <Card>
            <CardHead title="Verification" />
            <ul className="space-y-2 p-5 text-sm">{[...(cr.verified ? ["Identity verified"] : []), ...cr.platforms.map(([p]) => `${p} connected`)].map((x) => <li key={x} className="flex items-center gap-2"><BadgeCheck size={14} className="text-accent" />{x}</li>)}<li className="flex items-center gap-2 text-muted"><Lock size={13} />Payout and tax details are creator-only and hidden from managers</li></ul>
          </Card>
        </div>
      </div>
    </>
  );
}
