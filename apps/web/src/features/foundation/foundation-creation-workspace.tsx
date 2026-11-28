import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { EmptyState, type EmptyStateActionItem } from "@/components/ui/feedback-state";

export function FoundationCreationWorkspace({
  actionItems,
  title,
}: {
  actionItems: EmptyStateActionItem[];
  title: string;
}) {
  return (
    <PageStack>
      <PageHeader title={title} />
      <EmptyState
        actionItems={actionItems}
        title="此功能暂未开放"
      />
    </PageStack>
  );
}
