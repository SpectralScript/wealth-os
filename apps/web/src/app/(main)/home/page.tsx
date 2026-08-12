import type { Metadata } from "next";

import { InternalDashboard } from "@/features/dashboard/internal-dashboard";

export const metadata: Metadata = {
  title: "工作台 | WealthOS",
};

export default function HomePage() {
  return <InternalDashboard />;
}
