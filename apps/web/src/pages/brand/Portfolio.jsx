import { useState } from "react";
import { useApp } from "../../store.jsx";
import { ORG, creatorById } from "../../lib/data.js";
import { brandCan } from "../../lib/perms.js";
import { Card, CardHead, Chip, PageHeader, Row, Tabs } from "../../components/ui.jsx";

// Public brand profile. Branch sections are editable by that branch's manager; the whole page by Owners and Brand Managers.
export default function Portfolio() {
  const { state, session } = useApp();
  const p = session.person;
  const [tab, setTab] = useState("org");
  const edit = brandCan(p, "editPortfolio");
  const reviews = state.deals.filter((d) => d.reviews.brand && d.reviews.creator);
  return (
    <>
      <PageHeader title="Company Portfolio" sub="The public profile creators see. Reviews belong to the brand and branch, never to an employee." actions={<Chip tone={edit === "y" ? "ok" : edit === "c" ? "warn" : "muted"}>{edit === "y" ? "You can edit" : edit === "c" ? "You can edit your branch section" : "Read only"}</Chip>} />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "org", label: "Lumen Beverages" }, ...ORG.branches.map((b) => ({ key: b, label: b }))]} />
      {tab === "org" ? (
        <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
          <Card className="p-5"><p className="text-lg font-semibold">Lumen Beverages</p><p className="mt-2 text-sm text-muted">Sparkling water and citrus drinks, made in small batches. We work with creators who keep full editorial control and say what they actually think.</p></Card>
          <Card className="divide-y divide-line px-5 py-2"><Row label="Branches">{ORG.branches.join(", ")}</Row><Row label="Verification"><Chip tone="ok">Verified</Chip></Row><Row label="Public rating">4.7 from {reviews.length + 12} reviews</Row></Card>
        </div>
      ) : (
        <Card>
          <CardHead title={`${tab} branch`} sub={edit === "y" || (edit === "c" && p.branch === tab) ? "You can edit this section." : "Read only for your role."} />
          <div className="p-5 text-sm text-muted">{tab === "Mumbai" ? "Mumbai runs launches and food partnerships. Typical turnaround on review is two days." : "Delhi runs street food series and community events."}</div>
          {reviews.length > 0 && <div className="border-t border-line p-5"><p className="mb-2 text-xs font-medium text-muted">Recent reviews</p>{reviews.filter((d) => d.branch === tab).map((d) => <p key={d.id} className="text-sm">"{d.reviews.creator.text}" <span className="text-muted">, {creatorById(d.creatorId).name}</span></p>)}</div>}
        </Card>
      )}
    </>
  );
}
