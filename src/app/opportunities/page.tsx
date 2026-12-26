import type { Metadata } from "next";
import { OpportunitiesView } from "@/features/opportunities/opportunities-view";

export const metadata: Metadata = {
  title: "Business Opportunities — LOCAL FALCON V3",
};

export default function OpportunitiesPage() {
  return <OpportunitiesView />;
}
