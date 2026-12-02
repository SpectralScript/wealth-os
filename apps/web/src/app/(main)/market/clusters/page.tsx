import { redirect } from "next/navigation";

import { marketIndexSections } from "@/components/layout/main-navigation";

export default function LegacyStockClusteringPage() {
  redirect(marketIndexSections.clusters.href);
}
