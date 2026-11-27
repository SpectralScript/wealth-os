import type { Metadata } from "next";

import { FoundationDashboard } from "@/features/dashboard/foundation-dashboard";

export const metadata: Metadata = {
  title: "首页",
};

export default function HomePage() {
  return <FoundationDashboard />;
}
