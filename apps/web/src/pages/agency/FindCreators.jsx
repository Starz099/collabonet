import { useApp } from "../../store.jsx";
import { PageHeader } from "../../components/ui.jsx";
import FindCreators from "../../features/agency/FindCreators.jsx";

export default function AgencyFindCreators() {
  const { session } = useApp();
  return (
    <>
      <PageHeader title="Find Creators" sub="Creators who are open to agencies. A request goes to the creator, who decides what access your staffer gets." />
      <FindCreators orgId={session.orgId} session={session} />
    </>
  );
}


