import type { Metadata } from "next";
import { MarketDemandView } from "@/features/market-demand/market-demand-view";

export const metadata: Metadata = {
  title: "Market Demand — LOCAL FALCON V3",
};

export default function MarketDemandPage() {
  return <MarketDemandView />;
}
