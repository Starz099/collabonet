import { useState } from "react";
import { Tabs } from "../../components/ui.jsx";
import ContractPanel from "./ContractPanel.jsx";
import CreatorMoney from "./CreatorMoney.jsx";
import DeliverablePanel from "./DeliverablePanel.jsx";
import MoneyPanel from "./MoneyPanel.jsx";
import PeoplePanel from "./PeoplePanel.jsx";
import { roomApi, useLoad } from "./api.js";
import { Notice } from "./shared.jsx";
import SourcedBy from "./SourcedBy.jsx";

// The deal room tools that call the API directly. Every button follows the capability list the API returns.
export default function DealRoom({ dealId }) {
  const caps = useLoad(() => roomApi.capabilities(dealId), [dealId]);
  const deal = useLoad(() => (caps.data ? roomApi.deal(dealId) : Promise.resolve(null)), [dealId, caps.data?.party]);
  const [tab, setTab] = useState("people");
  if (caps.error) return <Notice error={caps.error} />;
  if (!caps.data) return <Notice>Loading the deal room</Notice>;
  const { party, can, member_id: memberId } = caps.data;
  const tabs = [
    { key: "people", label: "People and activity" },
    { key: "contract", label: "Contract terms", locked: !can.terms_view },
    { key: "deliverables", label: "Files and dates", locked: !can.deliverables_view },
    { key: "money", label: "Ledger, refunds, invoices", locked: !(can.ledger_view || can.payments_amounts_view || can.invoices_download || can.earnings_view) },
  ];
  return (
    <div className="space-y-gutter-lg">
      <SourcedBy source={deal.data?.agency_source} conflict={party === "creator" ? deal.data?.agency_conflict : null} />
      {/* Second-level tabs: smaller than the workspace tabs, no rule underneath. */}
      <Tabs value={tab} onChange={setTab} tabs={tabs} size="sm" className="border-b-0 pb-0" />
      {tab === "people" && <PeoplePanel dealId={dealId} can={can} onChanged={caps.reload} />}
      {tab === "contract" && <ContractPanel dealId={dealId} can={can} party={party} />}
      {tab === "deliverables" && <DeliverablePanel dealId={dealId} can={can} party={party} />}
      {tab === "money" && party === "creator" && (deal.data ? <CreatorMoney dealId={dealId} creatorId={deal.data.creator_id} can={can} /> : <Notice error={deal.error}>Loading</Notice>)}
      {tab === "money" && party !== "creator" && <MoneyPanel dealId={dealId} can={can} memberId={memberId} />}
    </div>
  );
}
