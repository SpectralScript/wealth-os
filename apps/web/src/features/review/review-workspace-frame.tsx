import { ReactNode } from "react";

import { WorkspacePanel, WorkspaceSection } from "@/components/layout/workspace-panel";
import { WorkflowReturnLink } from "@/components/layout/workflow-return-link";
import { Field, FieldLabel } from "@/components/ui/field";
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
    <WorkspacePanel
      badge={badge}
      description={description}
      headerActions={<WorkflowReturnLink />}
      testId="review-workspace-card"
      title={title}
    >
      {children}
    </WorkspacePanel>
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
    <WorkspaceSection
      description="每日复盘、交易复盘和绩效分析均按当前组合过滤。"
      title="分析范围"
    >
      <Field className="max-w-sm">
        <FieldLabel htmlFor="review-portfolio">组合</FieldLabel>
        <Select onValueChange={onPortfolioChange} value={selectedPortfolioId}>
          <SelectTrigger aria-label="组合" id="review-portfolio">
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
      </Field>
    </WorkspaceSection>
  );
}

export {
  WorkspaceMetric as ReviewMetric,
  WorkspaceInfoTile as ReviewInfoTile,
  WorkspaceStatusTile as ReviewStatusTile,
  WorkspaceSection as ReviewSection,
} from "@/components/layout/workspace-panel";
