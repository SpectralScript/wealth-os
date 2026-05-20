import type { Metadata } from "next";

import { InternalDashboard } from "@/features/dashboard/internal-dashboard";

export const metadata: Metadata = {
  title: "今日总览 | WealthQuant",
};

export default function DashboardPage() {
  return <InternalDashboard />;
}
