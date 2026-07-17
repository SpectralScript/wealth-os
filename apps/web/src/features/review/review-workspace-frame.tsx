import { ReactNode } from "react";

import {
  WorkspaceInfoTile,
  WorkspaceMetric,
  WorkspacePanel,
  WorkspaceSection,
  WorkspaceStatusTile,
} from "@/components/layout/workspace-panel";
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
import type { StatusTone } from "@/components/ui/status-pill";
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

export function ReviewSection({ title, description, children }: ReviewSectionProps) {
  return <WorkspaceSection description={description} title={title}>{children}</WorkspaceSection>;
}

export function ReviewMetric({
  detail,
  label,
  status,
  tone,
  value,
}: {
  detail?: string;
  label: string;
  status?: string;
  tone?: StatusTone;
  value: string | number;
}) {
  return <WorkspaceMetric detail={detail} label={label} status={status} tone={tone} value={value} />;
}

export function ReviewInfoTile({
  aside,
  detail,
  label,
  value,
}: {
  aside?: ReactNode;
  detail?: string;
  label: string;
  value: string;
}) {
  return <WorkspaceInfoTile aside={aside} detail={detail} label={label} value={value} />;
}

export function ReviewStatusTile({
  detail,
  label,
  status,
  tone,
}: {
  detail?: string;
  label: string;
  status: string;
  tone: StatusTone;
}) {
  return <WorkspaceStatusTile detail={detail} label={label} status={status} tone={tone} />;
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
    </ReviewSection>
  );
}
