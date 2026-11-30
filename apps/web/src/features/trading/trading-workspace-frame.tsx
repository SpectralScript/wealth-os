import { ReactNode } from "react";

import {
  WorkspacePanel,
  WorkspaceSection,
} from "@/components/layout/workspace-panel";
import { WorkflowReturnLink } from "@/components/layout/workflow-return-link";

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

export {
  WorkspaceMetric as TradingMetric,
  WorkspaceInfoTile as TradingInfoTile,
  WorkspaceStatusTile as TradingStatusTile,
} from "@/components/layout/workspace-panel";
