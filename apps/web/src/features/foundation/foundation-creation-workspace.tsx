import { PageIntroCard } from "@/components/layout/page-intro-card";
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
      <PageIntroCard title={title} />
      <EmptyState
        actionItems={actionItems}
        title="此功能暂未开放"
      />
    </PageStack>
  );
}
