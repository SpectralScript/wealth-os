"use client";

import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { SelectField } from "@/components/ui/select-field";
import { PagePagination } from "@/components/ui/table-pagination";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { fetchStockRisk, PREDICTION_RESEARCH_PATH } from "@/lib/api/prediction-research";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { ModelMetricBars } from "./model-metric-bars";
import { ModelPublicationVersion, useModelVersion } from "./model-publication-version";

const periods = { "1": "1 个交易日", "5": "5 个交易日", "20": "20 个交易日", "60": "60 个交易日" };
const thresholds = {
  default: "随预测周期变化", "-0.05": "−5%", "-0.08": "−8%", "-0.10": "−10%",
  "-0.15": "−15%", "-0.20": "−20%", "-0.25": "−25%",
};
const modelNames: Record<string, string> = {
  volatility: "实现波动率 · LightGBM",
  volatility_ewma: "实现波动率 · EWMA",
  adverse: "最大不利变动 · LightGBM",
  loss_probability: "大幅亏损概率 · LightGBM",
  loss_logistic: "大幅亏损概率 · Logistic",
  loss_probability_frequency: "大幅亏损概率 · 历史频率",
  limit_down: "收盘跌停概率 · LightGBM",
  limit_down_frequency: "收盘跌停概率 · 历史频率",
  p05: "收益 P05 · 分位回归",
  p10: "收益 P10 · 分位回归",
  center: "收益中心 · LightGBM",
  center_zero: "收益中心 · 零收益基准",
  adverse_history: "最大不利变动 · 历史均值",
  p05_history: "收益 P05 · 历史分位数",
  p10_history: "收益 P10 · 历史分位数",
};
const statisticNames = { mae: "平均绝对误差", brier: "Brier 分数", pinball: "分位数损失" };
const number = new Intl.NumberFormat("zh-CN");
const ratio = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 5 });
const pct = (value: number | null) => value == null ? "—" : ratio.format(value);
const pageSize = 25;
const estimates = { raw: "原始预测", calibrated: "校准后预测" };

function scoreVariant(model: string, calibration: boolean) {
  if (calibration) return model.endsWith("_calibrated") ? "校准后" : "校准前";
  if (model.endsWith("_short")) return "最多 126 日";
  return /(_frequency|_history|_zero|_ewma)$/.test(model) ? "基准" : "最多 252 日";
}

function RiskScores({ scores, calibration = false }: {
  scores: OpenApiSchemas["StockRiskMetricRead"][];
  calibration?: boolean;
}) {
  return <WorkspaceBoardTable label={calibration ? "校准前后对照" : "样本外风险验证"} rows={scores} rowKey={(row) => row.model}
    columns={[
      { id: "model", label: "任务与模型", render: (row) => modelNames[row.model.replace(/_(short|calibrated)$/, "")] ?? row.model },
      { id: "variant", label: calibration ? "预测版本" : "训练窗口", render: (row) => scoreVariant(row.model, calibration) },
      { id: "statistic", label: "评价指标", render: (row) => statisticNames[row.statistic] },
      { id: "score", label: "指标值", numeric: true, render: (row) => row.statistic === "brier" ? decimal.format(row.score) : pct(row.score) },
      { id: "observed", label: "实际均值或发生率", numeric: true, render: (row) => pct(row.observed) },
      { id: "mean", label: "预测均值", numeric: true, render: (row) => pct(row.predicted_mean) },
      { id: "pairs", label: "有效配对", numeric: true, render: (row) => number.format(row.pairs) },
      { id: "dates", label: "有效截面", numeric: true, render: (row) => row.dates },
    ]} />;
}

export function StockRiskWorkspace() {
  const { accessToken, user } = useSession();
  const dateId = useId();
  const searchId = useId();
  const [horizon, setHorizon] = useState("20");
  const [day, setDay] = useState("");
  const [threshold, setThreshold] = useState("default");
  const [estimate, setEstimate] = useState("raw");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const { version, selectVersion } = useModelVersion(horizon, day, threshold);
  const query = useQuery({
    queryKey: ["stock-risk", user?.id, horizon, day, threshold, version],
    queryFn: ({ signal }) => fetchStockRisk(accessToken!, horizon, day, threshold, signal, version),
    enabled: Boolean(accessToken && user),
    retry: false,
    staleTime: 60_000,
  });
  const forecast = query.data?.forecast;
  const code = search.trim().toUpperCase();
  const matches = (code ? forecast?.rows.filter((row) => row.entity_id.includes(code)) : forecast?.rows) ?? [];
  const currentPage = Math.min(page, Math.max(0, Math.ceil(matches.length / pageSize) - 1));
  const offset = currentPage * pageSize;
  const rows = matches.slice(offset, offset + pageSize);
  const calibration = forecast?.calibration;
  const canCalibrate = Boolean(forecast?.calibration_scores.length);
  const showCalibrated = canCalibrate && estimate === "calibrated";
  const limitCovered = forecast?.rows.filter((row) => row.limit_down_probability != null).length ?? 0;

  return <PageStack>
    <PageHeader title="R01 · 个股下行风险预测"
      description="按信号后首个交易日的复权开盘价衡量持有风险，逐项展示波动、亏损概率、尾部收益和预测不确定性。"
      actionItems={[{ href: PREDICTION_RESEARCH_PATH, label: "返回研究决策中心", variant: "outline" }]} />
    {!accessToken || !user ? <LoginRequiredState>登录后查看已授权的个股风险结果。</LoginRequiredState> : <>
      <Card>
        <CardContent className="grid gap-4">
          <FieldGroup layout="filters">
            <SelectField label="预测周期" options={periods} value={horizon}
              onChange={(value) => { setHorizon(value); setPage(0); }} />
            <Field>
              <FieldLabel htmlFor={dateId}>预测截面</FieldLabel>
              <DatePicker id={dateId} aria-label="预测截面" value={day}
                onChange={(value) => { setDay(value); setPage(0); }} placeholder="最新已发布结果" />
            </Field>
            <SelectField label="大幅亏损阈值" options={thresholds} value={threshold}
              onChange={(value) => { setThreshold(value); setPage(0); }} />
            {day ? <Button variant="outline" className="self-end justify-self-start"
              onClick={() => { setDay(""); setPage(0); }}>查看最新截面</Button> : null}
          </FieldGroup>
          <ModelPublicationVersion data={query.data} version={version} selectVersion={selectVersion} />
          {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
            : query.isPending || query.data?.state === "pending"
              ? <LoadingState>正在读取已发布的个股风险报告</LoadingState>
              : forecast ? <>
                <FactGrid facts={[
                  { label: "预测日期", value: forecast.sample_date },
                  { label: "预测股票", value: number.format(forecast.rows.length) },
                  { label: "大幅亏损的期末阈值", value: pct(forecast.loss_threshold) },
                  { label: "训练开始日", value: forecast.training_start },
                  { label: "完整窗口 / 126 日对照 · 成熟截面", value: `${forecast.training_dates} / ${forecast.reference_training_dates}` },
                  { label: "完整窗口 / 126 日对照 · 训练配对", value: `${number.format(forecast.training_pairs)} / ${number.format(forecast.reference_training_pairs)}` },
                  { label: "最近训练标签结束日", value: forecast.training_label_end },
                ]} />
                {limitCovered === 0 ? <Alert><AlertDescription>
                  收盘跌停模型的限价标准样本或有效事件不足，相关预测留空。
                </AlertDescription></Alert> : null}
                {forecast.rows.every((row) => row.loss_probability == null) ? <Alert><AlertDescription>
                  当前阈值下的有效亏损事件不足，亏损概率留空。
                </AlertDescription></Alert> : null}
              </> : query.data?.state === "failed"
                ? <EmptyState title="个股风险报告未发布"
                  action={<Button variant="outline" onClick={() => void query.refetch()}>重新读取</Button>}>
                  {query.data.message}
                </EmptyState>
                : <EmptyState title="暂无个股风险预测">{query.data?.message}</EmptyState>}
        </CardContent>
      </Card>
      {forecast ? <>
        <Card>
          <CardHeader><CardTitle asChild><h2>个股风险明细</h2></CardTitle></CardHeader>
          <CardContent className="grid gap-4">
            <p className="text-sm text-muted-foreground">
              波动率为持有期累计实现波动率。最大不利变动为复权入场开盘价至持有期最低价的最大损失幅度。跌停按持有期内至少一次收盘触及官方跌停价定义。
            </p>
            <FieldGroup layout="filters">
              <Field>
                <FieldLabel htmlFor={searchId}>搜索股票代码</FieldLabel>
                <Input id={searchId} type="search" value={search} placeholder="如 600519"
                  onChange={(event) => { setSearch(event.target.value); setPage(0); }} />
              </Field>
              {canCalibrate ? <SelectField label="分位与概率口径" options={estimates}
                value={estimate} onChange={setEstimate} /> : null}
            </FieldGroup>
            {rows.length ? <>
              <WorkspaceBoardTable label="个股风险预测" rows={rows} rowKey={(row) => row.entity_id}
                resetKey={`${forecast.sample_date}:${forecast.horizon}:${currentPage}`}
                columns={[
                  { id: "code", label: "股票代码", render: (row) => row.entity_id },
                  { id: "vol", label: "实现波动率", numeric: true, render: (row) => pct(row.volatility) },
                  { id: "ewma", label: "EWMA 波动率", numeric: true, render: (row) => pct(row.volatility_ewma) },
                  { id: "loss", label: "大幅亏损概率", numeric: true, render: (row) => pct(showCalibrated ? row.loss_probability_calibrated : row.loss_probability) },
                  { id: "logistic", label: "Logistic 亏损概率", numeric: true, render: (row) => pct(row.loss_logistic) },
                  { id: "adverse", label: "最大不利变动", numeric: true, render: (row) => pct(row.maximum_adverse_excursion) },
                  { id: "p05", label: "收益 P05", numeric: true, render: (row) => pct(showCalibrated ? row.p05_calibrated : row.p05) },
                  { id: "p10", label: "收益 P10", numeric: true, render: (row) => pct(showCalibrated ? row.p10_calibrated : row.p10) },
                  { id: "limit", label: "收盘跌停概率", numeric: true, render: (row) => pct(showCalibrated ? row.limit_down_calibrated : row.limit_down_probability) },
                  { id: "interval", label: "校准收益区间（90%）", numeric: true, render: (row) => row.uncertainty_low == null
                    ? "—" : `${pct(row.uncertainty_low)} 至 ${pct(row.uncertainty_high)}` },
                ]} />
              <PagePagination label="个股风险预测" page={currentPage} hasNext={offset + pageSize < matches.length}
                description={`${number.format(offset + 1)}–${number.format(offset + rows.length)} / ${number.format(matches.length)} 只`}
                onPageChange={setPage} />
            </> : <EmptyState title="没有匹配的股票代码" />}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle asChild><h2>样本外风险验证</h2></CardTitle></CardHeader>
          <CardContent className="grid gap-4">
            {forecast.scores.length ? <>
              <FactGrid facts={[
                { label: "有效留出日期", value: forecast.validation_dates.join("、") },
                { label: "留出期前最近训练标签结束日", value: forecast.validation_training_label_end ?? "—" },
                { label: "跌停训练样本 / 事件", value: `${number.format(forecast.limit_training_pairs)} / ${number.format(forecast.limit_training_events)}` },
              ]} />
              <WorkspaceBoardTable label="前滚验证批次" rows={forecast.validation_folds}
                rowKey={(row) => row.validation_dates[0]}
                columns={[
                  { id: "held", label: "留出日期", render: (row) => row.validation_dates.join("、") },
                  { id: "begin", label: "训练开始日", render: (row) => row.training_start },
                  { id: "end", label: "最晚训练标签结束日", render: (row) => row.training_label_end },
                  { id: "training", label: "完整窗口 / 126 日对照 · 训练截面", numeric: true, render: (row) => `${row.training_dates} / ${row.reference_training_dates}` },
                  { id: "pairs", label: "完整窗口 / 126 日对照 · 训练配对", numeric: true, render: (row) => `${number.format(row.training_pairs)} / ${number.format(row.reference_training_pairs)}` },
                ]} />
              <RiskScores scores={forecast.scores} />
              <ModelMetricBars label="大幅亏损概率校准 · Brier 分数（越低越好）"
                format={(value) => decimal.format(value)}
                rows={forecast.calibration_scores.filter((row) =>
                  row.model === "loss_probability" || row.model === "loss_probability_calibrated"
                ).map((row) => ({ name: scoreVariant(row.model, true), value: row.score }))} />
              <p className="text-sm text-muted-foreground">各任务在共同股票和日期上比较，评价指标按日期等权。分位模型的实际发生率表示收益落在预测分位线下方的比例。</p>
            </> : <EmptyState title="暂无成熟的样本外截面" />}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle asChild><h2>预测误差与区间校准</h2></CardTitle></CardHeader>
          <CardContent className="grid gap-4">
            {calibration ? <FactGrid facts={[
              { label: "名义覆盖率", value: pct(calibration.nominal_coverage) },
              { label: "后段留出实际覆盖率", value: pct(calibration.observed_coverage) },
              { label: "误差 P05 至 P95", value: `${pct(calibration.error_p05)} 至 ${pct(calibration.error_p95)}` },
              { label: "校准期股票日期配对", value: number.format(calibration.residual_pairs) },
              { label: "后段留出股票日期配对", value: number.format(calibration.evaluation_pairs) },
              { label: "校准日期", value: calibration.dates.join("、") },
              { label: "后段留出日期", value: calibration.evaluation_dates.join("、") },
            ]} /> : <EmptyState title="暂无独立区间校准">
              该周期尚未形成彼此分离的早段校准与后段验证样本。
            </EmptyState>}
            {canCalibrate ? <>
              <p className="text-sm text-muted-foreground">用较早留出期校准概率和尾部，以下结果来自更晚的独立留出期。</p>
              <RiskScores scores={forecast.calibration_scores} calibration />
            </> : null}
          </CardContent>
        </Card>
      </> : null}
    </>}
  </PageStack>;
}
