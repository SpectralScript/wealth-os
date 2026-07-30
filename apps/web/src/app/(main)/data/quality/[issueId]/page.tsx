import { DataQualityIssueDetailWorkspace } from "@/features/data-platform/data-quality-issue-detail-workspace";

export default async function DataQualityIssueDetailPage({
  params,
}: {
  params: Promise<{ issueId: string }>;
}) {
  const { issueId } = await params;
  return <DataQualityIssueDetailWorkspace issueId={issueId} />;
}
