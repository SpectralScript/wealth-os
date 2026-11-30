"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { factorComparisonHref } from "@/lib/api/factor-comparisons";
import { useState } from "react";

import { Fact } from "@/components/ui/fact-grid";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { useNotifications } from "@/components/ui/notification";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiClientError, createRequestId } from "@/lib/api/core";
import {
  cancelRun,
  fetchRunDetail,
  fetchRunEvents,
  readRunResult,
  restoreRunResult,
  retryRun,
} from "@/lib/api/program-runs";
import { formatChinaDateTime } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorEvaluationFacts } from "@/features/factors/factor-evaluation-facts";

import { duration, failureMessage, RunPhase } from "./run-presenters";
import { BacktestDetails } from "./backtest-details";
import { BacktestOverview } from "./backtest-overview";
import { BacktestProvenance } from "./backtest-provenance";
import { FixedRunReport } from "./fixed-run-report";
import { FixedBacktestFacts, FixedBacktestLauncher } from "./fixed-backtest";
import { reportOperation, validateReportResult } from "./run-report-export";
import { COMPARISONS_PATH } from "@/lib/api/model-comparisons";

import { ModelValidationFacts, ModelValidationRuns } from "./model-validation";
import { StrategyComparison } from "./strategy-comparison";
import { StrategyModelFacts } from "./strategy-model-facts";
import { StrategyResultFacts } from "./strategy-result-facts";

export function RunDetailPanel({
  token,
  owner,
  runId,
  onSelect,
  canValidate,
}: {
  token: string;
  owner: string;
  runId: string;
  onSelect: (id: string, target?: "backtest.fixed" | "model.validate") => void;
  canValidate: boolean;
}) {
  const queryClient = useQueryClient();
  const { notify } = useNotifications();
  const [eventBefore, setEventBefore] = useState<string>();
  const [keys] = useState(() => ({
    cancel: createRequestId(),
    retry: createRequestId(),
  }));
  const baseKey = ["program-runs", owner];
  const detail = useQuery({
    queryKey: [...baseKey, "detail", runId],
    queryFn: ({ signal }) => fetchRunDetail(token, runId, signal),
    retry: false,
    staleTime: 0,
    gcTime: 0,
    refetchInterval: (query) =>
      query.state.data &&
      ["QUEUED", "RUNNING"].includes(query.state.data.summary.status)
        ? 3000
        : false,
  });
  const running = Boolean(
    detail.data && ["QUEUED", "RUNNING"].includes(detail.data.summary.status),
  );
  const events = useQuery({
    queryKey: [...baseKey, "events", runId, eventBefore],
    queryFn: ({ signal }) => fetchRunEvents(token, runId, eventBefore, signal),
    enabled: detail.isSuccess,
    retry: false,
    gcTime: 0,
    staleTime: 0,
    refetchInterval: running && !eventBefore ? 3000 : false,
  });
  const command = useMutation({
    mutationFn: (action: "cancel" | "retry" | "restore") => {
      const version = detail.data!.summary.lock_version;
      return action === "cancel"
        ? cancelRun(token, runId, version, keys.cancel)
        : action === "retry"
          ? retryRun(token, runId, version, keys.retry)
          : restoreRunResult(token, runId, version);
    },
    onSuccess: async (result, action) => {
      await queryClient.invalidateQueries({ queryKey: baseKey });
      if (action === "retry") onSelect(result.run.run_id);
      notify({
        message:
          action === "retry"
            ? "已按原输入新建重试运行。"
            : action === "restore"
              ? "已通过原引用验证并修复结果展示。"
              : result.run.status === "CANCELLED"
                ? "运行已取消。"
                : "取消请求已记录，等待确认退出。",
        variant: "success",
      });
    },
    onError: async (error) => {
      if (error instanceof ApiClientError && error.status === 409)
        await queryClient.invalidateQueries({ queryKey: baseKey });
    },
  });
  const result = useMutation({
    mutationFn: async () => {
      const current = await readRunResult(token, runId);
      const operation = reportOperation(detail.data?.summary.operation ?? "");
      return operation ? validateReportResult(operation, detail.data?.result_reference, current) : current;
    },
  });
  if (detail.isPending) return <LoadingState>正在读取运行详情…</LoadingState>;
  if (detail.isError)
    return (
      <ApiErrorAlert
        error={detail.error}
        onRetry={() => void detail.refetch()}
      />
    );
  const data = detail.data;
  const run = data.summary;
  const strategySnapshot = run.operation === "strategy.run"
    ? data.input_snapshot.snapshot as Partial<OpenApiSchemas["StrategyExecutionSnapshot"]> | undefined
    : undefined;
  const value = result.isSuccess ? result.data.result : data.result_projection;
  return (
    <div className="flex min-w-0 flex-col gap-5">
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <CardTitle>{run.operation === "model.validate" ? "模型开发验证详情" : run.operation === "model.baseline" ? "基线训练详情" : run.operation === "backtest.fixed" ? "固定回测详情" : "运行详情"}</CardTitle>
            <RunPhase phase={run.phase} />
          </div>
          <CardDescription className="break-all">{run.operation === "strategy.run" ? "宿主 ProgramRun · " : ""}{runId}</CardDescription>
        </CardHeader>
        <CardContent className="flex min-w-0 flex-col gap-5">
          {run.phase === "cancelling" ? (
            <Alert>
              <AlertTitle>等待确认退出</AlertTitle>
              <AlertDescription>
                已记录取消请求，执行进程回收后才会确认取消。当前仍可能保留运行租约。
              </AlertDescription>
            </Alert>
          ) : null}
          {run.phase === "retry_wait" ? (
            <Alert>
              <AlertTitle>按固定输入等待重试</AlertTitle>
              <AlertDescription>
                第 {run.attempt_number} 次尝试最早于{" "}
                {formatChinaDateTime(run.retry_not_before)}{" "}
                开始；这是重新执行，尚未开始计算。
              </AlertDescription>
            </Alert>
          ) : null}
          {run.failure_code ? (
            <Alert
              variant={run.status === "FAILED" ? "destructive" : "default"}
            >
              <AlertTitle>
                {run.status === "FAILED" ? "本次运行未完成" : "已有尝试失败"}
              </AlertTitle>
              <AlertDescription>
                {failureMessage(run.failure_code)}{" "}
                <code>{run.failure_code}</code>
              </AlertDescription>
            </Alert>
          ) : null}
          <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Fact label="创建时间">{formatChinaDateTime(run.created_at)}</Fact>
            <Fact label="排队累计">{duration(run.queue_ms)}</Fact>
            <Fact label="执行耗时">{duration(run.execution_ms)}</Fact>
            <Fact label="尝试次数">
              {run.attempt_number} / {run.max_attempts}
            </Fact>
          </dl>
          <p className="text-xs text-muted-foreground">
            时间来自宿主记录，执行耗时包含中断等待，不代表处理器用时。状态采样于{" "}
            {formatChinaDateTime(data.sampled_at)}。
          </p>
          {run.retry_of_run_id ? (
            <p className="text-sm">
              重试来源：
              <Link
                className="break-all text-primary underline underline-offset-4"
                href={`/tasks/runs?runId=${encodeURIComponent(run.retry_of_run_id)}#run-detail`}
              >
                {run.retry_of_run_id}
              </Link>
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2" aria-label="运行操作">
            {run.can_cancel ? (
              <Button
                variant="outline"
                disabled={command.isPending}
                onClick={() => command.mutate("cancel")}
              >
                取消运行
              </Button>
            ) : null}
            {run.can_retry ? (
              <Button
                disabled={command.isPending}
                onClick={() => command.mutate("retry")}
              >
                按原输入新建重试
              </Button>
            ) : null}
            {run.status === "SUCCEEDED" && run.has_result ? (
              <>
                <Button
                  variant="outline"
                  disabled={result.isPending || command.isPending}
                  onClick={() => result.mutate()}
                >
                  {result.isPending ? "正在验真…" : "读取原始结果"}
                </Button>
                <Button
                  variant="outline"
                  disabled={command.isPending || result.isPending}
                  onClick={() => command.mutate("restore")}
                >
                  校验并修复结果摘要
                </Button>
                {run.operation === "model.validate" ? (
                  <Button asChild variant="outline">
                    <Link href={`${COMPARISONS_PATH}&baselineRunId=${encodeURIComponent(run.run_id)}`}>用作比较基线</Link>
                  </Button>
                ) : null}
              </>
            ) : null}
            {run.operation === "model.validate" && typeof data.input_snapshot.baseline_run_id === "string" ? (
              <Button asChild variant="outline">
                <Link href={`/tasks/runs?operation=model.baseline&runId=${encodeURIComponent(data.input_snapshot.baseline_run_id)}#run-detail`}>回到基线</Link>
              </Button>
            ) : null}
            <Button
              variant="ghost"
              disabled={detail.isFetching}
              onClick={() =>
                void queryClient.invalidateQueries({ queryKey: baseKey })
              }
            >
              刷新详情
            </Button>
          </div>
          {command.isPending ? (
            <p role="status" className="text-sm text-muted-foreground">
              正在提交操作，请稍候…
            </p>
          ) : null}
          {command.isError ? <ApiErrorAlert error={command.error} /> : null}
          {result.isError ? <ApiErrorAlert error={result.error} onRetry={() => result.mutate()} /> : null}
        </CardContent>
      </Card>
      {run.operation === "model.baseline" && run.status === "SUCCEEDED" && typeof data.result_reference?.artifact_hash === "string" ? (
        <ModelValidationRuns
          token={token} owner={owner} runId={runId} artifactHash={data.result_reference.artifact_hash}
          canValidate={canValidate} onSelect={onSelect}
        />
      ) : null}
      {run.operation === "backtest.fixed" ? (
        <>
          <BacktestOverview
            token={token}
            owner={owner}
            runId={runId}
            available={run.status === "SUCCEEDED" && run.has_result}
          />
          <BacktestDetails
            token={token}
            owner={owner}
            runId={runId}
            available={run.status === "SUCCEEDED" && run.has_result}
          />
          {run.status === "SUCCEEDED" && run.has_result ? (
            <>
              <BacktestProvenance key={runId} token={token} owner={owner} runId={runId} />
              <StrategyComparison token={token} owner={owner} baseline={runId} />
            </>
          ) : null}
        </>
      ) : null}
      <Card>
        <CardHeader>
          <CardTitle>结果</CardTitle>
          <CardDescription>
            {result.isSuccess
              ? "原始结果的内容与引用已验证一致。"
              : value
                ? "以下是本次运行保存的结果摘要。"
                : run.status === "SUCCEEDED"
                  ? run.has_result
                    ? "原始结果已保存，可修复缺失的展示。"
                    : "本次运行未保留可展示的结果。"
                  : "结果仅在执行成功后可用。"}
          </CardDescription>
        </CardHeader>
        <CardContent className="flex min-w-0 flex-col gap-4">
          {strategySnapshot?.model_binding ? <StrategyModelFacts binding={strategySnapshot.model_binding} /> : null}
          {value ? (
            run.operation === "data.prepare" ? <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <Fact label="标准数据类型">{String(value.data_name)}</Fact>
              <Fact label="历史保真度">当前重述</Fact>
              <Fact label="固定版本">{String(value.version_id)}</Fact>
              <Fact label="原始计划">{String(value.plan_id)}</Fact>
              <Fact label="物理记录">{String(value.physical_rows)} 行</Fact>
              <Fact label="查看已授权数据"><Link className="underline" href="/data/assets?item=cn_a_daily_bars&feature=storage">查看固定数据版本</Link></Fact>
            </dl> : run.operation === "dataset.create" ? <dl className="grid min-w-0 gap-3 text-sm sm:grid-cols-2">
              <Fact label="锁定的数据集">{String(value.dataset_id)}</Fact>
              <Fact label="宿主输入配置">{String(value.configuration_id)}</Fact>
              <Fact label="历史保真度">{String(value.history_mode)}</Fact>
              <Fact label="冻结区间">{String(value.start)} 至 {String(value.end)}</Fact>
              <Fact label="查看输入数据"><Link className="underline" href="/data/assets?item=cn_a_daily_bars&feature=inputs">在输入配置中核对该数据集</Link></Fact>
            </dl> : run.operation === "dataset.check" ? <dl className="grid min-w-0 gap-3 text-sm sm:grid-cols-2">
              <div><dt>验证范围</dt><dd>所选股票池与特征；未运行模型或策略</dd></div>
              <div><dt>输入检查结果</dt><dd>{value.ready === true ? "已通过质量检查" : "暂无有效的检查结果"}</dd></div>
              <div className="sm:col-span-2"><dt>锁定的数据集</dt><dd className="break-all font-mono text-xs">{String(value.dataset_id)}</dd></div>
              <div className="sm:col-span-2"><dt>质量规则校验值</dt><dd className="break-all font-mono text-xs">{String(value.policy_hash)}</dd></div>
              <div className="sm:col-span-2"><dt>来源快照</dt><dd className="break-all font-mono text-xs">{String(value.snapshot_id)}</dd></div>
            </dl> : run.operation === "factor.evaluate" ? (
              <>
                {run.status === "SUCCEEDED" && run.has_result ? <Button asChild variant="outline" size="sm" className="w-fit"><Link href={factorComparisonHref(runId)}>用于比较</Link></Button> : null}
                {result.isSuccess ? (
                  <FixedRunReport operation="factor.evaluate" token={token} runId={runId} saved={result.data} />
                ) : (
                  <>
                    <FactorEvaluationFacts result={value} />
                    {run.has_result ? <p className="text-sm text-muted-foreground">读取原始结果后可查看预测有效性和下载。</p> : null}
                  </>
                )}
              </>
            ) : run.operation === "model.baseline" ? (
              <dl className="grid min-w-0 gap-3 text-sm sm:grid-cols-2">
                <Fact label="训练样本">{String(value.training_count)}</Fact>
                <Fact label="验证区间预测">{String(value.prediction_count)}</Fact>
                <Fact label="训练数据集">{String(value.training_dataset_id)}</Fact>
                <Fact label="预测数据集">{String(value.prediction_dataset_id)}</Fact>
                <Fact label="模型摘要">{String(value.model_hash)}</Fact>
                <Fact label="预测表摘要">{String(value.prediction_hash)}</Fact>
                <Fact label="模型文件校验值">{String((value.model_reference as Record<string, unknown> | undefined)?.artifact_hash ?? "")}</Fact>
                <Fact label="预测文件校验值">{String((value.prediction_reference as Record<string, unknown> | undefined)?.artifact_hash ?? "")}</Fact>
              </dl>
            ) : run.operation === "model.validate" ? <ModelValidationFacts value={value} />
            : run.operation === "strategy.run" ? (
              <>
                {result.isSuccess ? (
                  <FixedRunReport operation="strategy.run" token={token} runId={runId} saved={result.data} />
                ) : <StrategyResultFacts value={value} />}
                {run.has_result ? <FixedBacktestLauncher token={token} sourceRunId={runId} value={value} portfolioBound={Boolean(strategySnapshot?.portfolio)} onSelect={(id) => onSelect(id, "backtest.fixed")} /> : null}
              </>
            ) : run.operation === "backtest.fixed" ? <FixedBacktestFacts value={value} />
            : <RiskValues value={value} />
          ) : (
            <EmptyState
              title={run.status === "SUCCEEDED" ? "结果摘要缺失" : "尚无结果"}
              action={
                run.status === "SUCCEEDED" && run.has_result ? (
                  <Button
                    variant="outline"
                    onClick={() => command.mutate("restore")}
                    disabled={command.isPending}
                  >
                    修复结果摘要
                  </Button>
                ) : undefined
              }
            >
              {run.status === "SUCCEEDED" && run.has_result
                ? "可通过原始保存引用验真后修复。"
                : run.status === "SUCCEEDED"
                  ? "本次没有长期保存引用，可按固定输入重新提交计算。"
                  : "可继续观察运行状态，或按失败原因处理后重新提交。"}
            </EmptyState>
          )}
          {data.result_reference ? (result.isSuccess && reportOperation(run.operation) ? null : (
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <Fact label="内容标识">
                {String(data.result_reference.artifact_hash)}
              </Fact>
              <Fact label="清单标识">
                {String(data.result_reference.manifest_hash)}
              </Fact>
            </dl>
          )) : (
            <p className="text-xs text-muted-foreground">
              {run.operation === "dataset.check" ? "本次仅检查已锁定的输入数据。标签是否已有完整的后续收益、市场覆盖是否齐全，以及数据在历史时点是否可用，仍需单独验证。" : run.operation === "dataset.create" ? "数据集由 WealthQuant 保存，Wealth OS 记录锁定的配置和输入编号。研究质量需另行验证。" : run.operation === "data.prepare" ? "标准数据由 WealthQuant 保存。任务中断后，可按原有计划继续发布。" : run.persist_result
                ? "尚未登记长期结果引用。"
                : "本次未申请长期保存；中断后只能按输入重跑。"}
            </p>
          )}
        </CardContent>
      </Card>
      <div className="grid min-w-0 gap-5 xl:grid-cols-2">
        <Card className="min-w-0">
          <CardHeader>
            <CardTitle>尝试记录</CardTitle>
            <CardDescription>
              每次重跑独立计数；恢复已保存结果保留原尝试。
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>尝试</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead>开始 / 结束</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.attempts.map((attempt) => (
                  <TableRow key={attempt.number}>
                    <TableCell>{attempt.number}</TableCell>
                    <TableCell>
                      <Badge variant="secondary">
                        {
                          {
                            QUEUED: "排队",
                            RUNNING: "执行",
                            SUCCEEDED: "成功",
                            FAILED: "失败",
                            CANCELLED: "取消",
                          }[attempt.status]
                        }
                      </Badge>
                      {attempt.failure_code ? (
                        <p className="mt-1 break-all text-xs">
                          {attempt.failure_code}
                        </p>
                      ) : null}
                    </TableCell>
                    <TableCell className="text-xs">
                      {formatChinaDateTime(attempt.started_at)}
                      <br />
                      {formatChinaDateTime(attempt.finished_at)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
        <Card className="min-w-0">
          <CardHeader>
            <CardTitle>运行事件</CardTitle>
            <CardDescription>
              仅含本人可见的宿主事件，不包含进程原始输出。
            </CardDescription>
          </CardHeader>
          <CardContent className="flex min-w-0 flex-col gap-4">
            {events.isPending ? (
              <LoadingState>正在读取运行事件…</LoadingState>
            ) : events.isError ? (
              <ApiErrorAlert
                error={events.error}
                onRetry={() => void events.refetch()}
              />
            ) : events.data.items.length === 0 ? (
              <EmptyState title="暂无事件">可刷新详情重新读取。</EmptyState>
            ) : (
              <ol className="flex flex-col gap-4">
                {events.data.items.map((event) => (
                  <li key={event.event_id} className="flex flex-col gap-1">
                    <p className="text-sm">{event.message}</p>
                    <p className="text-xs text-muted-foreground">
                      {formatChinaDateTime(event.occurred_at)} ·{" "}
                      {event.attempt_number === null
                        ? "历史运行事件，未登记尝试编号"
                        : `第 ${event.attempt_number} 次尝试`}
                    </p>
                  </li>
                ))}
              </ol>
            )}
            <div className="flex flex-wrap gap-2">
              {eventBefore ? (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setEventBefore(undefined)}
                >
                  返回最新事件
                </Button>
              ) : null}
              <Button
                size="sm"
                variant="outline"
                disabled={!events.data?.next_cursor}
                onClick={() =>
                  setEventBefore(events.data?.next_cursor ?? undefined)
                }
              >
                更早事件
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
      <div className="grid min-w-0 gap-5 xl:grid-cols-2">
        <Card className="min-w-0">
          <CardHeader>
            <CardTitle>冻结输入</CardTitle>
            <CardDescription>本次计算与重试使用同一份输入。</CardDescription>
          </CardHeader>
          <CardContent>
            <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-all text-xs">
              {JSON.stringify(data.input_snapshot, null, 2)}
            </pre>
          </CardContent>
        </Card>
        <Card className="min-w-0">
          <CardHeader>
            <CardTitle>执行环境与身份</CardTitle>
            <CardDescription>
              通过固定环境调用 WealthQuant 基础库。
            </CardDescription>
          </CardHeader>
          <CardContent>
            <dl className="grid gap-3 sm:grid-cols-2">
              <Fact label="量化库">
                WealthQuant {data.environment.wealth_quant_version}
              </Fact>
              <Fact label="Python 与平台">
                {data.environment.python} · {data.environment.platform}
              </Fact>
              <Fact label="运行校验值">{data.fingerprint}</Fact>
              <Fact label="环境配置">{data.environment.profile_id}</Fact>
              {data.environment.dependency_mode === "source" ? (
                <>
                  <Fact label="源码提交">{data.environment.source_commit}</Fact>
                  <Fact label="源码内容摘要">{data.environment.source_tree_sha256}</Fact>
                  <Fact label="开发依赖锁">{data.environment.dependency_lock_sha256}</Fact>
                </>
              ) : (
                <Fact label="历史 wheel 摘要">{data.environment.wheel_sha256}</Fact>
              )}
              <Fact label="恢复次数 / 结果摘要版本">
                {data.recovery_attempts} / {data.projection_version}
              </Fact>
            </dl>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function RiskValues({ value }: { value: Record<string, unknown> }) {
  const fields = {
    daily_variance: "日方差",
    annualized_volatility: "年化波动率",
    daily_var_95: "日风险价值（95%）",
    daily_expected_shortfall_95: "日期望损失（95%）",
    concentration_hhi: "集中度 HHI",
  };
  const contributions = value.variance_contributions;
  const format = (number: unknown) =>
    typeof number === "number"
      ? new Intl.NumberFormat("zh-CN", { maximumSignificantDigits: 9 }).format(
          number,
        )
      : "未提供";
  return (
    <div className="flex min-w-0 flex-col gap-5">
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Object.entries(fields).map(([key, label]) => (
          <Fact key={key} label={label}>
            {format(value[key])}
          </Fact>
        ))}
      </dl>
      {contributions &&
      typeof contributions === "object" &&
      !Array.isArray(contributions) ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>资产</TableHead>
              <TableHead>方差贡献</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {Object.entries(contributions).map(([asset, amount]) => (
              <TableRow key={asset}>
                <TableCell>{asset}</TableCell>
                <TableCell>{format(amount)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}
    </div>
  );
}
