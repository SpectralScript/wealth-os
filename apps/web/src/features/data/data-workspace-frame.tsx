import { ReactNode } from "react";

import {
  WorkspaceMetric,
  WorkspacePanel,
  WorkspaceSection,
} from "@/components/layout/workspace-panel";
import { WorkflowReturnLink } from "@/components/layout/workflow-return-link";
import type { StatusTone } from "@/components/ui/status-pill";

type DataWorkspaceFrameProps = {
  title: string;
  description: string;
  badge?: ReactNode;
  children: ReactNode;
};

type DataSectionProps = {
  title: string;
  description?: string;
  children: ReactNode;
};

type DataMetricProps = {
  label: string;
  value: number | string;
  detail?: string;
  status?: string;
  tone?: StatusTone;
};

export function DataWorkspaceFrame({
  title,
  description,
  badge,
  children,
}: DataWorkspaceFrameProps) {
  return (
    <WorkspacePanel
      badge={badge}
      description={description}
      headerActions={<WorkflowReturnLink />}
      testId="data-workspace-card"
      title={title}
    >
      {children}
    </WorkspacePanel>
  );
}

export function DataSection({ title, description, children }: DataSectionProps) {
  return <WorkspaceSection description={description} title={title}>{children}</WorkspaceSection>;
}

export function DataMetric({ detail, label, status, tone, value }: DataMetricProps) {
  return <WorkspaceMetric detail={detail} label={label} status={status} tone={tone} value={value} />;
}
