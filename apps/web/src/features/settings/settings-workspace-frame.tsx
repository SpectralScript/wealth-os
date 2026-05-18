import { ReactNode } from "react";

import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";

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
};

type SettingsEmptyStateProps = {
  children: ReactNode;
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
    <Card className="bg-card/90 shadow-panel" data-testid="settings-workspace-card">
      <CardHeader className="border-b border-border">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <h2 className="text-xl font-semibold text-foreground">{title}</h2>
            <CardDescription className="mt-2">{description}</CardDescription>
          </div>
          {badge ? <div className="shrink-0">{badge}</div> : null}
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-6 p-6">{children}</CardContent>
    </Card>
  );
}

export function SettingsSection({ title, description, children }: SettingsSectionProps) {
  return (
    <section className="flex flex-col gap-4">
      <div>
        <h3 className="text-base font-semibold text-foreground">{title}</h3>
        {description ? (
          <p className="mt-1 text-sm leading-6 text-muted-foreground">{description}</p>
        ) : null}
      </div>
      {children}
    </section>
  );
}

export function SettingsMetric({ label, value }: SettingsMetricProps) {
  return (
    <div className="rounded-md border border-border bg-muted/20 p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-2 text-2xl font-semibold text-foreground">{value}</p>
    </div>
  );
}

export function SettingsEmptyState({ children }: SettingsEmptyStateProps) {
  return (
    <p className="rounded-md border border-border bg-muted/20 p-4 text-sm text-muted-foreground">
      {children}
    </p>
  );
}

export function SettingsList({ children }: SettingsListProps) {
  return <div className="divide-y divide-border rounded-md border border-border">{children}</div>;
}
