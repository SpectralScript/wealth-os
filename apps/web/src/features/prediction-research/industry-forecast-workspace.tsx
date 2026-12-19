"use client";

import { ReportViews } from "./report-views";

import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";

import { WorkspaceBoardDelta, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { readMarketIndustryDirectory } from "@/features/market/market-monitor-client";
import { fetchIndustryForecast } from "@/lib/api/prediction-research";
import { IndustryCostCalibration } from "./industry-cost-calibration";
import { IndustryExecutionStudy } from "./industry-execution-study";
import { IndustryWalkForward, industryModelLabels as models } from "./industry-walk-forward";
import { ModelMetricBars } from "./model-metric-bars";
import { ModelPublicationVersion, useModelVersion } from "./model-publication-version";

const periods = [
  { value: "1", label: "1 个交易日" }, { value: "5", label: "5 个交易日" },
  { value: "20", label: "20 个交易日" }, { value: "60", label: "60 个交易日" },
  { value: "10", label: "10 个交易日 · 历史" },
];
const formatReturn = new Intl.NumberFormat("zh-CN", {
  style: "percent", signDisplay: "exceptZero", maximumFractionDigits: 2,
});
const formatRatio = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const formatIc = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const targets = { absolute: "绝对收益", excess: "相对中证全指超额收益" };
export const INDUSTRY_FORECAST_ANCHOR = "industry-forecast";

export function IndustryForecastWorkspace({ token, owner }: { token: string; owner: string }) {
  const dateId = useId();
  const [horizon, setHorizon] = useState("20");
  const [sampleDate, setSampleDate] = useState("");
  const [model, setModel] = useState("");
  const [ranking, setRanking] = useState("excess");
  const [showFeatures, setShowFeatures] = useState(false);
  const { version, selectVersion } = useModelVersion(horizon, sampleDate);
  const query = useQuery({
    queryKey: ["industry-forecast", owner, horizon, sampleDate, version],
    queryFn: ({ signal }) => fetchIndustryForecast(token, horizon, sampleDate, signal, version),
    staleTime: 60_000,
    retry: false,
  });
  const result = query.data?.forecast;
  const messages = [...(query.data?.input_messages ?? []), result?.lightgbm_message].filter(Boolean);
  const selected = result?.models.find((item) => item.model === model) ?? result?.models[0];
  const training = query.data?.walk_forward?.training.find((item) => item.model === selected?.model);
  const executionSections = query.data?.execution_study?.amplitude.find(
    (row) => row.model === selected?.model && row.period === "overall" && row.target === "absolute",
  )?.sections;
  const assessmentSections = query.data?.walk_forward?.scores.find(
    (row) => row.horizon === Number(horizon) && row.model === selected?.model
      && row.period === "overall" && row.target === "absolute",
  )?.sections;
  const standalone = selected?.model === "market_only" || selected?.model === "historical_median";
  const features = standalone ? [] : training?.features ?? result?.features ?? [];
  const rows = selected ? [...selected.rows].sort((a, b) =>
    ranking === "absolute" ? a.rank - b.rank : a.excess_rank - b.excess_rank) : [];
  const directory = useQuery({
    queryKey: ["market-industry-directory", owner],
    queryFn: ({ signal }) => readMarketIndustryDirectory(token, signal),
    enabled: Boolean(result),
    retry: false,
  });
  return <Card id={INDUSTRY_FORECAST_ANCHOR} className="scroll-mt-24">
    <CardHeading level={2} title="G01 · 申万一级行业收益与排序"
      description="共享行业面板同时估计绝对收益和相对中证全指的超额收益。" />
    <CardContent layout="grid">
      <FieldGroup layout="filters">
        <SelectField label="行业预测周期" options={periods} value={horizon} onChange={setHorizon} />
        <DatePickerField label="预测截面" id={dateId} aria-label="预测截面" value={sampleDate} onChange={setSampleDate}
          placeholder="最新已发布结果" />
        {sampleDate ? <Button variant="outline" className="self-end justify-self-start"
          onClick={() => setSampleDate("")}>查看最新截面</Button> : null}
      </FieldGroup>
          <ModelPublicationVersion data={query.data} version={version} selectVersion={selectVersion} />
      {query.isPending ? <LoadingState>正在读取行业预测</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
          : result ? <>
            <ReportViews views={{
              "行业排名": <>
                <FactGrid facts={[
                  { label: "预测日期", value: result.sample_date },
                  { label: "行业覆盖", value: `${rows.length} / ${query.data.universe_count}` },
                  { label: "超额收益基准", value: `中证全指 · ${query.data.benchmark}` },
                  { label: "训练日期及样本数", value: standalone && !training ? "见基准口径"
                    : `${training?.training_dates ?? result.training_dates} 日 · ${training?.training_rows ?? result.training_rows} 条` },
                  { label: "最近训练标签结束日", value: standalone && !training ? "—" : training?.last_label_end ?? result.last_label_end },
                  { label: "样本外截面", value: executionSections ?? assessmentSections ?? result.validation_dates.length },
                ]} />
                {messages.length ? <Alert>
                  <AlertDescription>{messages.join(" ")}</AlertDescription>
                </Alert> : null}
                <FieldGroup layout="filters">
                  <SelectField label="行业预测模型" value={selected?.model ?? "ridge"} onChange={setModel}
                    options={result.models.map((item) => ({ value: item.model, label: models[item.model] }))} />
                  <SelectField label="行业排序口径" value={ranking} onChange={setRanking} options={targets} />
                </FieldGroup>
                <WorkspaceBoardTable label="行业收益与横截面排名" pageSize={10} resetKey={horizon} rows={rows} rowKey={(row) => row.entity_id}
                  columns={[
                    { id: "name", label: "申万一级行业", render: (row) => {
                      const name = directory.data?.level_one?.[row.entity_id];
                      return name ? `${name} · ${row.entity_id}` : row.entity_id;
                    } },
                    { id: "excess_rank", label: "超额收益排名", numeric: true, render: (row) => row.excess_rank },
                    { id: "absolute_rank", label: "绝对收益排名", numeric: true, render: (row) => row.rank },
                    { id: "absolute", label: "预期绝对收益", numeric: true, render: (row) => (
                      <WorkspaceBoardDelta value={row.expected_return}>{formatReturn.format(row.expected_return)}</WorkspaceBoardDelta>
                    ) },
                    { id: "excess", label: "预期超额收益", numeric: true, render: (row) => (
                      <WorkspaceBoardDelta value={row.expected_excess_return}>
                        {formatReturn.format(row.expected_excess_return)}
                      </WorkspaceBoardDelta>
                    ) },
                  ]} />
              </>,
              "样本外对照与特征": <>
                {!query.data.walk_forward ? <>
                <ModelMetricBars label="行业超额收益 Rank IC" format={(value) => value.toFixed(3)}
                  rows={result.scores.filter((row) => row.target === "excess")
                    .map((row) => ({ name: models[row.model], value: row.rank_ic }))} />
                {result.scores.length ? <WorkspaceBoardTable label="行业收益模型样本外对照" rows={result.scores}
                  rowKey={(row) => `${row.model}:${row.target}`} columns={[
                    { id: "target", label: "预测目标", render: (row) => targets[row.target] },
                    { id: "model", label: "模型", render: (row) => models[row.model] },
                    { id: "mae", label: "MAE", numeric: true, render: (row) => formatRatio.format(row.mae) },
                    { id: "rmse", label: "RMSE", numeric: true, render: (row) => formatRatio.format(row.rmse) },
                    { id: "rank_ic", label: "Rank IC", numeric: true, render: (row) => (
                      row.rank_ic == null ? "—" : formatIc.format(row.rank_ic)
                    ) },
                    { id: "sample", label: "行业日期配对数", numeric: true, render: (row) => row.samples },
                    { id: "dates", label: "有效 Rank IC 截面", numeric: true, render: (row) => row.rank_ic_sections },
                  ]} /> : <EmptyState title="暂无已成熟的行业验证窗口">当前历史仅满足最新一期预测的训练要求。</EmptyState>}
                </> : null}
                {features.length > 0 ? <Button variant="outline" className="justify-self-start" aria-expanded={showFeatures}
                  onClick={() => setShowFeatures(!showFeatures)}>{showFeatures ? "收起行业特征覆盖" : "查看行业特征覆盖"}</Button> : null}
                {showFeatures && features.length > 0 ? <WorkspaceBoardTable label="行业预测特征覆盖" rows={features} rowKey={(row) => row.name}
                  columns={[
                    { id: "feature", label: "特征", render: (row) => row.label },
                    { id: "coverage", label: "训练覆盖率", numeric: true, render: (row) => formatRatio.format(row.coverage) },
                    { id: "today", label: "当日有值行业数", numeric: true, render: (row) => row.scored_today },
                    { id: "used", label: "入模", render: (row) => row.used ? "已采用" : "未采用" },
                  ]} /> : null}
              </>,
              "成本校准": query.data.calibration_study ? <IndustryCostCalibration key={horizon}
              study={query.data.calibration_study} names={directory.data?.level_one} /> : null,
              "交易执行": query.data.execution_study ? <IndustryExecutionStudy study={query.data.execution_study} names={directory.data?.level_one} /> : null,
              "滚动验证": query.data.walk_forward ? <IndustryWalkForward study={query.data.walk_forward} /> : null,
            }} />
          </> : <EmptyState title="暂无行业预测">{query.data.message}</EmptyState>}
    </CardContent>
  </Card>;
}
