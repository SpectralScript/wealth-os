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

type TradingWorkspaceFrameProps = {
  title: string;
  description: string;
  badge?: ReactNode;
  controls?: ReactNode;
  children: ReactNode;
};

type TradingSectionProps = {
  title: string;
  description?: string;
  children: ReactNode;
};

export function TradingWorkspaceFrame({
  title,
  description,
  badge,
  controls,
  children,
}: TradingWorkspaceFrameProps) {
  return (
    <WorkspacePanel
      badge={badge}
      controls={controls}
      controlsLabel="交易范围筛选"
      controlsTestId="trading-workspace-controls"
      description={description}
      headerActions={<WorkflowReturnLink />}
      testId="trading-workspace-card"
      title={title}
    >
      {children}
    </WorkspacePanel>
  );
}

export function TradingSection({ title, description, children }: TradingSectionProps) {
  return (
    <WorkspaceSection
      description={description}
      testId="trading-section"
      title={title}
      titleTestId="trading-section-title"
    >
      {children}
    </WorkspaceSection>
  );
}

export function TradingMetric({
  label,
  value,
  detail,
  status,
  tone,
}: {
  label: string;
  value: string | number;
  detail?: string;
  status?: string;
  tone?: StatusTone;
}) {
  return <WorkspaceMetric detail={detail} label={label} status={status} tone={tone} value={value} />;
}

export function TradingInfoTile({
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

export function TradingStatusTile({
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
