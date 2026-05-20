import { ReactNode } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";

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
            <CardTitle className="text-xl">{title}</CardTitle>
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
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-3">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="mt-2 text-2xl font-semibold text-foreground">{value}</p>
      </CardContent>
    </Card>
  );
}

export function SettingsEmptyState({ children }: SettingsEmptyStateProps) {
  return <EmptyState>{children}</EmptyState>;
}

export function SettingsList({ children }: SettingsListProps) {
  return (
    <Card className="overflow-hidden shadow-none">
      <CardContent className="divide-y divide-border p-0">{children}</CardContent>
    </Card>
  );
}
