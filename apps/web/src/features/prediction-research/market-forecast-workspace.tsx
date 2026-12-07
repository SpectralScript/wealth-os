"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useId, useState } from "react";

import { WorkspaceBoardDelta, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { MetricPlotSeries } from "@/features/metrics/metric-series";
import { fetchMarketForecast, type MarketForecast } from "@/lib/api/prediction-research";
import { MarketExpandingStudy } from "./market-expanding-study";
import { MarketStructureStudy } from "./market-structure-study";
import { ModelPublicationVersion, useModelVersion } from "./model-publication-version";

export const MARKET_FORECAST_ANCHOR = "market-return-forecast";
const periods = { "5": "5 个交易日", "20": "20 个交易日" };
const modelNames: Record<string, string> = {
  expanding_mean: "扩展历史均值", rolling_mean: "历史滚动均值", ewma: "EWMA", ridge: "Ridge",
  elastic_net: "Elastic Net", lightgbm: "浅层 LightGBM",
  logistic: "Logistic", historical_rate: "历史上涨频率",
};
const phaseOptions = { test: "独立测试", validation: "验证与选参" };
type Study = NonNullable<MarketForecast["study"]>;
type Candidate = Study["selected"][number];
const number = new Intl.NumberFormat("zh-CN");
const score = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 5 });

function displayParameters(item: Candidate) {
  return item.penalty == null
    ? `深度 ${item.max_depth} · ${item.num_leaves} 叶 · 叶最少 ${item.min_child_samples} 条`
    : `L2 强度 ${item.penalty}`;
}

function cadence(months: number) {
  return months === 3 ? "季度" : "半年";
}

function StudyResults({ study }: { study: Study }) {
  const [phaseName, setPhaseName] = useState<"test" | "validation">("test");
  const [details, setDetails] = useState(false);
  const phase = study[phaseName];
  const title = phaseOptions[phaseName];
  return <section className="grid gap-4">
    <FieldGroup layout="filters">
      <SelectField label="评估阶段" value={phaseName} options={phaseOptions}
        onChange={(value) => setPhaseName(value === "validation" ? "validation" : "test")} />
    </FieldGroup>
    <FactGrid facts={[
      { label: `${title}形成日`, value: `${phase.first_date} 至 ${phase.last_date}` },
      { label: "有效预测日", value: phase.samples },
      { label: "实际收益最后观察日", value: phase.last_label_end },
      { label: "验证期候选配置", value: `${study.trials.length} / ${study.search_budget}` },
    ]} />
    <WorkspaceBoardTable label={`${title}收益模型对比`} rows={phase.return_metrics} rowKey={(row) => row.model}
      columns={[
        { id: "model", label: "收益模型", render: (row) => modelNames[row.model] },
        { id: "mae", label: "MAE", numeric: true, render: (row) => rate(row.mae) },
        { id: "rmse", label: "RMSE", numeric: true, render: (row) => rate(row.rmse) },
        { id: "acc", label: "方向命中率", numeric: true, render: (row) => rate(row.direction_accuracy) },
        { id: "r2", label: "样本外 R²", numeric: true, render: (row) => rate(row.r2_oos) },
      ]} />
    <WorkspaceBoardTable label={`${title}上涨概率对比`} rows={phase.probability_metrics} rowKey={(row) => row.model}
      columns={[
        { id: "model", label: "方向模型", render: (row) => modelNames[row.model] },
        { id: "brier", label: "Brier 分数", numeric: true, render: (row) => score.format(row.brier) },
        { id: "loss", label: "对数损失", numeric: true, render: (row) => score.format(row.log_loss) },
        { id: "acc", label: "方向命中率", numeric: true, render: (row) => rate(row.accuracy) },
        { id: "observed", label: "实际上涨比例", numeric: true, render: (row) => rate(row.observed_rate) },
      ]} />
    <p className="text-sm text-muted-foreground">
      收益候选按验证 RMSE 选择，方向候选按验证 Brier 分数选择。样本外 R² 以历史滚动均值为基准。
      相邻交易日的收益标签可能重叠，预测日数用于说明覆盖。
    </p>
    <Button variant="outline" aria-expanded={details} className="justify-self-start" onClick={() => setDetails(!details)}>
      {details ? "收起参数和重训记录" : "查看参数和重训记录"}
    </Button>
    {details ? <>
      <WorkspaceBoardTable label="验证选定的参数" rows={study.selected} rowKey={(row) => row.model}
        columns={[
          { id: "model", label: "模型", render: (row) => modelNames[row.model] },
          { id: "cadence", label: "重训频率", render: (row) => cadence(row.cadence_months) },
          { id: "params", label: "模型参数", render: displayParameters },
        ]} />
      <WorkspaceBoardTable label={`${title}重训记录`} rows={phase.refits}
        rowKey={(row) => `${row.model}:${row.first_prediction}`}
        columns={[
          { id: "model", label: "模型", render: (row) => modelNames[row.model] },
          { id: "training", label: "训练形成日", render: (row) => `${row.first_training} 至 ${row.last_training}` },
          { id: "maturity", label: "最近训练标签结束日", render: (row) => row.last_label_end },
          { id: "scoring", label: "预测形成日", render: (row) => `${row.first_prediction} 至 ${row.last_prediction}` },
          { id: "samples", label: "成熟样本", numeric: true, render: (row) => number.format(row.samples) },
          { id: "features", label: "特征数", numeric: true, render: (row) => row.features },
        ]} />
      {phaseName === "validation" ? <WorkspaceBoardTable label="验证期全部候选" rows={study.trials}
        rowKey={(row) => `${row.candidate.model}:${row.candidate.cadence_months}:${displayParameters(row.candidate)}`}
        columns={[
          { id: "model", label: "模型", render: (row) => modelNames[row.candidate.model] },
          { id: "cadence", label: "重训频率", render: (row) => cadence(row.candidate.cadence_months) },
          { id: "params", label: "模型参数", render: (row) => displayParameters(row.candidate) },
          { id: "metric", label: "选择指标", render: (row) => row.metric === "rmse" ? "RMSE" : "Brier 分数" },
          { id: "score", label: "验证指标值", numeric: true, render: (row) => row.metric === "rmse" ? rate(row.score) : score.format(row.score) },
        ]} /> : null}
    </> : null}
  </section>;
}
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const signedPercent = new Intl.NumberFormat("zh-CN", { style: "percent", signDisplay: "exceptZero", maximumFractionDigits: 2 });
const rate = (value: number | null) => value === null ? "—" : percent.format(value);

const HistoryChart = dynamic(() => import("@/features/metrics/metric-series-chart").then((mod) => mod.MetricSeriesChart), {
  ssr: false,
  loading: () => <LoadingState>正在绘制市场预测对照</LoadingState>,
});

function ForecastHistory({ points }: {
  points: NonNullable<MarketForecast["forecast"]>["validation"];
}) {
  const start = points[0]?.sample_date;
  const end = points.at(-1)?.sample_date;
  if (!start || !end) return null;
  const plots: MetricPlotSeries[] = [
    { id: "realized", name: "实际收益", unit: "percent", chart: "line",
      points: points.map((point) => [point.sample_date, point.realized_return]) },
    { id: "mean", name: "历史滚动均值", unit: "percent", chart: "line",
      points: points.map((point) => [point.sample_date, point.forecasts.rolling_mean ?? null]) },
    { id: "ewma", name: "EWMA 预测", unit: "percent", chart: "line",
      points: points.map((point) => [point.sample_date, point.forecasts.ewma ?? null]) },
    { id: "ridge", name: "Ridge 预测", unit: "percent", chart: "line",
      points: points.map((point) => [point.sample_date, point.forecasts.ridge ?? null]) },
  ];
  if (points.some((point) => point.forecasts.expanding_mean != null)) {
    plots.push({ id: "expanding", name: "扩展历史均值", unit: "percent", chart: "line",
      points: points.map((point) => [point.sample_date, point.forecasts.expanding_mean ?? null]) });
  }
  if (points.some((point) => point.forecasts.lightgbm != null)) {
    plots.push({ id: "lightgbm", name: "浅层 LightGBM", unit: "percent", chart: "line",
      points: points.map((point) => [point.sample_date, point.forecasts.lightgbm ?? null]) });
  }
  return <HistoryChart label="独立测试期市场收益预测与实际" range={{ start, end }} plots={plots}
    reference={{ value: 0 }} tradingSessions compact />;
}

export function MarketForecastWorkspace({ token, owner }: { token: string; owner: string }) {
  const dateId = useId();
  const [horizon, setHorizon] = useState("20");
  const [sampleDate, setSampleDate] = useState("");
  const [showFeatures, setShowFeatures] = useState(false);
  const { version, selectVersion } = useModelVersion(horizon, sampleDate);
  const query = useQuery({
    queryKey: ["market-forecast", owner, horizon, sampleDate, version],
    queryFn: ({ signal }) => fetchMarketForecast(token, horizon, sampleDate, signal, version),
    staleTime: 60_000,
    retry: false,
  });
  const report = query.data?.forecast;
  const study = query.data?.study;
  const expanding = query.data?.expanding;
  const logistic = study?.test.probability_metrics.find((row) => row.model === "logistic");
  return <Card id={MARKET_FORECAST_ANCHOR} className="scroll-mt-24">
    <CardHeader>
      <CardTitle asChild><h2>{expanding ? "M01 · 多宽基市场收益预测" : "M01 · 中证全指市场收益预测"}</h2></CardTitle>
      <CardDescription>{expanding ? "使用近 20 年标准指数行情，按固定起点扩展训练窗，比较单指数与多指数模型。" : "使用近十年标准行情，按八年训练窗滚动拟合。"}</CardDescription>
    </CardHeader>
    <CardContent className="grid gap-4">
      <FieldGroup layout="filters">
        <SelectField label="市场预测周期" options={periods} value={horizon} onChange={setHorizon} />
        <Field>
          <FieldLabel htmlFor={dateId}>市场预测日期</FieldLabel>
          <DatePicker id={dateId} aria-label="市场预测日期" value={sampleDate} onChange={setSampleDate}
            placeholder="最新已发布结果" />
        </Field>
        {sampleDate ? <Button variant="outline" className="self-end justify-self-start"
          onClick={() => setSampleDate("")}>查看最新市场预测</Button> : null}
      </FieldGroup>
          <ModelPublicationVersion data={query.data} version={version} selectVersion={selectVersion} />
      {query.isPending ? <LoadingState>正在读取市场收益预测</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
          : report ? <>
            {query.data.structure ? <MarketStructureStudy study={query.data.structure} /> : null}
            {expanding ? <MarketExpandingStudy study={expanding} /> : <>
            <FactGrid facts={[
              { label: "预测基准", value: `中证全指 · ${query.data.benchmark}` },
              { label: "预测日期", value: report.sample_date },
              ...(study ? [
                { label: "十年样本范围", value: `${study.history_start} 至 ${study.history_end}` },
                { label: "研究交易日", value: number.format(study.sessions) },
                { label: "验证最优收益学习模型", value: modelNames[study.primary_return] },
              ] : []),
              ...(logistic ? [{ label: "Logistic 上涨概率", value: rate(logistic.probability) }] : []),
              { label: "成熟训练日期", value: report.training_dates },
              { label: "最近训练标签结束日", value: report.last_training_label_end },
              { label: "入模 / 候选特征", value: `${report.features.filter((feature) => feature.used).length} / ${report.features.length}` },
            ]} />
            <WorkspaceBoardTable label="市场收益预测模型对照" rows={report.models} rowKey={(row) => row.model}
              columns={[
                { id: "name", label: "模型", render: (row) => modelNames[row.model] },
                { id: "prediction", label: "预期收益", numeric: true, render: (row) => (
                  <WorkspaceBoardDelta value={row.prediction}>{signedPercent.format(row.prediction)}</WorkspaceBoardDelta>
                ) },
              ]} />
            {report.lightgbm_message ? <p className="text-sm text-muted-foreground">{report.lightgbm_message}</p> : null}
            {study ? <StudyResults study={study} /> : null}
            </>}
            {report.validation.length ? <ForecastHistory points={report.validation} /> : null}
            <Button variant="outline" aria-expanded={showFeatures} className="justify-self-start"
              onClick={() => setShowFeatures(!showFeatures)}>{showFeatures ? "收起特征覆盖" : "查看特征覆盖"}</Button>
            {showFeatures ? <WorkspaceBoardTable label="市场预测特征覆盖" rows={report.features} rowKey={(row) => row.name}
              columns={[
                { id: "name", label: "特征", render: (row) => row.label },
                { id: "coverage", label: "训练覆盖率", numeric: true, render: (row) => rate(row.training_coverage) },
                { id: "today", label: "当日观测", render: (row) => row.available_today ? "有数据" : "缺失" },
                { id: "used", label: "入模", render: (row) => row.used ? "已采用" : "未采用" },
              ]} /> : null}
          </> : <EmptyState title="暂无市场收益预测">{query.data.message}</EmptyState>}
    </CardContent>
  </Card>;
}
