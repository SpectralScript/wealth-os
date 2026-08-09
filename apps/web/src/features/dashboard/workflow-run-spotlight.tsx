"use client";

import Link from "next/link";
import { ArrowRight, Clock3, ShieldAlert, UserRoundCheck, Workflow } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { fetchWorkflowRuns, fetchWorkflowSummary } from "@/lib/api/workflows";
import { formatChinaDateTime } from "@/lib/time";
import type { WorkflowRunListItemRead, WorkflowRunStatus, WorkflowRunSummaryRead } from "@/types/workflow";

type SpotlightState =
  | { status: "loading" }
  | { status: "ready"; runs: WorkflowRunListItemRead[]; summary: WorkflowRunSummaryRead }
  | { status: "error" };

const labels: Record<WorkflowRunStatus, string> = {
  OPEN: "待开始",
  IN_REVIEW: "进行中",
  WAITING_HUMAN: "待人工确认",
  BLOCKED: "已阻断",
  COMPLETED: "已完成",
  CANCELLED: "已取消",
};

function tone(status: WorkflowRunStatus): StatusTone {
  if (status === "COMPLETED") return "ok";
  if (status === "BLOCKED" || status === "CANCELLED") return "failed";
  if (status === "WAITING_HUMAN") return "degraded";
  return "neutral";
}

const priority: Record<WorkflowRunStatus, number> = {
  BLOCKED: 0,
  WAITING_HUMAN: 1,
  IN_REVIEW: 2,
  OPEN: 3,
  COMPLETED: 4,
  CANCELLED: 5,
};

export function WorkflowRunSpotlight({ accessToken }: { accessToken: string }) {
  const [state, setState] = useState<SpotlightState>({ status: "loading" });

  useEffect(() => {
    let mounted = true;
    Promise.all([fetchWorkflowRuns(accessToken), fetchWorkflowSummary(accessToken)])
      .then(([runs, summary]) => {
        if (mounted) setState({ status: "ready", runs, summary });
      })
      .catch(() => {
        if (mounted) setState({ status: "error" });
      });
    return () => { mounted = false; };
  }, [accessToken]);

  if (state.status === "loading") return <LoadingState>正在读取工作流状态...</LoadingState>;
  if (state.status === "error") return null;

  const activeRuns = [...state.runs]
    .filter((run) => !["COMPLETED", "CANCELLED"].includes(run.status))
    .sort((left, right) => priority[left.status] - priority[right.status])
    .slice(0, 4);
  const current = activeRuns[0];

  return (
    <Card className="overflow-hidden border-primary/20 shadow-panel">
      <CardHeader className="border-b border-border bg-muted/20 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <CardTitle className="text-xl">现在先处理</CardTitle>
          <CardDescription className="mt-1">优先显示阻断、待人工确认和正在执行的 WorkflowRun。</CardDescription>
        </div>
        <Button asChild size="sm" variant="outline"><Link href="/workflows"><Workflow />查看运行中心</Link></Button>
      </CardHeader>
      <CardContent className="grid gap-0 p-0 xl:grid-cols-[0.9fr_1.1fr]">
        <section className="border-b border-border bg-primary/[0.03] p-5 xl:border-b-0 xl:border-r">
          {current ? <><div className="flex items-center justify-between gap-3"><StatusPill tone={tone(current.status)}>{labels[current.status]}</StatusPill><p className="text-xs text-muted-foreground">{current.workflow_id}</p></div><h2 className="mt-4 text-xl font-semibold">{current.object_title}</h2><p className="mt-2 text-sm leading-6 text-muted-foreground">{current.workflow_name} · 截至 {formatChinaDateTime(current.as_of)}</p><div className="mt-4 rounded-md border border-border bg-background p-3"><p className="text-xs font-medium text-muted-foreground">唯一下一步</p><p className="mt-1 text-sm leading-6">{current.next_action}</p></div><Button asChild className="mt-4"><Link href="/workflows">去处理<ArrowRight /></Link></Button></> : <EmptyState actionItems={[{ href: "/workflows", label: "发起工作流" }]} title="没有待处理 WorkflowRun">仍应按计划检查数据、风险、研究和复盘，不把空队列理解为无需巡检。</EmptyState>}
        </section>
        <section className="p-5">
          <div className="grid grid-cols-3 gap-3 border-b border-border pb-4 text-center"><Summary icon={UserRoundCheck} label="待确认" value={state.summary.waiting_human} /><Summary icon={Clock3} label="进行中" value={state.summary.in_review} /><Summary icon={ShieldAlert} label="阻断" value={state.summary.blocked} /></div>
          <div className="mt-3 flex flex-col divide-y divide-border">{activeRuns.map((run) => <Link className="grid gap-2 py-3 text-sm transition hover:text-primary sm:grid-cols-[1fr_auto]" href="/workflows" key={run.id}><span><span className="font-medium">{run.workflow_id} · {run.object_title}</span><span className="mt-1 block text-xs text-muted-foreground">{run.next_action}</span></span><StatusPill tone={tone(run.status)}>{labels[run.status]}</StatusPill></Link>)}</div>
        </section>
      </CardContent>
    </Card>
  );
}

function Summary({ icon: Icon, label, value }: { icon: typeof Clock3; label: string; value: number }) {
  return <div><Icon className="mx-auto size-4 text-muted-foreground" /><p className="mt-1 text-xl font-semibold tabular-nums">{value}</p><p className="text-xs text-muted-foreground">{label}</p></div>;
}
