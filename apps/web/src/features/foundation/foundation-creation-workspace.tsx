import { WorkspacePage } from "@/components/layout/workspace-page";
import { EmptyState, type EmptyStateActionItem } from "@/components/ui/feedback-state";

export function FoundationCreationWorkspace({
  actionItems,
  title,
}: {
  actionItems: EmptyStateActionItem[];
  title: string;
}) {
  return (
    <WorkspacePage title={title}>
      <EmptyState
        actionItems={actionItems}
        title="此功能暂未开放"
      />
    </WorkspacePage>
  );
}
