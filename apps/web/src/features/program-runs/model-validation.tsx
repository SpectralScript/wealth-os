"use client";

import { PagedItems } from "@/components/ui/paged-items";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { fetchModelValidations } from "@/lib/api/program-runs";
import { formatChinaDateTime } from "@/lib/time";

import { RunPhase } from "./run-presenters";

export function ModelValidationRuns({ token, owner, runId }: {
  token: string;
  owner: string;
  runId: string;
}) {
  const [before, setBefore, beforePath] = useCursorPager();
  const list = useQuery({
    queryKey: ["model-validations", owner, runId, before],
    queryFn: ({ signal }) => fetchModelValidations(token, runId, before, signal),
    retry: false,
    refetchInterval: (query) => query.state.data?.items.some((run) =>
      run.status === "QUEUED" || run.status === "RUNNING") ? 3000 : false,
  });
  return (
    <Card>
      <CardHeading title="基线验证" />
      <CardContent layout="stack" spacing="compact">
        {list.isPending ? <LoadingState>正在读取本基线的验证运行</LoadingState> : null}
        {list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} /> : null}
        {list.data?.items.length ? (
          <>
            <ul className="divide-y divide-border">
              {list.data.items.map((run) => (
                <li key={run.run_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <InlineGroup>
                    <RunPhase phase={run.phase} />
                    <time className="text-sm text-muted-foreground" dateTime={run.created_at}>
                      {formatChinaDateTime(run.created_at)}
                    </time>
                  </InlineGroup>
                  <Button asChild size="sm" variant="outline">
                    <Link href={`/tasks/runs?operation=model.validate&runId=${encodeURIComponent(run.run_id)}#run-detail`}>查看验证</Link>
                  </Button>
                </li>
              ))}
            </ul>
          </>
        ) : list.data ? (
          <EmptyState title="暂无开发验证记录">
            核对已保存预测、标签可知时间以及开发区间的统计证据。
          </EmptyState>
        ) : null}
        {list.data && (before || list.data.next_cursor) ? (
          <Pager label="模型验证" path={beforePath} next={list.data.next_cursor} disabled={list.isFetching} onChange={setBefore} />
        ) : null}
      </CardContent>
    </Card>
  );
}

type Partition = { start: string; end: string; sample_count: number };
type ValidationEvidence = {
  contract: "wealth-os.model-development-validation/v1";
  split_plan_hash: string;
  model_hash: string;
  prediction_hash: string;
  feature_fields: string[];
  history_mode: string;
  training: Partition;
  validation: Partition;
  locked_test: Partition;
  leakage_audit: {
    purged_training_samples: number;
    overlapping_label_count: number;
    unavailable_label_count: number;
    separation_sessions: number;
    maximum_training_label_end: string;
    maximum_training_label_known: string;
    maximum_validation_label_known: string;
  };
  session_metrics: {
    session: string;
    paired_rows: number;
    rank_ic: number | null;
    unavailable_reason: "insufficient_pairs" | "constant_values" | null;
  }[];
};

export function ModelValidationFacts({ value }: { value: Record<string, unknown> }) {
  if (value.contract !== "wealth-os.model-development-validation/v1") {
    return <Alert variant="destructive"><AlertTitle>开发验证证据不可用</AlertTitle></Alert>;
  }
  const evidence = value as unknown as ValidationEvidence;
  const audit = evidence.leakage_audit;
  const windows = [
    { label: "训练区间", partition: evidence.training },
    { label: "开发验证区间", partition: evidence.validation },
    { label: "锁定测试区间", partition: evidence.locked_test },
  ];
  return (
    <ContentLayout>
      <Alert>
        <AlertTitle>完整可靠度证据不足</AlertTitle>
        <AlertDescription>当前只有一个开发折。置信区间、稳定性、成本压力、适用范围和 OOD 尚无完整统计证据，锁定测试仍保留。</AlertDescription>
      </Alert>
      <section className="flex min-w-0 flex-col gap-2" aria-label="时间窗与泄漏检查">
        <h3 className="text-sm font-medium">时间窗与标签检查</h3>
        <FactGrid columns={2} className="gap-3 text-sm">
          {windows.map(({ label, partition }) => (
            <Fact key={label} label={label}>
              {partition.start === partition.end ? partition.start : `${partition.start} 至 ${partition.end}`} · {partition.sample_count} 个样本
            </Fact>
          ))}
          <Fact label="因标签重叠清除">{audit.overlapping_label_count} 个样本</Fact>
          <Fact label="因标签未到可知时点清除">{audit.unavailable_label_count} 个样本</Fact>
          <Fact label="合计清除与隔离">{audit.purged_training_samples} 个样本 · {audit.separation_sessions} 个会话</Fact>
          <Fact label="训练标签最晚观察结束">{audit.maximum_training_label_end}</Fact>
          <Fact label="训练标签最晚可知">{audit.maximum_training_label_known}</Fact>
          <Fact label="验证标签最晚成熟">{audit.maximum_validation_label_known}</Fact>
        </FactGrid>
      </section>
      <section className="flex min-w-0 flex-col gap-2" aria-label="开发窗口逐会话统计">
        <h3 className="text-sm font-medium">开发窗口逐会话统计</h3>
        <PagedItems items={evidence.session_metrics} label="验证会话">{(visible) => (
          <Table>
            <TableColumns columns={["会话", "配对数", "Rank IC"]} />
            <TableBody>
              {visible.map((metric) => (
                <TableRow key={metric.session}>
                  <TableCell>{metric.session}</TableCell>
                  <TableCell className="tabular-nums">{metric.paired_rows}</TableCell>
                  <TableCell className="tabular-nums">{metric.rank_ic === null
                    ? metric.unavailable_reason === "insufficient_pairs" ? "配对不足" : "目标或预测为常量"
                    : metric.rank_ic.toFixed(4)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}</PagedItems>
        <p className="text-sm text-muted-foreground">Rank IC 为单个交易日的描述性统计。结果仅对应此次冻结特征、一期复权收益标签和开发验证范围。</p>
      </section>
      <FactGrid columns={2} className="gap-3 text-sm">
        <Fact label="验证特征">{evidence.feature_fields.join("、")}</Fact>
        <Fact label="历史口径">{evidence.history_mode === "current_restated" ? "当前重述" : evidence.history_mode === "complete" ? "完整历史" : evidence.history_mode}</Fact>
        <Fact label="切分计划摘要">{evidence.split_plan_hash}</Fact>
        <Fact label="模型摘要">{evidence.model_hash}</Fact>
        <Fact label="预测表摘要">{evidence.prediction_hash}</Fact>
      </FactGrid>
    </ContentLayout>
  );
}
