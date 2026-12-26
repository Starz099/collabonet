import { useApp } from "../../store.jsx";
import { PageHeader } from "../../components/ui.jsx";
import BrandsList from "../../features/agency/brands-list.jsx";

export default function AgencyBrands() {
  const { session } = useApp();
  return (
    <>
      <PageHeader title="Brands" sub="Approach brands you want to work with. Pitches to a brand go through your account lead." />
      <BrandsList orgId={session.orgId} session={session} />
    </>
  );
}
