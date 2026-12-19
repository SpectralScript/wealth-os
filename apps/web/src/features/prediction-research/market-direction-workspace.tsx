"use client";

import { ReportViews } from "./report-views";

import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { fetchMarketDirection } from "@/lib/api/prediction-research";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { MarketDirectionBasisReview } from "./market-direction-basis-review";
import { MarketDirectionTimeFrequency } from "./market-direction-time-frequency";
import { MarketDirectionValidation } from "./market-direction-validation";
import { MarketDirectionCondition } from "./market-direction-condition";
import { MarketDirectionFactorGroups } from "./market-direction-factor-groups";
import { MarketDirectionStockTransfer } from "./market-direction-stock-transfer";
import { MarketDirectionRefinement } from "./market-direction-refinement";
import { MarketDirectionExperiments } from "./market-direction-experiments";
import { ModelMetricBars } from "./model-metric-bars";
import { ModelPublicationVersion, useModelVersion } from "./model-publication-version";

export const MARKET_DIRECTION_ANCHOR = "market-direction-forecast";

type Forecast = NonNullable<OpenApiSchemas["MarketDirectionResearchRead"]["forecast"]>;
type Score = OpenApiSchemas["MarketDirectionScoreRead"];
const periodOptions = { "1": "1 个交易日", "5": "5 个交易日", "20": "20 个交易日", "60": "60 个交易日" };
const modelNames: Record<string, string> = {
  neutral: "中性概率基准",
  expanding_frequency: "扩展历史频率",
  rolling_frequency: "近 252 个成熟样本频率",
  logistic_index: "指数特征 Logistic",
  logistic_breadth: "全市场结构 Logistic",
  lightgbm_breadth: "全市场结构 LightGBM",
  frozen_direction: "冻结版 LightGBM",
  ridge_binary: "Ridge 二分类",
  ridge_binary_calibrated: "校准 Ridge 二分类",
  ridge_recent_calibrated: "校准八年滚动 Ridge",
  ridge_return_calibrated: "Ridge 收益信号校准",
  ridge_blend: "方向与收益概率融合",
  incumbent: "同期冻结对照",
  ridge_time: "时域 Ridge",
  ridge_calibrated: "校准时域 Ridge",
  weak_overlay: "弱广度修正",
};
const verdictNames: Record<Forecast["verdict"], string> = {
  advantage: "概率误差优于基准",
  underperforms: "概率误差高于基准",
  inconclusive: "尚无稳定优势",
};
const rate = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const score = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 4, maximumFractionDigits: 4 });
const number = new Intl.NumberFormat("zh-CN");
const probability = (value: number | null) => value == null ? "—" : rate.format(value);
const metric = (value: number | null) => value == null ? "—" : score.format(value);
const label = (key: string) => modelNames[key] ?? key;
const pointChange = new Intl.NumberFormat("zh-CN", { signDisplay: "exceptZero", maximumFractionDigits: 2 });
const points = (value: number) => `${pointChange.format(value * 100)} 个百分点`;
const signal = (value: number) => value >= 0.60 ? "偏向上涨" : value <= 0.40 ? "偏向未上涨" : "方向信号较弱";

function DirectionEvidence({ forecast }: { forecast: Forecast }) {
  const [symbol, setSymbol] = useState(forecast.benchmark);
  const [phase, setPhase] = useState("index");
  const [detail, setDetail] = useState(false);
  const binary = "target" in forecast;
  const adopted = binary ? forecast.default_release : null;
  const optimization = binary ? forecast.direction_optimization : null;
  const verdict = (result: Forecast["verdict"]) => !optimization ? verdictNames[result] :
    result === "advantage" ? "命中率提升获支持" : result === "underperforms" ? "命中率下降获支持" : "提升尚未确认";
  const overview = forecast.overview.map((row) => ({
    horizon: row.horizon, verdict: row.verdict,
    model: "model" in row ? row.model : null,
    probabilityUp: "probability_up" in row ? row.probability_up : row.trained.up,
    threshold: "threshold" in row ? row.threshold : null,
    accuracy: "accuracy" in row ? row.accuracy : null,
    baselineAccuracy: "baseline_accuracy" in row ? row.baseline_accuracy : null,
  }));
  const active = forecast.indices.find((index) => index.symbol === symbol);
  const up = active ? "probability_up" in active ? active.probability_up : active.trained.up : null;
  const baseline = active ? "baseline_probability_up" in active
    ? active.baseline_probability_up : active.reference.up : null;
  const actual = active && "observed_frequency" in active ? active.observed_frequency : null;
  const rows = phase === "validation"
    ? forecast.validation
    : phase === "panel" ? forecast.test : active?.scores ?? [];
  const paired = phase === "panel" ? forecast.interval : active?.interval;
  const bins = active?.calibration.filter((point) => !("direction" in point) || point.direction === "up") ?? [];
  const similar = up == null ? undefined : bins.find((point) => up >= point.lower &&
    (up < point.upper || point.upper === 1));
  const fields = forecast.features.map(({ label: name }) => name).join("、");
  const activeScore = active?.scores.find((item) => item.model === forecast.candidate);
  const activeFrozen = active?.scores.find((item) => item.model === forecast.baseline);
  const directionComparison = phase === "panel" ? optimization?.direction_comparison :
    active && "direction_comparison" in active ? active.direction_comparison : null;
  const breakdown = phase === "panel" ? optimization?.breakdown :
    active && "breakdown" in active ? active.breakdown : null;

  return <>
    {binary ? <p className="text-sm text-muted-foreground">
      模型只输出上涨概率。60% 表示模型估计有六成机会收涨。期末持平归入「未上涨」。
      {optimization ? "方向命中率按验证期选定的门槛计算，Brier 分数按原概率计算。" : null}
    </p> : <p className="text-sm text-muted-foreground">
      这是此前发布的三分类报告。总览提取其中的上涨概率，评估沿用该版本的统计口径。
    </p>}
    {adopted ? <p className="text-sm text-muted-foreground">
      {adopted.approved_on} 确认为默认方案。各周期按中证全指共同历史样本的方向命中率选定。
    </p> : null}
    <WorkspaceBoardTable label="中证全指四周期上涨概率" rows={overview} rowKey={(row) => String(row.horizon)} columns={[
      { id: "period", label: "预测周期", render: (row) => `${row.horizon} 个交易日` },
      ...(adopted ? [{
        id: "model", label: "默认模型", render: (row: typeof overview[number]) => row.model ? label(row.model) : "—",
      }] : []),
      { id: "up", label: "上涨概率", numeric: true, render: (row) => probability(row.probabilityUp) },
      { id: "signal", label: "方向解读", render: (row) => row.threshold == null
        ? signal(row.probabilityUp) : row.probabilityUp > row.threshold ? "判断上涨" : "判断未上涨" },
      ...(optimization ? [{
        id: "accuracy", label: adopted ? "冻结对照 / 默认命中率" : "旧版 / 本版命中率", numeric: true,
        render: (row: typeof overview[number]) => `${probability(row.baselineAccuracy ?? null)} / ${probability(row.accuracy ?? null)}`,
      }] : []),
      { id: "verdict", label: "样本外结论", render: (row) => verdict(row.verdict) },
    ]} />
    <FieldGroup layout="filters">
      <SelectField label="方向研究评估范围" value={phase} onChange={setPhase}
        options={{ index: "单指数样本外", panel: "全部宽基样本外", validation: "验证与选模" }} />
      <SelectField label="方向预测指数" value={symbol} onChange={setSymbol}
        options={forecast.indices.map((index) => ({ value: index.symbol, label: `${index.name} · ${index.symbol}` }))} />
    </FieldGroup>
    <ReportViews views={{
      "预测解读": <>
        {active ? <FactGrid facts={[
          { label: `${active.name}上涨概率`, value: probability(up) },
          { label: "同日基准上涨概率", value: probability(baseline) },
          { label: adopted ? "当前默认模型" : "验证选定分类器", value: label(forecast.candidate) },
          { label: adopted ? "冻结对照" : "验证选定基准", value: label(forecast.baseline) },
          { label: "样本外形成日", value: `${forecast.test_from} 至 ${forecast.test_through}` },
          { label: "方向命中率", value: probability(activeScore?.accuracy ?? null) },
          ...(optimization ? [
            { label: "研究判定门槛", value: probability(optimization.threshold) },
            { label: "冻结版同样本命中率", value: probability(activeFrozen?.accuracy ?? null) },
          ] : []),
          { label: "该指数成熟预测日", value: activeScore ? number.format(activeScore.dates) : "—" },
        ]} /> : null}
        {active && up != null && binary ? <Card variant="inset" density="compact">
          <CardHeading title="这次预测怎么读" />
          <CardContent className="grid gap-2 text-sm">
            <p>{active.name}未来 {forecast.horizon} 个交易日的上涨概率为 {probability(up)}。
              {optimization ? `按研究门槛判定${up > optimization.threshold ? "上涨" : "未上涨"}。` : `${signal(up)}。`}
              该指数成熟的样本外预测日中，实际上涨频率为 {probability(actual)}。</p>
            {similar ? <p>
              历史上有 {number.format(similar.samples)} 次样本外预测落在同一概率区间
              （{rate.format(similar.lower)}–{rate.format(similar.upper)}），其中 {probability(similar.observed_frequency)} 最终收涨。
              {similar.samples < 30 ? " 这一组样本较少。" : null}
              {forecast.horizon > 1 ? " 相邻预测可能覆盖同一批交易日。" : null}
            </p> : <p>样本外记录中，这个概率区间暂无可对照的预测。</p>}
            <p>{active.interval.upper < 0 ? "相同样本里，模型的概率误差低于基准。"
              : active.interval.lower > 0 ? "相同样本里，模型的概率误差高于基准。"
                : "考虑相邻预测的收益区间重叠后，误差差异仍可能来自样本波动。"}
            </p>
          </CardContent>
        </Card> : null}
      </>,
      "样本外对照": <>
        {optimization && phase !== "validation" && directionComparison && breakdown ? <Card variant="inset" density="compact">
          <CardHeading title="与冻结版的方向命中率对照" />
          <CardContent layout="grid" spacing="compact">
            <p className="text-sm text-muted-foreground">
              同一批预测日的命中率差为 {points(directionComparison.mean)}。按 {directionComparison.block_days} 个交易日分块估计，95% 区间为 {points(directionComparison.lower)} 至 {points(directionComparison.upper)}。
              {forecast.candidate === "frozen_direction" ? "验证期保留了原模型。" : null}
            </p>
            <ModelMetricBars label="逐年命中率变化（本版减冻结版）"
              rows={breakdown.filter((row) => /^\d{4}$/.test(row.label)).map((row) => ({
                name: row.label, value: row.after_accuracy - row.before_accuracy,
              }))} format={points} />
            <WorkspaceBoardTable label="方向命中率分年度与市场表现" rows={breakdown} rowKey={(row) => row.label} columns={[
              { id: "period", label: "样本范围", render: (row) => row.label },
              { id: "days", label: "预测日", numeric: true, render: (row) => number.format(row.days) },
              { id: "before", label: "冻结版命中率", numeric: true, render: (row) => probability(row.before_accuracy) },
              { id: "after", label: "本版命中率", numeric: true, render: (row) => probability(row.after_accuracy) },
              { id: "delta", label: "命中率变化", numeric: true, render: (row) => points(row.after_accuracy - row.before_accuracy) },
            ]} />
          </CardContent>
        </Card> : null}
        <WorkspaceBoardTable label="方向模型与历史基准对照" rows={rows} rowKey={(row: Score) => row.model} columns={[
          { id: "model", label: "模型", render: (row) => label(row.model) },
          { id: "brier", label: "Brier 分数", numeric: true, render: (row) => metric(row.brier) },
          { id: "logloss", label: "对数损失", numeric: true, render: (row) => metric(row.log_loss) },
          { id: "auc", label: "方向 AUC", numeric: true, render: (row) => metric(row.auc) },
          { id: "acc", label: "方向命中率", numeric: true, render: (row) => probability(row.accuracy) },
          ...(optimization ? [
            { id: "balanced", label: "平衡命中率", numeric: true, render: (row: Score) => probability(row.balanced_accuracy ?? null) },
            { id: "threshold", label: "方向门槛", numeric: true, render: (row: Score) => probability(row.threshold ?? null) },
          ] : []),
          ...(optimization && !adopted && phase === "validation" ? [{
            id: "eligible", label: "概率质量要求", render: (row: Score) => optimization.validation_trials.find(
              (trial) => trial.model === row.model && trial.threshold === row.threshold,
            )?.eligible ? "通过" : "未通过",
          }] : []),
          { id: "coverage", label: "偏强信号覆盖", numeric: true, render: (row) => probability(row.confident_coverage) },
          { id: "selective", label: "偏强信号命中率", numeric: true, render: (row) => probability(row.confident_accuracy) },
          { id: "samples", label: "成熟样本", numeric: true, render: (row) => number.format(row.samples) },
        ]} />
        {optimization && !adopted && phase === "validation" ? <p className="text-sm text-muted-foreground">
          候选概率在中证全指和宽基面板的验证误差均须达到原版水平。通过后比较方向命中率，并考虑上涨和未上涨两类的识别能力。
        </p> : null}
        {phase !== "validation" && paired ? <p className="text-sm text-muted-foreground">
          Brier 分数越低，概率预测越贴近实际结果。模型相对基准的差值为 {metric(paired.mean)}，95% 区间为 {metric(paired.lower)} 至 {metric(paired.upper)}。
          按 {paired.block_days} 个交易日分块，差值为负表示分类器误差较低。
        </p> : null}
      </>,
      "概率校准": active ? <section aria-label={`${active.name}概率校准`} className="grid gap-3">
        <h3 className="font-medium">{active.name}样本外上涨概率校准</h3>
        <ModelMetricBars label="实际发生率减预测概率" rows={bins.map((point) => ({
          name: `${rate.format(point.lower)}–${rate.format(point.upper)}`,
          value: point.observed_frequency - point.mean_probability,
        }))} format={(value) => rate.format(value)} />
        <WorkspaceBoardTable label="概率校准分箱" rows={bins} rowKey={(point) => String(point.lower)} columns={[
          { id: "range", label: "概率区间", render: (row) => `${rate.format(row.lower)}–${rate.format(row.upper)}` },
          { id: "mean", label: "平均预测概率", numeric: true, render: (row) => probability(row.mean_probability) },
          { id: "observed", label: "实际发生率", numeric: true, render: (row) => probability(row.observed_frequency) },
          { id: "count", label: "成熟样本", numeric: true, render: (row) => number.format(row.samples) },
        ]} />
      </section> : null,
      "因子增量": binary && forecast.direction_factor_groups ? <MarketDirectionFactorGroups
        report={forecast.direction_factor_groups} activeHorizon={forecast.horizon} /> : null,
      "股票预训练": binary && forecast.direction_stock_transfer ? <MarketDirectionStockTransfer
        report={forecast.direction_stock_transfer} activeHorizon={forecast.horizon} /> : null,
      "条件表现": binary && forecast.direction_condition ? <MarketDirectionCondition
        report={forecast.direction_condition} activeHorizon={forecast.horizon} /> : null,
      "方向验证": binary && forecast.direction_validation ? <MarketDirectionValidation
        report={forecast.direction_validation} activeHorizon={forecast.horizon} /> : null,
      "时间频率": binary && forecast.direction_time_frequency ? <MarketDirectionTimeFrequency
        key={`frequency-${forecast.direction_time_frequency.as_of}`} report={forecast.direction_time_frequency} /> : null,
      "基准复核": binary && forecast.direction_basis_review ? <MarketDirectionBasisReview
        key={`basis-${forecast.direction_basis_review.as_of}`} report={forecast.direction_basis_review} /> : null,
      "模型优化": binary && forecast.direction_refinement && !forecast.direction_basis_review ? <MarketDirectionRefinement
        key={forecast.direction_refinement.frozen_through} report={forecast.direction_refinement} /> : null,
      "研究实验": binary && forecast.direction_experiments && !forecast.direction_refinement ? <MarketDirectionExperiments
        key={forecast.horizon} report={forecast.direction_experiments}
        benchmarkName={forecast.indices.find((index) => index.symbol === forecast.benchmark)?.name ?? forecast.benchmark} /> : null,
    }} />
    <Button variant="outline" aria-expanded={detail} className="justify-self-start" onClick={() => setDetail(!detail)}>
      {detail ? "收起训练口径" : "查看训练口径"}
    </Button>
    {detail ? <>
      <FactGrid facts={[
        { label: "标准指数历史", value: `${forecast.history_start} 至 ${forecast.history_end}` },
        { label: "验证形成日", value: `${forecast.validation_from} 至 ${forecast.validation_through}` },
        { label: "最新训练标签截止", value: forecast.last_training_label_end },
        { label: "最新训练日 / 指数日", value: `${number.format(forecast.training_dates)} / ${number.format(forecast.training_pairs)}` },
        { label: "当前模型使用的特征", value: fields },
      ]} />
      <ul className="grid gap-1 text-sm text-muted-foreground">
        {forecast.notes.map((note) => <li key={note}>{note}</li>)}
      </ul>
    </> : null}
  </>;
}

export function MarketDirectionWorkspace({ token, owner }: { token: string; owner: string }) {
  const dateId = useId();
  const [horizon, setHorizon] = useState("20");
  const [date, setDate] = useState("");
  const { version, selectVersion } = useModelVersion(horizon, date);
  const query = useQuery({
    queryKey: ["market-direction", owner, horizon, date, version],
    queryFn: ({ signal }) => fetchMarketDirection(token, horizon, date, signal, version),
    staleTime: 60_000,
    retry: false,
  });
  const latest = query.data?.forecast;
  return <Card id={MARKET_DIRECTION_ANCHOR} className="scroll-mt-24">
    <CardHeading level={2} title="M02 · 市场上涨概率"
      description={latest
        ? `${latest.sample_date} 盘后形成 · 预测未来 ${latest.horizon} 个交易日累计收益为正的概率`
        : "查看四个交易周期的上涨概率和样本外评价。"} />
    <CardContent layout="grid">
      <FieldGroup layout="filters">
        <SelectField label="方向预测周期" options={periodOptions} value={horizon} onChange={setHorizon} />
        <DatePickerField label="方向预测日期" id={dateId} aria-label="方向预测日期" value={date} onChange={setDate}
          placeholder="最新已发布结果" />
        {date ? <Button variant="outline" className="self-end justify-self-start" onClick={() => setDate("")}>
          查看最新方向预测
        </Button> : null}
      </FieldGroup>
      <ModelPublicationVersion data={query.data} version={version} selectVersion={selectVersion}
        latestLabel={date ? "最新已发布" : "当前默认模型"} />
      {query.isPending ? <LoadingState>正在读取市场上涨概率</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
          : latest ? <DirectionEvidence forecast={latest} />
          : <EmptyState title="暂无市场上涨概率报告">
            {query.data.message ?? "当前日期尚无已发布研究结果。"}
          </EmptyState>}
    </CardContent>
  </Card>;
}
