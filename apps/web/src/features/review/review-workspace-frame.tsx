import { ReactNode } from "react";

import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { PortfolioRead } from "@/types/portfolio";

type ReviewWorkspaceFrameProps = {
  title: string;
  description: string;
  badge?: ReactNode;
  children: ReactNode;
};

type ReviewSectionProps = {
  title: string;
  description?: string;
  children: ReactNode;
};

type ReviewPortfolioScopeProps = {
  portfolios: PortfolioRead[];
  selectedPortfolioId: string;
  onPortfolioChange: (portfolioId: string) => void;
};

export function ReviewWorkspaceFrame({
  title,
  description,
  badge,
  children,
}: ReviewWorkspaceFrameProps) {
  return (
    <Card className="bg-card/90 shadow-panel" data-testid="review-workspace-card">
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

export function ReviewSection({ title, description, children }: ReviewSectionProps) {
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

export function ReviewPortfolioScope({
  portfolios,
  selectedPortfolioId,
  onPortfolioChange,
}: ReviewPortfolioScopeProps) {
  if (portfolios.length === 0) {
    return null;
  }

  return (
    <ReviewSection
      description="所有复盘记录、交易归因和绩效分析均按当前组合过滤。"
      title="分析范围"
    >
      <div className="grid max-w-sm gap-2">
        <Label>组合</Label>
        <Select onValueChange={onPortfolioChange} value={selectedPortfolioId}>
          <SelectTrigger aria-label="组合">
            <SelectValue placeholder="选择组合" />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {portfolios.map((portfolio) => (
                <SelectItem key={portfolio.id} value={portfolio.id}>
                  {portfolio.name}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>
    </ReviewSection>
  );
}
