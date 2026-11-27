import { redirect } from "next/navigation";

import { marketWorkspaces } from "@/components/layout/main-navigation";

export default function MarketAnalysisPage() {
  redirect(marketWorkspaces.overview.href);
}
