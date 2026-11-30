import { ReactNode } from "react";

import { WorkspacePanel } from "@/components/layout/workspace-panel";
import { WorkflowReturnLink } from "@/components/layout/workflow-return-link";

type ResearchWorkspaceFrameProps = {
  title: string;
  description: string;
  badge?: ReactNode;
  children: ReactNode;
};

export function ResearchWorkspaceFrame({
  title,
  description,
  badge,
  children,
}: ResearchWorkspaceFrameProps) {
  return (
    <WorkspacePanel
      badge={badge}
      description={description}
      headerActions={<WorkflowReturnLink />}
      testId="research-workspace-card"
      title={title}
    >
      {children}
    </WorkspacePanel>
  );
}

export {
  WorkspaceMetric as ResearchMetric,
  WorkspaceInfoTile as ResearchInfoTile,
  WorkspaceStatusTile as ResearchStatusTile,
  WorkspaceSection as ResearchSection,
} from "@/components/layout/workspace-panel";
