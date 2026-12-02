import { redirect } from "next/navigation";

import { marketWorkspaces } from "@/components/layout/main-navigation";

export default function LegacyMarketListingBoardsPage() {
  redirect(marketWorkspaces.indices.href);
}
