import { ReactNode } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";

type WorkspacePanelProps = {
  title: string;
  description: string;
  badge?: ReactNode;
  controls?: ReactNode;
  controlsLabel?: string;
  children: ReactNode;
  testId?: string;
  controlsTestId?: string;
};

type WorkspaceSectionProps = {
  title: string;
  description?: string;
  children: ReactNode;
  testId?: string;
  titleTestId?: string;
};

type WorkspaceMetricProps = {
  label: string;
  value: string | number;
  detail?: string;
  status?: string;
  tone?: StatusTone;
};

type WorkspaceInfoTileProps = {
  label: string;
  value: string;
  detail?: string;
  aside?: ReactNode;
};

type WorkspaceStatusTileProps = {
  label: string;
  status: string;
  tone: StatusTone;
  detail?: string;
};

export function WorkspacePanel({
  title,
  description,
  badge,
  controls,
  controlsLabel = "工作台筛选与操作",
  children,
  testId,
  controlsTestId,
}: WorkspacePanelProps) {
  return (
    <Card className="bg-card/90 shadow-panel" data-testid={testId}>
      <CardHeader className="border-b border-border">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <CardTitle className="text-xl">{title}</CardTitle>
            <CardDescription className="mt-2">{description}</CardDescription>
          </div>
          {badge ? <div className="shrink-0">{badge}</div> : null}
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-6 p-6">
        {controls ? (
          <div
            aria-label={controlsLabel}
            className="rounded-md bg-muted/30 p-4"
            data-testid={controlsTestId}
            role="group"
          >
            {controls}
          </div>
        ) : null}
        {children}
      </CardContent>
    </Card>
  );
}

export function WorkspaceSection({
  title,
  description,
  children,
  testId,
  titleTestId,
}: WorkspaceSectionProps) {
  return (
    <section className="flex flex-col gap-4" data-testid={testId}>
      <div>
        <h3 className="text-base font-semibold text-foreground" data-testid={titleTestId}>
          {title}
        </h3>
        {description ? (
          <p className="mt-1 text-sm leading-6 text-muted-foreground">{description}</p>
        ) : null}
      </div>
      {children}
    </section>
  );
}

export function WorkspaceMetric({ label, value, detail, status, tone }: WorkspaceMetricProps) {
  return (
    <div className="rounded-md bg-muted/20 p-3">
      <div className="flex items-start justify-between gap-3">
        <p className="text-xs text-muted-foreground">{label}</p>
        {status && tone ? <StatusPill tone={tone}>{status}</StatusPill> : null}
      </div>
      <p className="mt-2 text-2xl font-semibold text-foreground">{value}</p>
      {detail ? <p className="mt-1 text-xs text-muted-foreground">{detail}</p> : null}
    </div>
  );
}

export function WorkspaceInfoTile({
  aside,
  detail,
  label,
  value,
}: WorkspaceInfoTileProps) {
  return (
    <div className="rounded-md bg-muted/20 p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs text-muted-foreground">{label}</p>
          <p className="mt-2 break-words text-sm font-semibold text-foreground">{value}</p>
        </div>
        {aside ? <div className="shrink-0">{aside}</div> : null}
      </div>
      {detail ? <p className="mt-3 text-sm leading-6 text-muted-foreground">{detail}</p> : null}
    </div>
  );
}

export function WorkspaceStatusTile({
  label,
  status,
  tone,
  detail,
}: WorkspaceStatusTileProps) {
  return (
    <div className="rounded-md bg-muted/20 p-4">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm font-semibold text-foreground">{label}</p>
        <StatusPill tone={tone}>{status}</StatusPill>
      </div>
      {detail ? <p className="mt-3 text-sm leading-6 text-muted-foreground">{detail}</p> : null}
    </div>
  );
}
