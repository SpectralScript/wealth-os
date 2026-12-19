"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";
import {
  AlertOctagon,
  ArrowRight,
  CheckCircle2,
  CircleDashed,
  ClipboardCheck,
  Database,
  Landmark,
  ListChecks,
  LockKeyhole,
  SearchCheck,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { PortfolioSetupDialog } from "@/features/trading/portfolio-setup-dialog";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { cn } from "@/lib/utils";

import type {
  DashboardWorkflow,
  DashboardWorkflowIconKey,
  DashboardWorkflowStatus,
  DashboardWorkflowStep,
} from "./dashboard-workflow-model";

const workflowIcons: Record<DashboardWorkflowIconKey, LucideIcon> = {
  data: Database,
  execution: ListChecks,
  ledger: Landmark,
  research: SearchCheck,
  review: ClipboardCheck,
  risk: ShieldCheck,
};

const workflowStatusIcons: Record<DashboardWorkflowStatus, LucideIcon> = {
  action: CircleDashed,
  blocked: AlertOctagon,
  completed: CheckCircle2,
  waiting: LockKeyhole,
};

const workflowStatusTones: Record<DashboardWorkflowStatus, StatusTone> = {
  action: "degraded",
  blocked: "failed",
  completed: "ok",
  waiting: "neutral",
};

type InvestmentWorkflowCardProps = {
  accessToken: string;
  workflow: DashboardWorkflow;
  onPortfolioCreated: () => Promise<void> | void;
};

export function InvestmentWorkflowCard({
  accessToken,
  workflow,
  onPortfolioCreated,
}: InvestmentWorkflowCardProps) {
  const currentStep = workflow.currentStep;

  return (
    <Card className="overflow-hidden border-primary/15 bg-card/95 shadow-panel" id="investment-workflow">
      <CardHeader className="border-b border-border bg-muted/20">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex flex-col gap-1.5">
            <CardTitle className="text-xl">量化投资闭环</CardTitle>
            <CardDescription>
              系统根据真实数据、账户、研究、风控、执行和复盘状态，自动决定下一步。
            </CardDescription>
          </div>
          <StatusPill tone={currentStep ? workflowStatusTones[currentStep.status] : "ok"}>
            已完成 {workflow.completedCount}/{workflow.totalCount}
          </StatusPill>
        </div>
      </CardHeader>
      <CardContent className="grid gap-0 p-0 xl:grid-cols-[0.78fr_1.22fr]">
        <section className="flex flex-col justify-between gap-6 border-b border-border bg-primary/[0.035] p-5 sm:p-6 xl:border-b-0 xl:border-r" aria-labelledby="current-mission-title">
          {currentStep ? (
            <>
              <ContentLayout>
                <div className="flex items-center gap-2">
                  <StatusPill tone={workflowStatusTones[currentStep.status]}>
                    当前任务 · {currentStep.statusLabel}
                  </StatusPill>
                </div>
                <ContentLayout spacing="tight">
                  <h2 className="text-2xl font-semibold tracking-tight" id="current-mission-title">
                    {currentStep.title}
                  </h2>
                  <p className="text-sm leading-6 text-muted-foreground">{currentStep.description}</p>
                </ContentLayout>
                <div className="rounded-md border border-border bg-background/80 p-4">
                  <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">状态证据</p>
                  <p className="mt-2 text-sm leading-6 text-foreground">{currentStep.evidence}</p>
                </div>
              </ContentLayout>
              <WorkflowAction
                accessToken={accessToken}
                onPortfolioCreated={onPortfolioCreated}
                step={currentStep}
              />
            </>
          ) : (
            <ContentLayout spacing="compact">
              <StatusPill tone="ok">本期流程完成</StatusPill>
              <h2 className="text-2xl font-semibold tracking-tight" id="current-mission-title">
                当前没有必须推进的步骤
              </h2>
              <p className="text-sm leading-6 text-muted-foreground">
                可以回看复盘结论，或等待新的数据、事件和研究信号进入流程。
              </p>
              <Button asChild className="self-start">
                <Link href="/reviews/decisions">
                  查看本期复盘
                  <ArrowRight data-icon="inline-end" />
                </Link>
              </Button>
            </ContentLayout>
          )}
        </section>

        <ol className="grid content-start gap-0" aria-label="投资决策流程状态">
          {workflow.steps.map((step, index) => (
            <WorkflowStepRow
              accessToken={accessToken}
              index={index}
              key={step.key}
              onPortfolioCreated={onPortfolioCreated}
              step={step}
            />
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}

function WorkflowStepRow({
  accessToken,
  index,
  onPortfolioCreated,
  step,
}: {
  accessToken: string;
  index: number;
  onPortfolioCreated: () => Promise<void> | void;
  step: DashboardWorkflowStep;
}) {
  const Icon = workflowIcons[step.iconKey];
  const StatusIcon = workflowStatusIcons[step.status];

  return (
    <li
      className={cn(
        "grid gap-3 border-b border-border p-4 last:border-b-0 sm:grid-cols-[auto_1fr_auto] sm:items-center",
        step.isCurrent ? "bg-primary/[0.035]" : "bg-card",
      )}
    >
      <span className={cn(
        "flex size-10 items-center justify-center rounded-md border border-border bg-muted/30 text-muted-foreground",
        step.status === "completed" ? "border-success/25 bg-success/10 text-success" : null,
        step.status === "blocked" ? "border-danger/30 bg-danger/10 text-danger" : null,
      )}>
        <Icon className="size-5" />
      </span>
      <span className="min-w-0">
        <span className="flex flex-wrap items-center gap-2">
          <span className="font-semibold text-foreground">{index + 1}. {step.title}</span>
          <span className={cn(
            "inline-flex items-center gap-1 text-xs font-medium",
            step.status === "completed" ? "text-success" : null,
            step.status === "blocked" ? "text-danger" : null,
            step.status === "action" ? "text-warning" : null,
            step.status === "waiting" ? "text-muted-foreground" : null,
          )}>
            <StatusIcon className="size-3.5" />
            {step.statusLabel}
          </span>
        </span>
        <span className="mt-1 block text-sm leading-5 text-muted-foreground">{step.evidence}</span>
      </span>
      {step.status === "completed" ||
      (step.actionType === "portfolio-setup" && !step.isCurrent) ? (
        <WorkflowAction
          accessToken={accessToken}
          compact
          onPortfolioCreated={onPortfolioCreated}
          step={step}
        />
      ) : null}
    </li>
  );
}

function WorkflowAction({
  accessToken,
  compact = false,
  onPortfolioCreated,
  step,
}: {
  accessToken: string;
  compact?: boolean;
  onPortfolioCreated: () => Promise<void> | void;
  step: DashboardWorkflowStep;
}) {
  if (!step.actionLabel || step.status === "waiting") {
    return null;
  }

  if (step.actionType === "portfolio-setup") {
    return (
      <PortfolioSetupDialog
        accessToken={accessToken}
        compact={compact}
        onCreated={onPortfolioCreated}
      />
    );
  }

  return (
    <Button asChild className={cn(compact ? "justify-between sm:min-w-36" : "self-start")} size={compact ? "sm" : "default"} variant={step.status === "completed" ? "outline" : "default"}>
      <Link href={step.href}>
        {step.actionLabel}
        <ArrowRight data-icon="inline-end" />
      </Link>
    </Button>
  );
}
