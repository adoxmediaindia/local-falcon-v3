import type { Metadata } from "next";
import { MarketOpportunityView } from "@/features/market-opportunity/market-opportunity-view";

export const metadata: Metadata = {
  title: "Market Opportunity — LOCAL FALCON",
};

export default function MarketOpportunityPage() {
  return <MarketOpportunityView />;
}
