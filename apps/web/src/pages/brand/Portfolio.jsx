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
  // A creator's review of the brand has content only once its cycle is revealed.
  const reviews = state.deals.filter((d) => d.reviews.creator && !d.reviews.creator.hidden);
  const branchReviews = reviews.filter((d) => d.branch === tab);
  const done = state.deals.filter((d) => ["completed", "closed"].includes(d.status));
  return (
    <>
      <PageHeader title="Company Portfolio" sub="The public profile creators see. Reviews belong to the brand and branch, never to an employee." actions={<Chip tone={edit === "y" ? "ok" : edit === "c" ? "warn" : "muted"}>{edit === "y" ? "You can edit" : edit === "c" ? "You can edit your branch section" : "Read only"}</Chip>} />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "org", label: ORG.name }, ...ORG.branches.map((b) => ({ key: b, label: b }))]} />
      {tab === "org" ? (
        <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
          <Card className="p-5"><p className="text-lg font-semibold">{ORG.name}</p>{ORG.tagline && <p className="mt-1 text-sm">{ORG.tagline}</p>}<p className="mt-2 text-sm text-muted">{ORG.description || "No company description yet."}</p></Card>
          <Card className="divide-y divide-line px-5 py-2"><Row label="Branches">{ORG.branches.join(", ")}</Row>{ORG.industry && <Row label="Industry">{ORG.industry}</Row>}<Row label="Verification"><Chip tone={ORG.verification === "verified" ? "ok" : "muted"}>{ORG.verification === "verified" ? "Verified" : "Not verified"}</Chip></Row><Row label="Completed deals">{done.length}</Row></Card>
        </div>
      ) : (
        <Card>
          <CardHead title={`${tab} branch`} sub={edit === "y" || (edit === "c" && p.branch === tab) ? "You can edit this section." : "Read only for your role."} />
          <div className="p-5 text-sm text-muted">{ORG.branchCities?.[tab] ? `Based in ${ORG.branchCities[tab]}.` : ""} {state.deals.filter((d) => d.branch === tab).length} deals and {state.briefs.filter((b) => b.branch === tab).length} briefs in your view.</div>
          {branchReviews.length > 0 && <div className="border-t border-line p-5"><p className="mb-2 text-xs font-medium text-muted">Recent reviews</p>{branchReviews.map((d) => <p key={d.id} className="text-sm">"{d.reviews.creator.text}" <span className="text-muted">, {d.reviews.creator.by || creatorById(d.creatorId).name}</span></p>)}</div>}
        </Card>
      )}
    </>
  );
}
