"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useState } from "react";

import { marketWorkspaces } from "@/components/layout/main-navigation";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { MetricPlotSeries } from "@/features/metrics/metric-series";
import { fetchMarketRisk, type MarketRisk } from "@/lib/api/prediction-research";
import { ModelPublicationVersion, useModelVersion } from "./model-publication-version";

export const MARKET_RISK_ANCHOR = "market-risk-forecast";
const periods = { "5": "5 个交易日", "10": "10 个交易日", "20": "20 个交易日", "60": "60 个交易日" };
const thresholds = {
  default: "按预测周期设定", "-0.03": "−3%", "-0.05": "−5%", "-0.08": "−8%",
  "-0.10": "−10%", "-0.12": "−12%", "-0.15": "−15%",
};
const taskNames = {
  expected_return: "期末收益", volatility: "实现波动率", quantiles: "期末收益分位数",
  historical_quantiles: "历史收益分位基准",
  loss_probability: "期末下跌事件", up_probability: "期末上涨概率",
  adverse_excursion: "最大不利变动", maximum_drawdown: "最大回撤",
};
const modelNames: Record<string, string> = {
  rolling_mean: "历史滚动均值", historical_rate: "历史频率", ewma: "EWMA", garch: "GARCH(1,1)",
  har: "HAR", ridge: "Ridge", logistic: "Logistic", lightgbm: "浅层 LightGBM",
  p10: "P10", p25: "P25", p50: "P50", p75: "P75", p90: "P90",
};
const metrics = { mae: "MAE", brier: "Brier", pinball: "分位损失" };
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const signed = new Intl.NumberFormat("zh-CN", {
  style: "percent", signDisplay: "exceptZero", maximumFractionDigits: 2,
});
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const rate = (value: number | undefined | null) => value == null ? "—" : percent.format(value);
type Report = NonNullable<MarketRisk["forecast"]>;

const HistoryChart = dynamic(() => import("@/features/metrics/metric-series-chart").then((mod) => mod.MetricSeriesChart), {
  ssr: false,
  loading: () => <LoadingState>正在绘制样本外波动率</LoadingState>,
});

function VolatilityHistory({ points }: { points: Report["validation"] }) {
  const start = points[0]?.sample_date;
  const end = points.at(-1)?.sample_date;
  if (!start || !end) return null;
  const plots: MetricPlotSeries[] = [
    { id: "actual", name: "实际波动率", chart: "line", unit: "percent",
      points: points.map((point) => [point.sample_date, point.realized_volatility]) },
    { id: "ewma", name: "EWMA 预测", chart: "line", unit: "percent",
      points: points.map((point) => [point.sample_date, point.forecasts.volatility?.ewma ?? null]) },
    { id: "har", name: "HAR 预测", chart: "line", unit: "percent",
      points: points.map((point) => [point.sample_date, point.forecasts.volatility?.har ?? null]) },
  ];
  return <HistoryChart label="市场样本外波动率对照" range={{ start, end }} plots={plots} tradingSessions compact />;
}

function RiskReport({ report, benchmark }: { report: Report; benchmark?: string | null }) {
  const score = (task: keyof typeof taskNames, ...models: string[]) =>
    models.map((model) => report.scores.find((row) => row.task === task && row.model === model)).find(Boolean);
  const expected = score("expected_return", "ewma");
  const loss = score("loss_probability", "logistic", "historical_rate");
  const up = score("up_probability", "logistic", "historical_rate");
  const adverse = score("adverse_excursion", "lightgbm", "ridge");
  const drawdown = score("maximum_drawdown", "lightgbm", "ridge");
  return <>
    <FactGrid facts={[
      { label: "基准与预测日", value: `${benchmark ?? "中证全指"} · ${report.sample_date}` },
      { label: "预期绝对收益（EWMA）", value: expected ? signed.format(expected.prediction) : "—" },
      { label: "预期实现波动率（EWMA，未年化）", value: rate(score("volatility", "ewma")?.prediction) },
      { label: "期末上涨概率", value: up ? `${rate(up.prediction)} · ${modelNames[up.model]}` : "—" },
      { label: `期末收益低于 ${signed.format(report.loss_threshold)} 的概率`,
        value: loss ? `${rate(loss.prediction)} · ${modelNames[loss.model]}` : "—" },
      { label: "预期最大不利变动 / 回撤", value: `${rate(adverse?.prediction)} / ${rate(drawdown?.prediction)}` },
    ]} />
    <section className="grid gap-3" aria-label="期末收益分布">
      <h3 className="text-sm font-semibold">期末收益分位数</h3>
      <FactGrid facts={["p10", "p25", "p50", "p75", "p90"].map((key) => {
        const row = score("quantiles", key);
        return { label: key.toUpperCase(), value: row ? signed.format(row.prediction) : "—" };
      })} />
      <p className="text-sm text-muted-foreground">
        P10 至 P90 是分位回归给出的中间 80% 预测区间。上涨和下跌概率由独立的事件模型估计。
      </p>
    </section>
    {report.messages.length > 0 ? <Alert><AlertDescription>{report.messages.join(" ")}</AlertDescription></Alert> : null}
    <section className="grid gap-3" aria-label="风险模型验证">
      <h3 className="text-sm font-semibold">样本外验证</h3>
      <FactGrid facts={[
        { label: "训练日期 / 下跌事件", value: `${report.training_dates} / ${report.training_loss_events}` },
        { label: "样本外窗口 / 入模特征", value: `${report.validation.length} / ${report.feature_count}` },
        { label: "最后训练标签结束日", value: report.last_training_label_end },
        { label: "平均预测 / 实际下跌事件比例", value: `${rate(report.mean_predicted_loss_rate)} / ${rate(report.observed_loss_rate)}` },
        { label: "实际低于 P10 的比例", value: rate(report.observed_p10_rate) },
        { label: "实际落入 P10 至 P90 的比例", value: rate(report.quantile_interval_coverage) },
      ]} />
      <WorkspaceBoardTable label="市场风险模型对照" rows={report.scores} rowKey={(row) => `${row.task}:${row.model}`}
        columns={[
          { id: "task", label: "预测项目", render: (row) => taskNames[row.task] },
          { id: "model", label: "模型", render: (row) => modelNames[row.model] ?? row.model },
          { id: "prediction", label: "预测值", numeric: true, render: (row) => signed.format(row.prediction) },
          { id: "score", label: "样本外误差", render: (row) => row.score == null ? "—"
            : `${metrics[row.metric]} ${row.metric === "mae" ? percent.format(row.score) : decimal.format(row.score)}` },
          { id: "samples", label: "样本数", numeric: true, render: (row) => row.samples },
        ]} />
      {report.validation.length ? <VolatilityHistory points={report.validation} />
        : <EmptyState title="暂无已成熟的样本外窗口">当前历史只满足最新一期预测的训练要求。</EmptyState>}
    </section>
  </>;
}

export function MarketRiskWorkspace({ token, owner }: { token: string; owner: string }) {
  const dateId = useId();
  const [horizon, setHorizon] = useState("20");
  const [threshold, setThreshold] = useState("default");
  const [sampleDate, setSampleDate] = useState("");
  const { version, selectVersion } = useModelVersion(horizon, sampleDate, threshold);
  const query = useQuery({
    queryKey: ["market-risk", owner, horizon, sampleDate, threshold, version],
    queryFn: ({ signal }) => fetchMarketRisk(token, horizon, sampleDate, threshold, signal, version),
    staleTime: 60_000,
    retry: false,
  });
  return <Card id={MARKET_RISK_ANCHOR} className="scroll-mt-24">
    <CardHeader layout="toolbar">
      <div className="grid gap-1.5">
        <CardTitle asChild><h2>M03 · 中证全指市场风险预测</h2></CardTitle>
        <CardDescription>同一预测日和周期的预期收益、期末收益分布与路径损失。</CardDescription>
      </div>
      <Button asChild variant="outline" size="sm"><Link href={marketWorkspaces.overview.href}>查看当前市场状态</Link></Button>
    </CardHeader>
    <CardContent className="grid gap-4">
      <FieldGroup layout="filters">
        <SelectField label="风险预测周期" options={periods} value={horizon} onChange={setHorizon} />
        <SelectField label="期末下跌阈值" options={thresholds} value={threshold} onChange={setThreshold} />
        <Field>
          <FieldLabel htmlFor={dateId}>风险预测日期</FieldLabel>
          <DatePicker id={dateId} aria-label="风险预测日期" value={sampleDate} onChange={setSampleDate}
            placeholder="最新已发布结果" />
        </Field>
        {sampleDate ? <Button variant="outline" className="justify-self-start"
          onClick={() => setSampleDate("")}>查看最新风险预测</Button> : null}
      </FieldGroup>
          <ModelPublicationVersion data={query.data} version={version} selectVersion={selectVersion} />
      {query.isPending ? <LoadingState>正在读取市场风险预测</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
          : query.data.forecast ? <RiskReport report={query.data.forecast} benchmark={query.data.benchmark} />
            : <EmptyState title="暂无市场风险预测">{query.data.message}</EmptyState>}
    </CardContent>
  </Card>;
}
