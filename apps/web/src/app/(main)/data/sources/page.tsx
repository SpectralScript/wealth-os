import type { Metadata } from "next";

import { DataSourcesWorkspace } from "@/features/data-platform/data-sources-workspace";

export const metadata: Metadata = { title: "数据源" };

export default async function DataSourcesPage({
  searchParams,
}: { searchParams: Promise<{ connector?: string | string[] }> }) {
  const { connector } = await searchParams;
  const code = typeof connector === "string" ? connector : undefined;
  return <DataSourcesWorkspace key={code} initialConnectorCode={code} />;
}
