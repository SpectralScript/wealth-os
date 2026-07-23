import { ReactNode } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";

type WorkspacePanelProps = {
  title: string;
  description: string;
  badge?: ReactNode;
  headerActions?: ReactNode;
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
  headerActions,
  controls,
  controlsLabel = "工作台筛选与操作",
  children,
  testId,
  controlsTestId,
}: WorkspacePanelProps) {
  return (
    <Card className="min-w-0 overflow-hidden bg-card/95 shadow-panel" data-testid={testId}>
      <CardHeader className="border-b border-border/80 bg-muted/10 p-5 sm:p-6">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <CardTitle asChild className="text-xl">
              <h2>{title}</h2>
            </CardTitle>
            <CardDescription className="mt-2 max-w-4xl leading-6">{description}</CardDescription>
          </div>
          {badge || headerActions ? (
            <div className="flex shrink-0 flex-wrap items-center gap-2">
              {badge}
              {headerActions}
            </div>
          ) : null}
        </div>
      </CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-5 p-5 sm:p-6">
        {controls ? (
          <Card
            aria-label={controlsLabel}
            className="bg-muted/20 p-4 shadow-none"
            data-testid={controlsTestId}
            role="group"
          >
            {controls}
          </Card>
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
    <section className="flex min-w-0 scroll-mt-24 flex-col gap-4" data-testid={testId}>
      <div>
        <h3 className="text-base font-semibold tracking-tight text-foreground" data-testid={titleTestId}>
          {title}
        </h3>
        {description ? (
          <p className="mt-1 max-w-4xl text-sm leading-6 text-muted-foreground">{description}</p>
        ) : null}
      </div>
      {children}
    </section>
  );
}

export function WorkspaceMetric({ label, value, detail, status, tone }: WorkspaceMetricProps) {
  return (
    <dl className="min-w-0">
      <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 rounded-lg border border-border/60 bg-muted/20 p-3.5">
        <dt className="text-xs text-muted-foreground">{label}</dt>
        {status && tone ? <dd><StatusPill tone={tone}>{status}</StatusPill></dd> : null}
        <dd className="col-span-full mt-2 break-words text-2xl font-semibold tabular-nums tracking-tight text-foreground">
          {value}
        </dd>
        {detail ? <dd className="col-span-full mt-1 text-xs leading-5 text-muted-foreground">{detail}</dd> : null}
      </div>
    </dl>
  );
}

export function WorkspaceInfoTile({
  aside,
  detail,
  label,
  value,
}: WorkspaceInfoTileProps) {
  return (
    <dl className="min-w-0">
      <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 rounded-lg border border-border/60 bg-muted/20 p-4">
        <dt className="text-xs text-muted-foreground">{label}</dt>
        {aside ? <dd className="row-span-2 shrink-0">{aside}</dd> : null}
        <dd className="mt-2 break-words text-sm font-semibold text-foreground">{value}</dd>
        {detail ? <dd className="col-span-full mt-3 text-sm leading-6 text-muted-foreground">{detail}</dd> : null}
      </div>
    </dl>
  );
}

export function WorkspaceStatusTile({
  label,
  status,
  tone,
  detail,
}: WorkspaceStatusTileProps) {
  return (
    <dl className="min-w-0">
      <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 rounded-lg border border-border/60 bg-muted/20 p-4">
        <dt className="text-sm font-semibold text-foreground">{label}</dt>
        <dd><StatusPill tone={tone}>{status}</StatusPill></dd>
        {detail ? <dd className="col-span-full mt-3 text-sm leading-6 text-muted-foreground">{detail}</dd> : null}
      </div>
    </dl>
  );
}
