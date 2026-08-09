"use client";

import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  CircleDot,
  Clock3,
  Play,
  Plus,
  RefreshCcw,
  ShieldAlert,
  UserRoundCheck,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { useSession } from "@/features/auth/session-context";
import {
  createWorkflowRun,
  decideWorkflowApproval,
  fetchWorkflowCatalog,
  fetchWorkflowRun,
  fetchWorkflowRuns,
  fetchWorkflowSummary,
  startWorkflowRun,
} from "@/lib/api/workflows";
import { formatChinaDateTime } from "@/lib/time";
import { cn } from "@/lib/utils";
import type {
  ExecutionMode,
  WorkflowApprovalRead,
  WorkflowCatalogItemRead,
  WorkflowId,
  WorkflowRunCreate,
  WorkflowRunListItemRead,
  WorkflowRunRead,
  WorkflowRunStatus,
  WorkflowRunSummaryRead,
  WorkflowTaskStatus,
} from "@/types/workflow";

type CenterState =
  | { status: "loading" }
  | {
      status: "ready";
      catalog: WorkflowCatalogItemRead[];
      runs: WorkflowRunListItemRead[];
      summary: WorkflowRunSummaryRead;
    }
  | { status: "error"; message: string };

const runStatusLabels: Record<WorkflowRunStatus, string> = {
  OPEN: "待开始",
  IN_REVIEW: "进行中",
  WAITING_HUMAN: "待人工确认",
  BLOCKED: "已阻断",
  COMPLETED: "已完成",
  CANCELLED: "已取消",
};

const taskStatusLabels: Record<WorkflowTaskStatus, string> = {
  PENDING: "待执行",
  IN_PROGRESS: "进行中",
  WAITING_HUMAN: "待人工确认",
  BLOCKED: "已阻断",
  COMPLETED: "已完成",
  CANCELLED: "已取消",
};

const modeLabels: Record<ExecutionMode, string> = {
  AUTOMATED: "自动执行",
  HUMAN_IN_LOOP: "人机协作",
  MANUAL: "人工执行",
};

const initialForm: WorkflowRunCreate = {
  workflow_id: "WA-WF-08",
  object_type: "MonitorEvent",
  object_title: "",
  object_status: "DRAFT",
  execution_mode: "HUMAN_IN_LOOP",
  trigger_reason: "",
  expected_outcome: "",
  allowed_scope: "仅处理本次明确对象与已授权数据。",
  completion_criteria: "正式结果已写入唯一位置、完成回读并明确唯一下一步。",
  as_of: new Date().toISOString(),
  source_ids: [],
  input_versions: {},
  unknowns: [],
  next_action: "核对输入、版本与当前状态。",
};

function runTone(status: WorkflowRunStatus): StatusTone {
  if (status === "COMPLETED") return "ok";
  if (status === "BLOCKED" || status === "CANCELLED") return "failed";
  if (status === "WAITING_HUMAN") return "degraded";
  return "neutral";
}

function taskTone(status: WorkflowTaskStatus): StatusTone {
  if (status === "COMPLETED") return "ok";
  if (status === "BLOCKED" || status === "CANCELLED") return "failed";
  if (status === "WAITING_HUMAN") return "degraded";
  return "neutral";
}

export function WorkflowCenter() {
  const { accessToken } = useSession();
  const [state, setState] = useState<CenterState>({ status: "loading" });
  const [filter, setFilter] = useState<WorkflowRunStatus | "ALL">("ALL");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedRun, setSelectedRun] = useState<WorkflowRunRead | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadCenter = useCallback(async () => {
    if (!accessToken) return;
    try {
      const [catalog, runs, summary] = await Promise.all([
        fetchWorkflowCatalog(accessToken),
        fetchWorkflowRuns(accessToken, filter),
        fetchWorkflowSummary(accessToken),
      ]);
      setState({ status: "ready", catalog, runs, summary });
      setSelectedId((current) => current ?? runs[0]?.id ?? null);
    } catch (error) {
      setState({
        status: "error",
        message: error instanceof Error ? error.message : "工作流运行中心加载失败。",
      });
    }
  }, [accessToken, filter]);

  const loadDetail = useCallback(
    async (runId: string) => {
      if (!accessToken) return;
      setDetailLoading(true);
      try {
        setSelectedRun(await fetchWorkflowRun(accessToken, runId));
      } catch (error) {
        setActionError(error instanceof Error ? error.message : "运行详情加载失败。");
      } finally {
        setDetailLoading(false);
      }
    },
    [accessToken],
  );

  useEffect(() => {
    void loadCenter();
  }, [loadCenter]);

  useEffect(() => {
    if (selectedId) void loadDetail(selectedId);
    else setSelectedRun(null);
  }, [loadDetail, selectedId]);

  async function refreshAfterMutation(runId?: string) {
    await loadCenter();
    if (runId) {
      setSelectedId(runId);
      await loadDetail(runId);
    }
  }

  if (state.status === "loading") {
    return <LoadingState>正在读取工作流目录、运行状态与人工确认...</LoadingState>;
  }

  if (state.status === "error") {
    return (
      <PageStack>
        <Alert variant="destructive"><AlertDescription>{state.message}</AlertDescription></Alert>
        <Button className="self-start" onClick={() => void loadCenter()} type="button" variant="outline">
          <RefreshCcw />重新加载
        </Button>
      </PageStack>
    );
  }

  return (
    <PageStack className="gap-5">
      <section className="flex flex-col gap-4 border-b border-border pb-5 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">工作流运行中心</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
            运行并审计 WealthAtlas 11 条工作流；关键判断始终暂停等待 Human，结果写入拥有对象的正式模块。
          </p>
        </div>
        <CreateWorkflowDialog
          catalog={state.catalog}
          onCreated={(run) => refreshAfterMutation(run.id)}
          token={accessToken ?? ""}
        />
      </section>

      {actionError ? (
        <Alert variant="destructive"><AlertDescription>{actionError}</AlertDescription></Alert>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard icon={UserRoundCheck} label="待人工确认" tone="degraded" value={state.summary.waiting_human} />
        <SummaryCard icon={Clock3} label="进行中" tone="neutral" value={state.summary.in_review} />
        <SummaryCard icon={ShieldAlert} label="已阻断" tone="failed" value={state.summary.blocked} />
        <SummaryCard icon={CheckCircle2} label="今日完成" tone="ok" value={state.summary.completed_today} />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="w-full sm:w-56">
          <Select value={filter} onValueChange={(value) => setFilter(value as WorkflowRunStatus | "ALL")}>
            <SelectTrigger aria-label="筛选运行状态"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="ALL">全部状态</SelectItem>
                {Object.entries(runStatusLabels).map(([value, label]) => (
                  <SelectItem key={value} value={value}>{label}</SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
        <p className="text-sm text-muted-foreground">共 {state.summary.total} 个运行实例</p>
      </div>

      <div className="grid min-w-0 gap-5 2xl:grid-cols-[minmax(0,1fr)_410px]">
        <Card className="min-w-0 shadow-panel">
          <CardHeader>
            <CardTitle className="text-lg">运行实例</CardTitle>
            <CardDescription>每条记录只保留一个对象状态、一名负责人和一个唯一下一步。</CardDescription>
          </CardHeader>
          <CardContent>
            {state.runs.length === 0 ? (
              <EmptyState
                action={<CreateWorkflowDialog catalog={state.catalog} onCreated={(run) => refreshAfterMutation(run.id)} token={accessToken ?? ""} variant="outline" />}
                title="当前筛选下没有 WorkflowRun"
              >
                发起新的运行实例，或切换状态筛选查看已有记录。
              </EmptyState>
            ) : (
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader><TableRow>
                    <TableHead>运行编号 / 工作流</TableHead>
                    <TableHead>对象</TableHead>
                    <TableHead>状态</TableHead>
                    <TableHead>截至时间</TableHead>
                    <TableHead>正式结果位置</TableHead>
                    <TableHead>唯一下一步</TableHead>
                  </TableRow></TableHeader>
                  <TableBody>
                    {state.runs.map((run) => (
                      <TableRow
                        className={cn(selectedId === run.id && "bg-primary/[0.045]")}
                        key={run.id}
                      >
                        <TableCell>
                          <Button
                            className="h-auto justify-start p-0 font-medium"
                            onClick={() => setSelectedId(run.id)}
                            type="button"
                            variant="link"
                          >
                            {run.run_number}
                          </Button>
                          <p className="mt-1 text-xs text-muted-foreground">{run.workflow_id} · {run.workflow_name}</p>
                        </TableCell>
                        <TableCell>
                          <p className="max-w-44 truncate font-medium">{run.object_title}</p>
                          <p className="mt-1 text-xs text-muted-foreground">{run.object_type}</p>
                        </TableCell>
                        <TableCell><StatusPill tone={runTone(run.status)}>{runStatusLabels[run.status]}</StatusPill></TableCell>
                        <TableCell className="whitespace-nowrap text-sm text-muted-foreground">{formatChinaDateTime(run.as_of)}</TableCell>
                        <TableCell><p className="max-w-44 truncate text-sm text-muted-foreground">{run.result_location}</p></TableCell>
                        <TableCell><p className="max-w-52 text-sm leading-5">{run.next_action}</p></TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>

        <WorkflowDetail
          loading={detailLoading}
          onApproval={async (approval, decision) => {
            if (!accessToken || !selectedRun) return;
            setActionError(null);
            try {
              await decideWorkflowApproval(accessToken, selectedRun.id, approval.id, decision, "继续执行当前正式步骤。");
              await refreshAfterMutation(selectedRun.id);
            } catch (error) {
              setActionError(error instanceof Error ? error.message : "人工确认记录失败。");
            }
          }}
          onStart={async () => {
            if (!accessToken || !selectedRun) return;
            setActionError(null);
            try {
              await startWorkflowRun(accessToken, selectedRun.id, selectedRun.tasks[0]?.title ?? selectedRun.next_action);
              await refreshAfterMutation(selectedRun.id);
            } catch (error) {
              setActionError(error instanceof Error ? error.message : "WorkflowRun 启动失败。");
            }
          }}
          run={selectedRun}
        />
      </div>
    </PageStack>
  );
}

function SummaryCard({ icon: Icon, label, tone, value }: { icon: typeof Clock3; label: string; tone: StatusTone; value: number }) {
  const toneClass = { neutral: "text-primary", ok: "text-success", degraded: "text-amber-600", failed: "text-danger" }[tone];
  return <Card><CardContent className="flex items-center gap-4 p-4"><span className={cn("flex size-10 items-center justify-center rounded-full bg-muted", toneClass)}><Icon className="size-5" /></span><div><p className="text-sm text-muted-foreground">{label}</p><p className="text-2xl font-semibold tabular-nums">{value}</p></div></CardContent></Card>;
}

function WorkflowDetail({ loading, onApproval, onStart, run }: { loading: boolean; onApproval: (approval: WorkflowApprovalRead, decision: "APPROVED" | "REVISION_REQUIRED") => Promise<void>; onStart: () => Promise<void>; run: WorkflowRunRead | null }) {
  const pendingApproval = run?.approvals.find((item) => item.decision === "PENDING");
  if (loading) return <Card><CardContent className="p-5"><LoadingState>正在读取运行详情...</LoadingState></CardContent></Card>;
  if (!run) return <Card><CardContent className="p-5"><EmptyState title="选择一条运行实例">从左侧列表选择 WorkflowRun，查看步骤、人工确认、结果回读与审计。</EmptyState></CardContent></Card>;
  return (
    <Card className="h-fit shadow-panel 2xl:sticky 2xl:top-24">
      <CardHeader className="border-b border-border">
        <div className="flex items-start justify-between gap-3"><div><CardTitle className="text-lg">运行详情</CardTitle><CardDescription className="mt-1">{run.run_number}</CardDescription></div><StatusPill tone={runTone(run.status)}>{runStatusLabels[run.status]}</StatusPill></div>
      </CardHeader>
      <CardContent className="flex flex-col gap-5 p-5">
        <section><p className="text-xs font-medium text-muted-foreground">任务身份</p><h2 className="mt-2 font-semibold">{run.workflow_id} · {run.workflow_name}</h2><p className="mt-1 text-sm leading-6 text-muted-foreground">{run.object_title}</p><div className="mt-3 flex flex-wrap gap-2"><Badge variant="secondary">{modeLabels[run.execution_mode]}</Badge><Badge variant="outline">截至 {formatChinaDateTime(run.as_of)}</Badge></div></section>
        <Separator />
        <section><p className="text-xs font-medium text-muted-foreground">步骤时间线</p><ol className="mt-3 flex flex-col gap-3">{run.tasks.map((task) => <li className="grid grid-cols-[auto_1fr] gap-3" key={task.id}><span className={cn("mt-1 size-2 rounded-full bg-border", task.status === "COMPLETED" && "bg-success", task.status === "IN_PROGRESS" && "bg-primary", task.status === "BLOCKED" && "bg-danger")} /><div><div className="flex flex-wrap items-center gap-2"><p className="text-sm font-medium">{task.sequence}. {task.title}</p><StatusPill tone={taskTone(task.status)}>{taskStatusLabels[task.status]}</StatusPill></div><p className="mt-1 text-xs leading-5 text-muted-foreground">{modeLabels[task.execution_mode]} · {task.planned_actor}</p></div></li>)}</ol></section>
        {pendingApproval ? <><Separator /><section className="rounded-md border border-amber-300 bg-amber-50 p-4"><div className="flex items-center gap-2 text-amber-800"><AlertTriangle className="size-4" /><p className="text-sm font-semibold">人工确认问题</p></div><p className="mt-2 text-sm leading-6 text-foreground">{pendingApproval.question}</p><div className="mt-3 flex gap-2"><Button onClick={() => void onApproval(pendingApproval, "APPROVED")} size="sm" type="button">确认通过</Button><Button onClick={() => void onApproval(pendingApproval, "REVISION_REQUIRED")} size="sm" type="button" variant="outline">退回修改</Button></div></section></> : null}
        <Separator />
        <section><p className="text-xs font-medium text-muted-foreground">结果写入 / 回读</p><div className="mt-2 flex items-center justify-between gap-3"><p className="truncate text-sm">{run.result_location}</p><StatusPill tone={run.result_write_status === "VERIFIED" ? "ok" : "neutral"}>{run.result_write_status === "VERIFIED" ? "已回读" : "未完成"}</StatusPill></div></section>
        <section><p className="text-xs font-medium text-muted-foreground">最近审计</p><div className="mt-2 flex flex-col gap-2">{run.audit_events.slice(-3).reverse().map((event) => <div className="grid grid-cols-[auto_1fr] gap-2 text-xs" key={event.id}><CircleDot className="mt-0.5 size-3 text-primary" /><p className="leading-5 text-muted-foreground">{event.message} · {formatChinaDateTime(event.occurred_at)}</p></div>)}</div></section>
        <Separator />
        <section><p className="text-xs font-medium text-muted-foreground">唯一下一步</p><p className="mt-2 text-sm leading-6">{run.next_action}</p>{run.status === "OPEN" ? <Button className="mt-3 w-full justify-between" onClick={() => void onStart()} type="button"><span className="inline-flex items-center gap-2"><Play className="size-4" />开始运行</span><ArrowRight className="size-4" /></Button> : null}</section>
      </CardContent>
    </Card>
  );
}

function CreateWorkflowDialog({ catalog, onCreated, token, variant = "default" }: { catalog: WorkflowCatalogItemRead[]; onCreated: (run: WorkflowRunRead) => Promise<void>; token: string; variant?: "default" | "outline" }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<WorkflowRunCreate>(initialForm);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const selected = useMemo(() => catalog.find((item) => item.workflow_id === form.workflow_id), [catalog, form.workflow_id]);
  async function submit() {
    setSubmitting(true); setError(null);
    try {
      const run = await createWorkflowRun(token, { ...form, as_of: new Date().toISOString(), result_location: selected?.default_result_location });
      setOpen(false); setForm(initialForm); await onCreated(run);
    } catch (submissionError) {
      setError(submissionError instanceof Error ? submissionError.message : "WorkflowRun 创建失败。");
    } finally { setSubmitting(false); }
  }
  return <Dialog open={open} onOpenChange={setOpen}><DialogTrigger asChild><Button type="button" variant={variant}><Plus />发起工作流</Button></DialogTrigger><DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto"><DialogHeader><DialogTitle>发起 WorkflowRun</DialogTitle><DialogDescription>启动条件必须同时明确对象、产物、范围、负责人、完成标准和唯一下一步。</DialogDescription></DialogHeader>{error ? <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert> : null}<FieldGroup className="gap-4"><div className="grid gap-4 sm:grid-cols-2"><Field><FieldLabel htmlFor="workflow-id">工作流</FieldLabel><Select value={form.workflow_id} onValueChange={(value) => setForm((current) => ({ ...current, workflow_id: value as WorkflowId }))}><SelectTrigger id="workflow-id"><SelectValue /></SelectTrigger><SelectContent><SelectGroup>{catalog.map((item) => <SelectItem key={item.workflow_id} value={item.workflow_id}>{item.workflow_id} · {item.name}</SelectItem>)}</SelectGroup></SelectContent></Select></Field><Field><FieldLabel htmlFor="workflow-object-type">对象类型</FieldLabel><Input id="workflow-object-type" onChange={(event) => setForm((current) => ({ ...current, object_type: event.target.value }))} value={form.object_type} /></Field></div><Field><FieldLabel htmlFor="workflow-object-title">对象</FieldLabel><Input id="workflow-object-title" onChange={(event) => setForm((current) => ({ ...current, object_title: event.target.value }))} placeholder="本次工作流处理的明确对象" value={form.object_title} /></Field><Field><FieldLabel htmlFor="workflow-trigger">触发原因</FieldLabel><Textarea id="workflow-trigger" onChange={(event) => setForm((current) => ({ ...current, trigger_reason: event.target.value }))} value={form.trigger_reason} /></Field><Field><FieldLabel htmlFor="workflow-outcome">预期产物</FieldLabel><Textarea id="workflow-outcome" onChange={(event) => setForm((current) => ({ ...current, expected_outcome: event.target.value }))} value={form.expected_outcome} /></Field><Field><FieldLabel htmlFor="workflow-scope">允许范围</FieldLabel><Textarea id="workflow-scope" onChange={(event) => setForm((current) => ({ ...current, allowed_scope: event.target.value }))} value={form.allowed_scope} /></Field><Field><FieldLabel htmlFor="workflow-criteria">完成标准</FieldLabel><Textarea id="workflow-criteria" onChange={(event) => setForm((current) => ({ ...current, completion_criteria: event.target.value }))} value={form.completion_criteria} /></Field><Field><FieldLabel htmlFor="workflow-next">唯一下一步</FieldLabel><Input id="workflow-next" onChange={(event) => setForm((current) => ({ ...current, next_action: event.target.value }))} value={form.next_action} /></Field></FieldGroup><div className="rounded-md border border-border bg-muted/30 p-3 text-sm text-muted-foreground"><p className="font-medium text-foreground">将创建 {selected?.steps.length ?? 0} 个正式步骤</p><p className="mt-1">结果位置：{selected?.default_result_location}</p></div><DialogFooter><Button disabled={submitting || !form.object_title || !form.trigger_reason || !form.expected_outcome} onClick={() => void submit()} type="button">{submitting ? "正在创建..." : "创建运行实例"}</Button></DialogFooter></DialogContent></Dialog>;
}
