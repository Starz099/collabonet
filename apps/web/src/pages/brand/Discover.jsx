import { useMemo, useState } from "react";
import { BadgeCheck, Search, Star } from "lucide-react";
import { useApp } from "../../store.jsx";
import { CREATORS, GENRES, inr } from "../../lib/data.js";
import { outreachChip } from "../../lib/outreach.js";
import { brandMay } from "../../lib/perms.js";
import { Avatar, Button, Card, Empty, Input, Modal, PageHeader, Select } from "../../components/ui.jsx";
import { BulkInviteModal, InviteModal, OutreachChip } from "../../components/InviteFlow.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";
import { cn } from "../../lib/cn.js";

export function MediaKit({ creator, onClose }) {
  if (!creator) return null;
  return (
    <Modal open onClose={onClose} title="Media Kit" wide>
      <div className="flex items-start gap-4">
        <Avatar name={creator.name} size={52} />
        <div className="flex-1">
          <p className="flex items-center gap-1.5 text-lg font-semibold">{creator.name}{creator.verified && <BadgeCheck size={16} className="text-accent" />}</p>
          <p className="text-sm text-muted">{creator.handle} · {creator.city}</p>
          <p className="mt-3 text-sm">{creator.bio}</p>
        </div>
        <div className="text-right text-sm"><p className="flex items-center justify-end gap-1 font-medium"><Star size={13} className="fill-ink" />{creator.rating}</p><p className="text-xs text-muted">{creator.deals} deals</p></div>
      </div>
      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <div><p className="mb-2 text-xs font-medium text-muted">Platforms</p><ul className="space-y-1 text-sm">{creator.platforms.map(([p, n]) => <li key={p} className="flex justify-between"><span>{p}</span><span className="text-muted">{Intl.NumberFormat("en-IN").format(n)}</span></li>)}</ul></div>
        <div><p className="mb-2 text-xs font-medium text-muted">Public rates</p><ul className="space-y-1 text-sm">{Object.entries(creator.rates).map(([k, v]) => <li key={k} className="flex justify-between"><span>{k}</span><span className="text-muted">{inr(v)}</span></li>)}</ul></div>
      </div>
      <p className="mt-5 rounded-lg bg-soft px-3 py-2 text-xs text-muted">Email and phone are never shown. All contact happens through platform chat, after an invite or application is accepted.</p>
    </Modal>
  );
}

export default function Discover() {
  const { state, session } = useApp();
  const p = session.person;
  const [q, setQ] = useState("");
  const [genre, setGenre] = useState("");
  const [platform, setPlatform] = useState("");
  const [kit, setKit] = useState(null);
  const [inviteId, setInviteId] = useState(null);
  const [picked, setPicked] = useState([]);
  const [bulk, setBulk] = useState(false);
  const canInvite = brandMay(p, "claimInvite");

  const list = useMemo(() => CREATORS.filter((c) =>
    (!q || (c.name + c.handle + c.city).toLowerCase().includes(q.toLowerCase())) &&
    (!genre || c.genres.includes(genre)) && (!platform || c.platforms.some(([n]) => n === platform))), [q, genre, platform]);

  return (
    <>
      <PageHeader title="Discover Creators" sub="Search, open a Media Kit, and invite to a brief or event. Every card shows who at your brand already owns the relationship." actions={canInvite && picked.length > 0 && <Button onClick={() => setBulk(true)}>Invite {picked.length} to an event</Button>} />
      <div className="mb-5 flex flex-wrap gap-3">
        <div className="relative min-w-60 flex-1"><Search size={14} className="absolute left-3 top-3 text-faint" /><Input className="pl-9" placeholder="Search name, handle or city" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <Select className="w-40" value={genre} onChange={(e) => setGenre(e.target.value)}><option value="">All genres</option>{GENRES.map((g) => <option key={g}>{g}</option>)}</Select>
        <Select className="w-40" value={platform} onChange={(e) => setPlatform(e.target.value)}><option value="">All platforms</option><option>Instagram</option><option>YouTube</option></Select>
      </div>
      {list.length === 0 ? <Empty title="No creators match" text="Try a different genre or platform." /> : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {list.map((c, i) => {
            const chip = outreachChip(state, c.id, p);
            const sel = picked.includes(c.id);
            return (
              <BlurFade key={c.id} delay={i * 0.04}>
                <Card className={cn("lift flex h-full flex-col p-5", sel && "border-accent ring-1 ring-accent/30")}>
                  <div className="flex items-start gap-3">
                    <Avatar name={c.name} size={40} />
                    <div className="min-w-0 flex-1">
                      <button onClick={() => setKit(c)} className="draw flex items-center gap-1 font-medium">{c.name}{c.verified && <BadgeCheck size={14} className="text-accent" />}</button>
                      <p className="text-xs text-muted">{c.handle} · {c.city}</p>
                    </div>
                    {canInvite && <input type="checkbox" checked={sel} onChange={() => setPicked((x) => (sel ? x.filter((i2) => i2 !== c.id) : [...x, c.id]))} className="mt-1 size-4 accent-[#0f6b5c]" aria-label={`Select ${c.name}`} />}
                  </div>
                  <p className="mt-3 text-xs text-muted">{c.genres.join(", ")} · {c.platforms.map(([n, v]) => `${n} ${(v / 1000).toFixed(0)}k`).join(" · ")}</p>
                  <div className="mt-3"><OutreachChip chip={chip} /></div>
                  {chip.note && <p className="mt-1.5 text-xs text-faint">{chip.note}</p>}
                  <div className="mt-auto flex gap-2 pt-4">
                    <Button size="sm" variant="secondary" onClick={() => setKit(c)}>Media Kit</Button>
                    {canInvite && <Button size="sm" disabled={chip.kind === "cooldown" || chip.kind === "unassigned"} onClick={() => setInviteId(c.id)}>{chip.mine || chip.kind === "available" || chip.kind === "past" ? "Invite" : "Ask or request"}</Button>}
                  </div>
                </Card>
              </BlurFade>
            );
          })}
        </div>
      )}
      <MediaKit creator={kit} onClose={() => setKit(null)} />
      <InviteModal creatorId={inviteId} onClose={() => setInviteId(null)} />
      <BulkInviteModal creatorIds={bulk ? picked : []} onClose={() => { setBulk(false); setPicked([]); }} />
    </>
  );
}
