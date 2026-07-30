import { DataAutomationDetailWorkspace } from "@/features/data-platform/data-automation-detail-workspace";

export default async function DataAutomationDetailPage({
  params,
}: {
  params: Promise<{ policyKey: string }>;
}) {
  const { policyKey } = await params;
  return <DataAutomationDetailWorkspace policyKey={policyKey} />;
}
