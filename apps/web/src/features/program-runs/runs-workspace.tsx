"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { lazy, Suspense, useRef, useState } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { createRequestId } from "@/lib/api/core";
import {
  fetchRunEnvironments,
  fetchRuns,
  submitRun,
} from "@/lib/api/program-runs";
import { formatChinaDateTime } from "@/lib/time";
import type { RunSubmission } from "@/types/program-run";

import { duration, RunPhase, statusLabels } from "./run-presenters";
import { RunSubmissionDialog } from "./run-submission-dialog";

const RunDetailPanel = lazy(() =>
  import("./run-detail").then((module) => ({ default: module.RunDetailPanel })),
);

export function RunsWorkspace() {
  const { accessToken, user } = useSession();
  return accessToken && user ? (
    <Console key={user.id} token={accessToken} owner={user.id} canValidate={
      user.roles?.some((role) => ["admin", "operator", "researcher"].includes(role)) ?? false
    } />
  ) : (
    <LoginRequiredState>登录后查看本人运行并发起计算。</LoginRequiredState>
  );
}

function Console({ token, owner, canValidate }: { token: string; owner: string; canValidate: boolean }) {
  const router = useRouter();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const [creating, setCreating] = useState(false);
  const submissionTrigger = useRef<HTMLButtonElement>(null);
  const request = useRef<{ payload: string; key: string } | null>(null);
  const rawStatus = params.get("status") ?? params.get("runStatus") ?? "all";
  const status = Object.hasOwn(statusLabels, rawStatus) ? rawStatus : "all";
  const rawOperation = params.get("operation");
  const operation = rawOperation === "factor.evaluate" || rawOperation === "strategy.run" || rawOperation === "backtest.fixed" || rawOperation === "model.baseline" || rawOperation === "model.validate"
    ? rawOperation : undefined;
  const before = params.get("before") ?? undefined;
  const selected = params.get("runId");
  const baseKey = ["program-runs", owner];
  const environments = useQuery({
    queryKey: [...baseKey, "environments"],
    queryFn: ({ signal }) => fetchRunEnvironments(token, signal),
    retry: false,
    gcTime: 0,
    staleTime: 30000,
  });
  const runs = useQuery({
    queryKey: [...baseKey, "list", status, operation, before],
    queryFn: ({ signal }) => fetchRuns(token, status, before, signal, operation),
    retry: false,
    staleTime: 0,
    gcTime: 0,
    refetchInterval: 5000,
  });
  function workspaceHref(updates: Record<string, string | null>, hash = "") {
    const query = new URLSearchParams(params.toString());
    if (Object.hasOwn(updates, "runId") && updates.runId !== selected) {
      query.delete("backtestSection");
      query.delete("backtestPage");
      query.delete("backtestRow");
      query.delete("compareVariant");
    }
    Object.entries(updates).forEach(([key, value]) => {
      if (value === null) query.delete(key);
      else query.set(key, value);
    });
    return `/tasks/runs${query.size ? `?${query}` : ""}${hash}`;
  }
  function navigate(updates: Record<string, string | null>, hash = "") {
    router.push(workspaceHref(updates, hash));
  }
  function select(id: string, target?: "backtest.fixed" | "model.validate") {
    navigate(target ? { runId: id, operation: target, status: "all", before: null } : { runId: id }, "#run-detail");
  }
  const submission = useMutation({
    mutationFn: (body: RunSubmission) => {
      const payload = JSON.stringify(body);
      if (request.current?.payload !== payload)
        request.current = { payload, key: createRequestId() };
      return submitRun(token, body, request.current.key);
    },
    onSuccess: async (result) => {
      request.current = null;
      setCreating(false);
      navigate(
        {
          runId: result.run.run_id,
          before: null,
          status: "all",
          runStatus: null,
          operation: null,
        },
        "#run-detail",
      );
      await queryClient.invalidateQueries({ queryKey: baseKey });
    },
  });
  const ready = environments.data?.some(
    (item) => (!item.operation || item.operation === "risk.calculate") && item.execution_enabled && item.dispatch_enabled,
  );
  return (
    <PageStack>
      <PageIntroCard
        title="程序运行"
        description="从原运行查看已保存的结果、失败原因和重试记录。"
        actions={
          <>
            <Button
              ref={submissionTrigger}
              onClick={() => {
                submission.reset();
                setCreating(true);
              }}
              disabled={!ready}
            >
              <Plus data-icon="inline-start" />
              发起风险计算
            </Button>
            <Button
              variant="outline"
              disabled={runs.isFetching}
              onClick={() =>
                void queryClient.invalidateQueries({ queryKey: baseKey })
              }
            >
              <RefreshCw data-icon="inline-start" />
              刷新运行
            </Button>
          </>
        }
      />
      {environments.isError ? (
        <ApiErrorAlert
          error={environments.error}
          onRetry={() => void environments.refetch()}
        />
      ) : environments.isPending ? (
        <LoadingState>正在读取可用执行环境…</LoadingState>
      ) : !ready ? (
        <Alert>
          <AlertTitle>执行服务尚未启用</AlertTitle>
          <AlertDescription>
            仍可查看本人历史运行。执行服务启用后可发起新的风险计算。
          </AlertDescription>
        </Alert>
      ) : null}
      {params.get("object") && params.get("object") !== "risk" ? (
        <Alert>
          <AlertTitle>当前提供风险计算运行</AlertTitle>
          <AlertDescription>
            其他领域运行尚未接入此控制台，以下列表仅包含当前已接通的程序运行。
          </AlertDescription>
        </Alert>
      ) : null}
      {rawStatus !== status ? (
        <Alert>
          <AlertTitle>已忽略无效状态筛选</AlertTitle>
          <AlertDescription>
            当前显示全部状态，可重新选择筛选。
          </AlertDescription>
        </Alert>
      ) : null}
      <Card>
        <CardHeader className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <CardTitle>我的运行</CardTitle>
            <CardDescription>
              按创建时间从新到旧，每页最多 20 条。
            </CardDescription>
          </div>
          <FieldGroup className="grid gap-3 sm:w-auto sm:grid-cols-2">
            <Field>
              <FieldLabel htmlFor="run-operation-filter">运行类型</FieldLabel>
              <Select
                value={operation ?? "all"}
                onValueChange={(value) => navigate({
                  operation: value === "all" ? null : value, before: null, runId: null,
                })}
              >
                <SelectTrigger id="run-operation-filter"><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup>
                  <SelectItem value="all">全部类型</SelectItem>
                  <SelectItem value="factor.evaluate">固定因子评估</SelectItem>
                  <SelectItem value="strategy.run">策略执行</SelectItem>
                  <SelectItem value="backtest.fixed">固定回测</SelectItem>
                  <SelectItem value="model.baseline">基线训练与预测</SelectItem>
                  <SelectItem value="model.validate">模型开发验证</SelectItem>
                </SelectGroup></SelectContent>
              </Select>
            </Field>
            <Field>
              <FieldLabel htmlFor="run-filter">运行状态</FieldLabel>
              <Select
                value={status}
                onValueChange={(value) =>
                  navigate({
                    status: value,
                    runStatus: null,
                    before: null,
                    runId: null,
                  })
                }
              >
                <SelectTrigger id="run-filter">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {Object.entries(statusLabels).map(([value, label]) => (
                      <SelectItem key={value} value={value}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
          </FieldGroup>
        </CardHeader>
        <CardContent className="flex min-w-0 flex-col gap-4">
          {runs.isPending ? (
            <LoadingState>正在读取本人运行…</LoadingState>
          ) : runs.isError ? (
            <ApiErrorAlert
              error={runs.error}
              onRetry={() => void runs.refetch()}
            />
          ) : runs.data.items.length === 0 ? (
            <EmptyState
              title="当前没有匹配的运行"
              action={
                <Button
                  variant="outline"
                  onClick={() =>
                    ready
                      ? setCreating(true)
                      : navigate({ status: "all", before: null })
                  }
                >
                  {ready ? "发起第一条运行" : "查看全部状态"}
                </Button>
              }
            >
              可以调整筛选，或提交固定输入开始一次计算。
            </EmptyState>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>运行</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead className="whitespace-nowrap">尝试</TableHead>
                  <TableHead className="hidden md:table-cell">
                    排队 / 执行
                  </TableHead>
                  <TableHead className="hidden lg:table-cell">
                    创建时间
                  </TableHead>
                  <TableHead>操作</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {runs.data.items.map((run) => (
                  <TableRow
                    key={run.run_id}
                    data-state={
                      selected === run.run_id ? "selected" : undefined
                    }
                  >
                    <TableCell>
                      <p className="font-medium">{run.operation === "model.validate" ? "模型开发验证" : run.operation === "model.baseline" ? "基线训练与预测" : run.operation === "backtest.fixed" ? "固定回测" : run.operation === "strategy.run" ? "策略执行" : run.operation === "factor.evaluate" ? "固定因子评估" : run.operation === "dataset.check" ? "输入就绪验证" : run.operation === "dataset.create" ? "Dataset 构建" : run.operation === "data.prepare" ? "数据准备" : "风险计算"}</p>
                      {run.factor_evaluation ? (
                        <p className="break-all text-xs text-muted-foreground">
                          {run.factor_evaluation.factor} · {run.factor_evaluation.horizon} 个交易日 · {run.factor_evaluation.direction === 1 ? "正向" : "反向"}
                        </p>
                      ) : null}
                      <p className="font-mono text-xs text-muted-foreground">
                        {run.run_id.slice(0, 8)}
                      </p>
                    </TableCell>
                    <TableCell>
                      <RunPhase phase={run.phase} />
                    </TableCell>
                    <TableCell className="whitespace-nowrap">
                      {run.attempt_number} / {run.max_attempts}
                    </TableCell>
                    <TableCell className="hidden text-xs md:table-cell">
                      {duration(run.queue_ms)} / {duration(run.execution_ms)}
                    </TableCell>
                    <TableCell className="hidden text-xs lg:table-cell">
                      {formatChinaDateTime(run.created_at)}
                    </TableCell>
                    <TableCell>
                      <Button asChild size="sm" variant="outline">
                        <Link
                          aria-label={`查看运行 ${run.run_id}`}
                          href={workspaceHref({ runId: run.run_id }, "#run-detail")}
                        >
                          详情
                        </Link>
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-muted-foreground">
              仅显示本人运行 · 每 5 秒刷新列表
            </p>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={!before}
                onClick={() => navigate({ before: null })}
              >
                返回最新
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={!runs.data?.next_cursor}
                onClick={() =>
                  navigate({ before: runs.data?.next_cursor ?? null })
                }
              >
                更早运行
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
      <section
        id="run-detail"
        aria-label="所选运行"
        className="min-w-0 scroll-mt-6"
      >
        {selected ? (
          <Suspense fallback={<LoadingState>正在打开运行详情…</LoadingState>}>
            <RunDetailPanel
              canValidate={canValidate}
              key={selected}
              token={token}
              owner={owner}
              runId={selected}
              onSelect={select}
            />
          </Suspense>
        ) : (
          <EmptyState title="选择一个运行">
            从列表打开详情，查看输入、执行记录、结果和可用恢复动作。
          </EmptyState>
        )}
      </section>
      {creating && environments.data ? (
        <RunSubmissionDialog
          open
          triggerRef={submissionTrigger}
          environments={environments.data.filter((e) => !e.operation || e.operation === "risk.calculate")}
          pending={submission.isPending}
          error={submission.error}
          onOpenChange={setCreating}
          onSubmit={(body) => submission.mutate(body)}
        />
      ) : null}
    </PageStack>
  );
}
