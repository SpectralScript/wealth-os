import { ReactNode } from "react";

import { WorkspacePanel } from "@/components/layout/workspace-panel";
import { WorkflowReturnLink } from "@/components/layout/workflow-return-link";
import { EmptyState } from "@/components/ui/feedback-state";

type SettingsWorkspaceFrameProps = {
  title: string;
  description: string;
  badge?: ReactNode;
  children: ReactNode;
};

type SettingsEmptyStateProps = {
  children: ReactNode;
  action?: ReactNode;
  title?: string;
};

type SettingsListProps = {
  children: ReactNode;
};

export function SettingsWorkspaceFrame({
  title,
  description,
  badge,
  children,
}: SettingsWorkspaceFrameProps) {
  return (
    <WorkspacePanel
      badge={badge}
      description={description}
      headerActions={<WorkflowReturnLink />}
      testId="settings-workspace-card"
      title={title}
    >
      {children}
    </WorkspacePanel>
  );
}

export function SettingsEmptyState({
  action,
  children,
  title = "暂无数据",
}: SettingsEmptyStateProps) {
  return <EmptyState action={action} title={title}>{children}</EmptyState>;
}

export function SettingsList({ children }: SettingsListProps) {
  return (
    <div className="overflow-hidden rounded-md border border-border bg-background">
      <div className="divide-y divide-border">{children}</div>
    </div>
  );
}

export {
  WorkspaceMetric as SettingsMetric,
  WorkspaceInfoTile as SettingsInfoTile,
  WorkspaceStatusTile as SettingsStatusTile,
  WorkspaceSection as SettingsSection,
} from "@/components/layout/workspace-panel";
