import { ReactNode } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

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
    <Card className="bg-card/90 shadow-panel" data-testid="trading-workspace-card">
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
            className="rounded-md border border-border bg-muted/20 p-4"
            data-testid="trading-workspace-controls"
          >
            {controls}
          </div>
        ) : null}
        {children}
      </CardContent>
    </Card>
  );
}

export function TradingSection({ title, description, children }: TradingSectionProps) {
  return (
    <section className="flex flex-col gap-4" data-testid="trading-section">
      <div>
        <h3 className="text-base font-semibold text-foreground" data-testid="trading-section-title">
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

export function TradingMetric({
  label,
  value,
  detail,
}: {
  label: string;
  value: string | number;
  detail?: string;
}) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-3">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="mt-2 text-2xl font-semibold text-foreground">{value}</p>
        {detail ? <p className="mt-1 text-xs text-muted-foreground">{detail}</p> : null}
      </CardContent>
    </Card>
  );
}
