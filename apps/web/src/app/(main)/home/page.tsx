import { HomeOpportunities } from "@/features/foundation/home-opportunities";
import { HomeMarket } from "@/features/market/market-benchmark-strip";
import { HomePlans } from "@/features/resonance/home-plans";
import type { Metadata } from "next";

import { FoundationHomeWorkspace } from "@/features/foundation/foundation-home-workspace";

export const metadata: Metadata = {
  title: "工作台",
};

export default function HomePage() {
  return (
    <FoundationHomeWorkspace opportunities={<HomeOpportunities />} plans={<HomePlans />}>
      <HomeMarket />
    </FoundationHomeWorkspace>
  );
}
