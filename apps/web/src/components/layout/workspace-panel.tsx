import { InlineGroup } from "@/components/layout/inline-group";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

import { Card, CardContent, CardHeading } from "@/components/ui/card";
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
  size?: "default" | "small";
  label: string;
  value: ReactNode;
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
    <Card className="overflow-hidden" data-testid={testId}>
      <CardHeading level={2} size="large" layout="toolbar" title={title} description={description}
        actions={badge || headerActions ? <InlineGroup>{badge}{headerActions}</InlineGroup> : undefined} />
      <CardContent layout="stack">
        {controls ? (
          <Card
            aria-label={controlsLabel}
            className="p-[var(--panel-inset-compact)]"
            data-testid={controlsTestId}
            role="group"
            variant="inset"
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
    <section data-slot="workspace-section" className="flex min-w-0 scroll-mt-24 flex-col gap-3" data-testid={testId}>
      <div>
        <h3 className="text-base font-semibold text-foreground" data-testid={titleTestId}>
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

export function WorkspaceMetric({ size, label, value, detail, status, tone }: WorkspaceMetricProps) {
  return (
    <Card asChild density="compact" variant="inset" data-workspace-fact="">
      <dl><CardContent className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3">
        <dt className="text-[0.8125rem] font-medium text-muted-foreground">{label}</dt>
        {status && tone ? <dd><StatusPill tone={tone}>{status}</StatusPill></dd> : null}
        <dd className={cn("col-span-full mt-2 break-words font-semibold tabular-nums tracking-tight text-foreground",
          size === "small" ? "text-lg" : "text-2xl")}>
          {value}
        </dd>
        {detail ? <dd className="col-span-full mt-1 text-xs leading-5 text-muted-foreground">{detail}</dd> : null}
      </CardContent></dl>
    </Card>
  );
}

export function WorkspaceInfoTile({
  aside,
  detail,
  label,
  value,
}: WorkspaceInfoTileProps) {
  return (
    <Card asChild density="compact" variant="inset" data-workspace-fact="">
      <dl><CardContent className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3">
        <dt className="text-[0.8125rem] font-medium text-muted-foreground">{label}</dt>
        {aside ? <dd className="row-span-2 shrink-0">{aside}</dd> : null}
        <dd className="mt-2 break-words text-sm font-semibold text-foreground">{value}</dd>
        {detail ? <dd className="col-span-full mt-3 text-sm leading-6 text-muted-foreground">{detail}</dd> : null}
      </CardContent></dl>
    </Card>
  );
}

export function WorkspaceStatusTile({
  label,
  status,
  tone,
  detail,
}: WorkspaceStatusTileProps) {
  return (
    <Card asChild density="compact" variant="inset" data-workspace-fact="">
      <dl><CardContent className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3">
        <dt className="text-sm font-semibold text-foreground">{label}</dt>
        <dd><StatusPill tone={tone}>{status}</StatusPill></dd>
        {detail ? <dd className="col-span-full mt-3 text-sm leading-6 text-muted-foreground">{detail}</dd> : null}
      </CardContent></dl>
    </Card>
  );
}
