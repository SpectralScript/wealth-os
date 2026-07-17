import { ReactNode } from "react";

import {
  WorkspaceInfoTile,
  WorkspaceMetric,
  WorkspacePanel,
  WorkspaceSection,
  WorkspaceStatusTile,
} from "@/components/layout/workspace-panel";
import { WorkflowReturnLink } from "@/components/layout/workflow-return-link";
import type { StatusTone } from "@/components/ui/status-pill";

type ResearchWorkspaceFrameProps = {
  title: string;
  description: string;
  badge?: ReactNode;
  children: ReactNode;
};

type ResearchSectionProps = {
  title: string;
  description?: string;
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

export function ResearchSection({ title, description, children }: ResearchSectionProps) {
  return <WorkspaceSection description={description} title={title}>{children}</WorkspaceSection>;
}

export function ResearchMetric({
  detail,
  label,
  status,
  tone,
  value,
}: {
  detail?: string;
  label: string;
  status?: string;
  tone?: StatusTone;
  value: string | number;
}) {
  return <WorkspaceMetric detail={detail} label={label} status={status} tone={tone} value={value} />;
}

export function ResearchInfoTile({
  aside,
  detail,
  label,
  value,
}: {
  aside?: ReactNode;
  detail?: string;
  label: string;
  value: string;
}) {
  return <WorkspaceInfoTile aside={aside} detail={detail} label={label} value={value} />;
}

export function ResearchStatusTile({
  detail,
  label,
  status,
  tone,
}: {
  detail?: string;
  label: string;
  status: string;
  tone: StatusTone;
}) {
  return <WorkspaceStatusTile detail={detail} label={label} status={status} tone={tone} />;
}
