import type { Metadata } from "next";

import { DataSourcesWorkspace } from "@/features/data-platform/data-sources-workspace";

export const metadata: Metadata = { title: "数据源" };

export default function DataSourcesPage() {
  return <DataSourcesWorkspace />;
}
