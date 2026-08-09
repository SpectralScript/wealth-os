import type { Metadata } from "next";

import { InternalDashboard } from "@/features/dashboard/internal-dashboard";

export const metadata: Metadata = {
  title: "今日 | WealthOS",
};

export default function DashboardPage() {
  return <InternalDashboard />;
}
