import { useState } from "react";
import { useApp } from "../../store.jsx";
import { canAny } from "../../lib/perms.js";
import PortfolioEditor from "../../features/company-ops/PortfolioEditor.jsx";
import ReceivedReviews from "../../features/company-ops/ReceivedReviews.jsx";
import { PageHeader, Tabs } from "../../components/ui.jsx";

// The company's public page as a draft with publish, and the reviews it received. Reviews belong to the company
// and branch, never to an employee. Every permission is checked again by the API.
export default function Portfolio() {
  const { session } = useApp();
  const reviews = canAny(session, ["org.reviews.received.view", "org.reviews.review.draft"]);
  const [tab, setTab] = useState("page");
  return (
    <>
      <PageHeader title="Company Portfolio" />
      {reviews && <Tabs value={tab} onChange={setTab} tabs={[{ key: "page", label: "Company page" }, { key: "reviews", label: "Reviews" }]} />}
      {tab === "reviews" && reviews ? <ReceivedReviews session={session} /> : <PortfolioEditor session={session} />}
      <p className="type-body-sm mt-gutter-lg text-on-surface-variant">The public profile creators see. Changes stay in a draft until someone with the publish permission publishes them.</p>
    </>
  );
}
