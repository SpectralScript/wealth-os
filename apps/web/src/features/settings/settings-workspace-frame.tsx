import { ReactNode } from "react";

import {
  WorkspaceInfoTile,
  WorkspaceMetric,
  WorkspacePanel,
  WorkspaceSection,
  WorkspaceStatusTile,
} from "@/components/layout/workspace-panel";
import { WorkflowReturnLink } from "@/components/layout/workflow-return-link";
import { EmptyState } from "@/components/ui/feedback-state";
import type { StatusTone } from "@/components/ui/status-pill";

type SettingsWorkspaceFrameProps = {
  title: string;
  description: string;
  badge?: ReactNode;
  children: ReactNode;
};

type SettingsSectionProps = {
  title: string;
  description?: string;
  children: ReactNode;
};

type SettingsMetricProps = {
  label: string;
  value: number | string;
  detail?: string;
  status?: string;
  tone?: StatusTone;
};

type SettingsInfoTileProps = {
  label: string;
  value: string;
  detail?: string;
  aside?: ReactNode;
};

type SettingsStatusTileProps = {
  label: string;
  status: string;
  tone: StatusTone;
  detail?: string;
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

export function SettingsSection({ title, description, children }: SettingsSectionProps) {
  return <WorkspaceSection description={description} title={title}>{children}</WorkspaceSection>;
}

export function SettingsMetric({ detail, label, status, tone, value }: SettingsMetricProps) {
  return <WorkspaceMetric detail={detail} label={label} status={status} tone={tone} value={value} />;
}

export function SettingsInfoTile({
  aside,
  detail,
  label,
  value,
}: SettingsInfoTileProps) {
  return <WorkspaceInfoTile aside={aside} detail={detail} label={label} value={value} />;
}

export function SettingsStatusTile({
  detail,
  label,
  status,
  tone,
}: SettingsStatusTileProps) {
  return <WorkspaceStatusTile detail={detail} label={label} status={status} tone={tone} />;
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
