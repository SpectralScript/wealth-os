"use client";

import { useState } from "react";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { SelectField } from "@/components/ui/select-field";
import { MetricChartButton, type HistoryDataset } from "@/features/metrics/metric-history";
import type { HistoryMetric } from "@/features/metrics/metric-series";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Report = OpenApiSchemas["StockSelectionDiagnosticsRead"];
type Model = OpenApiSchemas["StockRankingMetricRead"]["model"];
type Segment = Report["metrics"][number];

const scopes = { months: "按月", regimes: "市场环境", size: "按市值" };
const priceBases = { next_open: "次日开盘至期末开盘", close: "形成日收盘至期末收盘" };
const plain = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const percentage = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const excess = new Intl.NumberFormat("zh-CN", { style: "percent", signDisplay: "exceptZero", maximumFractionDigits: 2 });
const integer = new Intl.NumberFormat("zh-CN");
const groups = ["Q1", "Q2", "Q3", "Q4", "Q5"];

function value(x: number | null, format = plain) {
  return x == null ? "—" : format.format(x);
}

function interval(low: number | null, high: number | null) {
  return low == null || high == null ? "—" : `${value(low)} 至 ${value(high)}`;
}

export function StockSelectionDiagnostics({ report, models }: { report: Report; models: Record<Model, string> }) {
  const [scope, setScope] = useState<keyof typeof scopes>("months");
  const [priceBasis, setPriceBasis] = useState<keyof typeof priceBases>("next_open");
  const overall = report.metrics.filter((row) => row.segment === "全样本");
  const opening = new Map(report.metrics.filter((row) => row.segment === "次日开盘").map((row) => [row.model, row]));
  const month = /^\d{4}-\d{2}$/;
  const segments = report.metrics.filter(({ segment }) => scope === "months" ? month.test(segment)
    : scope === "size" ? segment.endsWith("市值") : ["上涨", "震荡", "下跌", "状态未知"].includes(segment));
  const keys = overall.map((row) => row.model);
  const rankMetrics: HistoryMetric[] = keys.map((model) => ({
    key: model, label: models[model], unit: "number", unitLabel: "Rank IC", chart: "line",
  }));
  const daily = new Map<string, Record<string, number | null>>();
  for (const row of report.daily) {
    const values = daily.get(row.sample_date) ?? {};
    values[row.model] = row.rank_ic;
    daily.set(row.sample_date, values);
  }
  const timeline: HistoryDataset = {
    id: `s01:${report.horizon}:${report.daily.at(-1)?.sample_date}`,
    name: "逐日 Rank IC", description: "形成日截面排序与成熟超额收益之间的秩相关。",
    frequency: "日线", points: [...daily].map(([date, values]) => ({ date, values })),
  };
  const priceOptions = Object.entries(priceBases).filter(([basis]) => report.costs.some((row) => row.price_basis === basis));
  const displayedBasis = priceOptions.some(([basis]) => basis === priceBasis) ? priceBasis : priceOptions[0]?.[0];
  const scenarios = report.costs.filter((row) => row.price_basis === displayedBasis);
  const scenarioCosts = [...new Set(scenarios.map((row) => row.cost_bps))];
  const costs = new Map(scenarios.map((row) => [`${row.model}:${row.cost_bps}`, row]));
  const costSummary = scenarios.filter((row) => row.cost_bps === 0);

  return <section aria-label="独立测试深入评估" className="grid min-w-0 gap-4">
    <Card variant="inset">
      <CardHeader layout="toolbar">
        <div className="grid gap-1">
          <CardTitle asChild><h3>排序稳定性</h3></CardTitle>
          <CardDescription>Rank ICIR 未年化。前后 20% 命中率比较预测与实际收益的组内重合，同规模随机选组的参考值约为 20%。</CardDescription>
        </div>
        <MetricChartButton initial={rankMetrics.map((metric) => ({ metric, subject: timeline }))}
          title="独立测试逐日 Rank IC">查看逐日 Rank IC</MetricChartButton>
      </CardHeader>
      <CardContent className="grid gap-4">
        <WorkspaceBoardTable label="排序稳定性" rows={overall} rowKey={(row) => row.model} columns={[
          { id: "model", label: "模型", render: (row) => models[row.model] },
          { id: "ic", label: "平均 Rank IC", numeric: true, render: (row) => value(row.rank_ic) },
          { id: "opening", label: "次日开盘 Rank IC", numeric: true, render: (row) => value(opening.get(row.model)?.rank_ic ?? null) },
          { id: "openingDates", label: "次日开盘截面", numeric: true, render: (row) => value(opening.get(row.model)?.dates ?? null, integer) },
          { id: "icir", label: "Rank ICIR", numeric: true, render: (row) => value(row.rank_icir) },
          { id: "positive", label: "Rank IC 正值率", numeric: true, render: (row) => value(row.positive_share, percentage) },
          { id: "hit", label: "前 20% 命中率", numeric: true, render: (row) => percentage.format(row.top_hit) },
          { id: "bottomHit", label: "后 20% 命中率", numeric: true, render: (row) => percentage.format(row.bottom_hit) },
        ]} />
        <WorkspaceBoardTable label="重叠修正与模型配对对照" rows={report.inference}
          rowKey={(row) => `${row.model}:${row.reference}`} columns={[
            { id: "model", label: "模型", render: (row) => models[row.model] },
            { id: "reference", label: "比较对象", render: (row) => row.model === row.reference ? "—" : models[row.reference] },
            { id: "ic", label: "Rank IC 约 95% 区间", numeric: true, render: (row) => interval(row.rank_ic_low, row.rank_ic_high) },
            { id: "delta", label: "Rank IC 增量", numeric: true, render: (row) => value(row.delta) },
            { id: "deltaRange", label: "增量约 95% 区间", numeric: true, render: (row) => interval(row.delta_low, row.delta_high) },
            { id: "spacing", label: "不重叠起点平均 IC 范围", numeric: true, render: (row) => interval(row.min_offset_rank_ic, row.max_offset_rank_ic) },
            { id: "count", label: "每个起点的截面数", numeric: true, render: (row) => `${row.min_offset_dates}–${row.max_offset_dates}` },
          ]} />
        <p className="text-sm text-muted-foreground">区间按同日配对计算，使用 {report.hac_lags} 阶自相关修正。少于 {report.min_hac_dates} 个截面时区间留空。</p>
      </CardContent>
    </Card>
    <Card variant="inset">
      <CardHeader>
        <CardTitle asChild><h3>五组超额收益</h3></CardTitle>
        <CardDescription>Q1 分数最低，Q5 分数最高。组内股票等权，截面按日等权。</CardDescription>
      </CardHeader>
      <CardContent>
        <WorkspaceBoardTable label="五组超额收益" rows={overall} rowKey={(row) => row.model} columns={[
          { id: "model", label: "模型", render: (row) => models[row.model] },
          ...groups.map((group, i) => ({ id: group, label: group, numeric: true,
            render: (row: Segment) => value(row.quintiles[i], excess) })),
          { id: "spread", label: "Q5－Q1", numeric: true, render: (row) => excess.format(row.top_minus_bottom) },
          { id: "monotonic", label: "逐日全组单调比例", numeric: true, render: (row) => percentage.format(row.monotonic_share) },
        ]} />
      </CardContent>
    </Card>
    <Card variant="inset">
      <CardHeader layout="toolbar">
        <div className="grid gap-1">
          <CardTitle asChild><h3>分段表现</h3></CardTitle>
          <CardDescription>{scope === "regimes" ? "按形成日中证全指过去 20 日收益的 ±3% 划分。"
            : scope === "size" ? "按形成日已知总市值分为三个同日分位组，各组内重新计算 Rank IC。"
              : "按预测形成日所在月份查看有效样本和排序表现。"}</CardDescription>
        </div>
        <SelectField label="分段口径" options={scopes} value={scope} onChange={(key) => setScope(key as keyof typeof scopes)} />
      </CardHeader>
      <CardContent>
        {segments.length ? <WorkspaceBoardTable label="独立测试分段表现" rows={segments}
          rowKey={(row) => `${row.segment}:${row.model}`} columns={[
            { id: "segment", label: scopes[scope], render: (row) => row.segment },
            { id: "model", label: "模型", render: (row) => models[row.model] },
            { id: "ic", label: "Rank IC", numeric: true, render: (row) => value(row.rank_ic) },
            { id: "top", label: "Q5 超额", numeric: true, render: (row) => value(row.quintiles[4], excess) },
            { id: "dates", label: "交易日", numeric: true, render: (row) => integer.format(row.dates) },
            { id: "pairs", label: "有效配对", numeric: true, render: (row) => integer.format(row.pairs) },
          ]} /> : <EmptyState title="当前分段暂无成熟样本" />}
      </CardContent>
    </Card>
    <Card variant="inset">
      <CardHeader layout="toolbar">
        <div className="grid gap-1">
          <CardTitle asChild><h3>换手与成本敏感度</h3></CardTitle>
          <CardDescription>用完整形成日股票池选前 20%，持有 {report.horizon} 个交易日。各起点分开调仓，计入建仓、调仓和期末清仓的买卖金额。</CardDescription>
        </div>
        {priceOptions.length ? <SelectField label="收益报价口径" options={priceOptions.map(([key, label]) => ({ value: key, label }))}
          value={displayedBasis} onChange={(key) => setPriceBasis(key as keyof typeof priceBases)} /> : null}
      </CardHeader>
      <CardContent className="grid gap-3">
        {costSummary.length ? <WorkspaceBoardTable label="前 20% 组合成本情景" rows={costSummary} rowKey={(row) => row.model} columns={[
          { id: "model", label: "模型", render: (row) => models[row.model] },
          { id: "traded", label: "平均买卖合计占比", numeric: true, render: (row) => percentage.format(row.traded_weight) },
          { id: "coverage", label: "远期收益可核验权重", numeric: true, render: (row) => percentage.format(row.observed_weight) },
          { id: "dates", label: "可核验 / 成熟截面", numeric: true, render: (row) => `${row.priced_dates} / ${row.dates}` },
          ...scenarioCosts.map((cost) => ({ id: `cost-${cost}`, label: `${cost} 基点`, numeric: true,
            render: (row: Report["costs"][number]) => value(costs.get(`${row.model}:${cost}`)?.net_excess ?? null, excess) })),
          { id: "positive", label: "25 基点超额正值率", numeric: true,
            render: (row) => value(costs.get(`${row.model}:25`)?.net_positive_share ?? null, percentage) },
          { id: "p10", label: "25 基点超额 P10", numeric: true,
            render: (row) => value(costs.get(`${row.model}:25`)?.net_p10_excess ?? null, excess) },
        ]} /> : <EmptyState title="前 20% 持仓暂无可核验的起止报价" />}
        <p className="text-sm text-muted-foreground">按买入或卖出金额扣除假设费用。毛超额只对有起止报价的持仓计算，覆盖率另列。模型按目标权重估算换手，涨跌停、停牌持仓估值、排队成交和滑点尚未模拟。</p>
      </CardContent>
    </Card>
  </section>;
}
