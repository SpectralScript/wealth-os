"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { WorkspaceGroup } from "@/components/layout/page-layout";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { WorkspaceBoardHeader, WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { SelectField } from "@/components/ui/select-field";
import { StatusPill } from "@/components/ui/status-pill";
import { useSession } from "@/features/auth/session-context";
import { fetchFactorLifecycles } from "@/lib/api/factor-catalog";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { type FactorObject, factorObjectLabels } from "./factor-catalog-query";
import { FactorPublicationView } from "./factor-publication-view";
import { FactorReadError } from "./factor-read-error";

type Record = OpenApiSchemas["FactorLifecycleRead"];
type Study = OpenApiSchemas["FactorLifecycleStudyRead"];
type Stage = Record["stage"];
export const lifecycleStages = {
  candidate: "候选因子",
  implemented: "计算完成",
  validated: "初步验证",
  approved: "研究准入",
  monitoring: "持续监控",
  paused: "已暂停",
  deprecated: "已废弃",
} as const satisfies { [stage in Stage]: string };
export const marketEnvironments = {
  all: "不限环境",
  benchmark_up: "基准前一日上涨",
  benchmark_flat: "基准前一日持平",
  benchmark_down: "基准前一日下跌",
} as const;
const milestones = ["candidate", "implemented", "validated", "approved", "monitoring"] as const;
const eventActions = {
  register: "登记候选", advance: "阶段推进", pause: "暂停", resume: "恢复", deprecate: "废弃", observe: "监控观察",
} as const;
const alerts = {
  rank_ic_decay: "Rank IC 衰减", coverage_drop: "覆盖率下降", distribution_shift: "分布偏移",
  missing_rank_ic_change: "缺少可比较的 Rank IC", missing_coverage_change: "缺少可比较的覆盖率",
  missing_median_shift_in_baseline_iqr: "缺少可比较的分布偏移",
  unscaled_distribution: "无法按基线四分位距衡量偏移",
} as const;
const dateTime = new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Shanghai" });
const dateOnly = new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeZone: "Asia/Shanghai" });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const environment = (code: string) => marketEnvironments[code as keyof typeof marketEnvironments] ?? code;
const display = (value: unknown, rate = false) => typeof value === "number"
  ? (rate ? percent : number).format(value) : "—";

function studyLabel(study: Study, label: (code: string) => string) {
  const { scope } = study;
  const codes = scope.group_codes.length ? scope.group_codes : scope.symbols;
  const object = factorObjectLabels[scope.object_type as FactorObject] ?? scope.object_type;
  const universe = codes.length ? `${object} ${label(codes[0])}${codes.length > 1 ? ` 等 ${codes.length} 项` : ""}` : object;
  return `${scope.horizon} 日 · ${universe} · ${environment(scope.market_environment)} · ${scope.sample_start} 至 ${scope.sample_end} · ${study.evaluation_id.slice(-8)}`;
}

export function FactorLifecycleWorkspace({ definition, definitionHash }: {
  definition: string; definitionHash: string;
}) {
  const stockLabel = useStockLabel();
  const { accessToken, user } = useSession();
  const lifecycle = useQuery({
    queryKey: ["factor-lifecycle", user?.id, definition],
    queryFn: ({ signal }) => fetchFactorLifecycles(accessToken!, definition, signal),
    enabled: Boolean(accessToken && user),
    retry: false,
  });
  const [selected, setSelected] = useState<string>();
  const records = lifecycle.data?.records ?? [];
  const picked = records.find((row) => row.id === selected) ?? records[0];
  return <ContentLayout layout="grid">
    {lifecycle.isError ? <FactorReadError error={lifecycle.error} retry={() => void lifecycle.refetch()} />
      : lifecycle.isPending ? <LoadingState>正在读取阶段历史</LoadingState> : picked ? <>
        {records.length > 1 && <Card density="compact">
          <CardContent><SelectField label="已登记范围" value={picked.id} onChange={setSelected}
            options={records.map((row) => ({ value: row.id, label: row.study
              ? `${lifecycleStages[row.stage]} · ${studyLabel(row.study, stockLabel)}`
              : `${lifecycleStages[row.stage]} · 证据当前不可读` }))} /></CardContent>
        </Card>}
        <LifecycleRecordDetail record={picked} currentHash={definitionHash} />
      </> : <EmptyState title="暂无阶段历史" />}
    <Card density="compact">
      <WorkspaceBoardHeader title="已发布监控" />
      <CardContent>
        <FactorPublicationView kind="monitoring" definition={definition}
          label="监控观察期" emptyTitle="暂无监控发布">
          {({ monitoring }) => monitoring ? <ContentLayout layout="grid" spacing="tight">
            <WorkspaceBoardHighlights className="lg:grid-cols-4" items={[
              { label: "Rank IC 变化", value: display(monitoring.changes.rank_ic_change) },
              { label: "覆盖率变化", value: display(monitoring.changes.coverage_change, true) },
              { label: "中位数变化", value: display(monitoring.changes.median_change) },
              { label: "中位数偏移（基线四分位距倍数）", value: display(monitoring.changes.median_shift_in_baseline_iqr) },
            ]} />
            <p className="text-sm text-muted-foreground">{monitoring.alerts.length
              ? monitoring.alerts.map((flag) => alerts[flag as keyof typeof alerts] ?? flag).join("、")
              : "本次观察未超过已设置的警戒值。"}{monitoring.versions_changed ? " 本期标准数据证据已变化。" : ""}</p>
          </ContentLayout> : null}
        </FactorPublicationView>
      </CardContent>
    </Card>
  </ContentLayout>;
}

function LifecycleRecordDetail({ record, currentHash }: {
  record: Record; currentHash: string;
}) {
  const stockLabel = useStockLabel();
  const study = record.study;
  const scope = study?.scope;
  const reviewed = new Set(record.events.map((event) => event.stage));
  const latest = record.events.findLast((event) => event.action === "observe" && event.context.changes);
  const changes = latest?.context.changes as { [key: string]: unknown } | undefined;
  const flags = Array.isArray(latest?.context.alerts) ? latest.context.alerts : [];
  const reviewDue = record.next_review_at && new Date(record.next_review_at).getTime() <= Date.now();
  return <WorkspaceGroup aria-label="生命周期与监控">
    <Card>
      <WorkspaceBoardHeader title="生命周期进度" actions={
        <StatusPill tone={record.stage === "paused" || record.stage === "deprecated" ? "degraded" : "neutral"}>
          {lifecycleStages[record.stage]}
        </StatusPill>} />
      <CardContent layout="grid">
        <ol className="grid gap-3 sm:grid-cols-5 sm:gap-0" aria-label="因子阶段">
          {milestones.map((stage, index) => {
            const current = stage === record.stage;
            const visited = reviewed.has(stage);
            return <li key={stage} aria-current={current ? "step" : undefined}
              className="relative flex items-center gap-2 sm:flex-col">
              {index < milestones.length - 1 && <span aria-hidden="true"
                className="absolute left-4 top-8 h-3 border-l sm:left-1/2 sm:top-4 sm:h-0 sm:w-full sm:border-l-0 sm:border-t" />}
              <span aria-hidden="true" className={`relative grid size-8 place-items-center rounded-full border text-sm font-semibold tabular-nums ${current
                ? "border-primary bg-primary text-primary-foreground" : visited ? "border-primary bg-card text-primary" : "bg-muted text-muted-foreground"}`}>
                {index + 1}
              </span>
              <span className={`text-sm ${current ? "font-semibold text-primary" : visited ? "font-medium" : "text-muted-foreground"}`}>
                {lifecycleStages[stage]}{visited && !current && <span className="sr-only">（曾到达）</span>}
              </span>
            </li>;
          })}
        </ol>
        {scope ? <>
          <WorkspaceBoardHighlights className="lg:grid-cols-4" items={[
            { label: "预测周期", value: `${scope.horizon} 个交易日` },
            { label: "市场环境", value: environment(scope.market_environment), detail: scope.benchmark },
            { label: "研究对象", value: factorObjectLabels[scope.object_type as FactorObject] ?? scope.object_type,
              detail: (scope.group_codes.length ? scope.group_codes : scope.symbols).length > 4
                ? `共 ${scope.group_codes.length || scope.symbols.length} 项，详见固定定义`
                : (scope.group_codes.length ? scope.group_codes : scope.symbols).map((code) => stockLabel(code)).join("、") || undefined },
            { label: "评估区间（右端不含）", value: `${scope.sample_start} 至 ${scope.sample_end}`, detail: `${scope.sample_dates.length} 个样本日` },
          ]} />
          <details>
            <summary className={buttonVariants({ variant: "outline", size: "sm", className: "cursor-pointer" })}>查看固定定义和数据证据</summary>
            <dl className="mt-2 grid gap-2 break-all text-xs text-muted-foreground">
              {(scope.group_codes.length || scope.symbols.length) > 4 && <div>
                <dt>研究对象</dt><dd className="max-h-36 overflow-auto">{(scope.group_codes.length ? scope.group_codes : scope.symbols).map((code) => stockLabel(code)).join("、")}</dd>
              </div>}
              <div><dt>因子定义 · v{scope.definition_version}{scope.definition_hash !== currentHash ? " · 历史口径" : ""}</dt><dd>{scope.definition_hash}</dd></div>
              <div><dt>评估制品</dt><dd>{study.evaluation_id}</dd></div>
              {Object.entries(scope.standard_versions).map(([name, version]) => <div key={name}><dt>{name}</dt><dd>{version}</dd></div>)}
            </dl>
          </details>
        </> : <EmptyState title="原研究证据当前不可读">该范围的阶段历史仍可查看。</EmptyState>}
      </CardContent>
    </Card>
    {record.policy ? <Card>
      <WorkspaceBoardHeader title="监控记录"
        meta={record.next_review_at ? `${reviewDue ? "已到复查日" : "下次复查"} · ${dateOnly.format(new Date(record.next_review_at))}` : undefined}
        description={`每 ${record.policy.interval_days} 个自然日复查。后续报告沿用相同口径，保留各期数据证据。`} />
      <CardContent layout="grid" spacing="compact">
        {changes ? <>
          <WorkspaceBoardHighlights className="lg:grid-cols-4" items={[
            { label: "Rank IC 变化", value: display(changes.rank_ic_change) },
            { label: "覆盖率变化", value: display(changes.coverage_change, true) },
            { label: "中位数变化", value: display(changes.median_change) },
            { label: "中位数偏移（基线四分位距倍数）", value: display(changes.median_shift_in_baseline_iqr) },
          ]} />
          <p className="text-xs text-muted-foreground">{flags.length
            ? flags.map((flag) => alerts[flag as keyof typeof alerts] ?? flag).join("、")
            : "本次观察未超过已设置的复查阈值。"}{latest?.context.versions_changed ? " 本期标准数据证据已变化。" : ""}</p>
        </> : <EmptyState title="暂无后续观察">登记同口径且样本区间不重叠的后续报告后，即可查看变化。</EmptyState>}
      </CardContent>
    </Card> : null}
    <Card density="flush">
      <WorkspaceBoardHeader title="阶段历史" />
      <WorkspaceBoardTable label="生命周期阶段历史" rows={record.events.toReversed()} rowKey={(event) => String(event.revision)}
        pageSize={8} showPagination={record.events.length > 8} columns={[
          { id: "time", label: "时间", render: (event) => dateTime.format(new Date(event.created_at)) },
          { id: "action", label: "操作", render: (event) => eventActions[event.action as keyof typeof eventActions] ?? event.action },
          { id: "stage", label: "阶段", render: (event) => lifecycleStages[event.stage] },
          { id: "actor", label: "操作者", render: (event) => <span className="break-all text-xs">{event.actor_subject}</span> },
          { id: "reason", label: "说明", render: (event) => <div className="grid gap-1 whitespace-normal">
            <span>{event.reason}</span>
            {Object.keys(event.context).length ? <details>
              <summary className={buttonVariants({ variant: "outline", size: "sm", className: "cursor-pointer" })}>核对证据记录</summary>
              <pre className="max-w-[min(32rem,65vw)] overflow-auto whitespace-pre-wrap break-all text-xs">{JSON.stringify(event.context, null, 2)}</pre>
            </details> : null}
          </div> },
        ]} />
    </Card>
  </WorkspaceGroup>;
}
