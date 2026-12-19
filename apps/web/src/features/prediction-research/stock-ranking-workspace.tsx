"use client";

import { ReportViews } from "./report-views";

import { useStockLabel } from "@/features/market/stock-label";
import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";

import { WorkspacePage } from "@/components/layout/workspace-page";
import { WorkspaceBoardDelta, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { InputField } from "@/components/ui/input-field";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { useListPagination } from "@/components/ui/data-table";
import { TablePagination } from "@/components/ui/table-pagination";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { StockList } from "@/features/market/stock-list";
import { useSession } from "@/features/auth/session-context";
import { readMarketIndustryDirectory } from "@/features/market/market-monitor-client";
import { fetchIndustryStockRanking, fetchModelPublications, fetchStockRanking, PREDICTION_RESEARCH_PATH } from "@/lib/api/prediction-research";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { ModelMetricBars } from "./model-metric-bars";
import { ModelPublicationVersion, useModelVersion } from "./model-publication-version";

import { StockSelectionDiagnostics } from "./stock-selection-diagnostics";
import { StockSelectionForward } from "./stock-selection-forward";
import { StockSelectionAblation } from "./stock-selection-ablation";
import { StockSelectionOptimization } from "./stock-selection-optimization";

const periods = { "5": "5 个交易日", "20": "20 个交易日", "60": "60 个交易日" };
const models = {
  momentum: "20 日动量基准", regressor: "LightGBM 回归", ranker: "LightGBM 排序",
};
const number = new Intl.NumberFormat("zh-CN");
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", signDisplay: "exceptZero", maximumFractionDigits: 2 });
const coverage = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const phases = { test: "独立测试", validation: "验证与选参" };
const selectionModels = ["momentum", "regressor", "ranker"] as const;

function StudyDetails({
  study, phase,
}: { study: OpenApiSchemas["StockSelectionStudyRead"]; phase: keyof typeof phases }) {
  const [visible, setVisible] = useState(false);
  return <>
    <Button variant="outline" className="justify-self-start" aria-expanded={visible}
      onClick={() => setVisible(!visible)}>{visible ? "收起参数与重训记录" : "查看参数与重训记录"}</Button>
    {visible ? <>
      {phase === "validation" && study.validation_windows?.length ? <WorkspaceBoardTable
        label="验证时段" rows={study.validation_windows} rowKey={(row) => row.first_date}
        columns={[
          { id: "dates", label: "验证形成日", render: (row) => `${row.first_date} 至 ${row.last_date}` },
          { id: "end", label: "最近标签结束日", render: (row) => row.last_label_end },
          { id: "sessions", label: "交易日", numeric: true, render: (row) => number.format(row.dates) },
          ...selectionModels.map((model) => ({
            id: model, label: `${models[model]} Rank IC`, numeric: true,
            render: (row: OpenApiSchemas["StockSelectionWindowRead"]) => {
              const value = row.scores.find((score) => score.model === model)?.rank_ic;
              return value == null ? "—" : decimal.format(value);
            },
          })),
        ]} /> : null}
      <WorkspaceBoardTable label="验证选定的模型参数" rows={study.selected} rowKey={(row) => row.model}
        columns={[
          { id: "model", label: "模型", render: (row) => models[row.model] },
          { id: "cadence", label: "重训频率", render: (row) => row.months === 1 ? "月度" : "季度" },
          { id: "depth", label: "最大深度", numeric: true, render: (row) => row.depth },
          { id: "leaves", label: "最大叶节点数", numeric: true, render: (row) => row.leaves },
          { id: "leaf", label: "叶节点最少样本", numeric: true, render: (row) => number.format(row.min_leaf) },
          { id: "l2", label: "L2 强度", numeric: true, render: (row) => row.l2 },
        ]} />
      <WorkspaceBoardTable label={`${phases[phase]}重训记录`} rows={study[phase].refits}
        rowKey={(row) => `${row.model}:${row.first_prediction}`}
        columns={[
          { id: "model", label: "模型", render: (row) => models[row.model] },
          { id: "fit", label: "训练日期", render: (row) => `${row.first_training} 至 ${row.last_training}` },
          { id: "mature", label: "最近训练标签结束日", render: (row) => row.last_label_end },
          { id: "score", label: "预测日期", render: (row) => `${row.first_prediction} 至 ${row.last_prediction}` },
          { id: "rows", label: "训练配对", numeric: true, render: (row) => number.format(row.training_rows) },
          { id: "features", label: "入模特征", numeric: true, render: (row) => row.features },
        ]} />
      {phase === "validation" ? <WorkspaceBoardTable label="验证候选配置" rows={study.trials}
        rowKey={({ candidate: c }) => `${c.model}:${c.months}:${c.depth}:${c.l2}`}
        columns={[
          { id: "model", label: "模型", render: ({ candidate: c }) => models[c.model] },
          { id: "cadence", label: "重训频率", render: ({ candidate: c }) => c.months === 1 ? "月度" : "季度" },
          { id: "settings", label: "深度 / 叶节点 / 叶样本 / L2", render: ({ candidate: c }) =>
            `${c.depth} / ${c.leaves} / ${number.format(c.min_leaf)} / ${c.l2}` },
          { id: "screening", label: "初筛 Rank IC", numeric: true,
            render: (row) => row.screening_rank_ic == null ? "—" : decimal.format(row.screening_rank_ic) },
          { id: "validation", label: "全量验证 Rank IC", numeric: true,
            render: (row) => row.validation_rank_ic == null ? "—" : decimal.format(row.validation_rank_ic) },
        ]} /> : null}
    </> : null}
  </>;
}

function excess(value: number | null) {
  return value == null ? "—" : <WorkspaceBoardDelta value={value}>{percent.format(value)}</WorkspaceBoardDelta>;
}

const historyModes = { observed: "归档时点", restated: "来源历史区间（回顾）" };
const industryFilterAll = { value: "all", label: "全部一级行业" };

export function StockRankingWorkspace({ industry = false }: { industry?: boolean }) {
  const stockLabel = useStockLabel();
  const { accessToken, user } = useSession();
  const dateId = useId();
  const searchId = useId();
  const [horizon, setHorizon] = useState("20");
  const [sampleDate, setSampleDate] = useState("");
  const [model, setModel] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [showFeatures, setShowFeatures] = useState(false);
  const [phase, setPhase] = useState<keyof typeof phases>("test");
  const [pickedHistory, setHistory] = useState<string | null>(null);
  const [sector, setSector] = useState("all");
  const inventory = useQuery({
    queryKey: ["model-publications", user?.id],
    queryFn: ({ signal }) => fetchModelPublications(accessToken!, signal),
    enabled: Boolean(industry && accessToken && user),
    retry: false,
  });
  const published = inventory.data?.filter((item) => item.task === "S02" && item.horizon === Number(horizon));
  const history = pickedHistory ?? (published?.length && !published.some((item) => item.variant === "observed")
    ? "restated" : "observed");
  const mode = industry ? history : "market";
  const title = industry ? "行业内选股" : "全市场选股";
  const retrospective = industry && history === "restated";
  const { version, selectVersion } = useModelVersion(mode, horizon, sampleDate);
  const query = useQuery({
    queryKey: ["stock-ranking", user?.id ?? "", mode, horizon, sampleDate, version],
    queryFn: ({ signal }) => industry
      ? fetchIndustryStockRanking(accessToken!, horizon, sampleDate, history, signal, version)
      : fetchStockRanking(accessToken!, horizon, sampleDate, signal, version),
    enabled: Boolean(accessToken && user && (!industry || !inventory.isPending)),
    retry: false,
    staleTime: 60_000,
  });
  const forecast = query.data?.forecast;
  const study = query.data?.study;
  const metrics = study?.[phase].scores ?? forecast?.scores ?? [];
  const chosenModel = model ?? study?.primary_model ?? "ranker";
  const selected = forecast?.models.find((item) => item.model === chosenModel) ?? forecast?.models[0];
  const directory = useQuery({
    queryKey: ["market-industry-directory", user?.id ?? ""],
    queryFn: ({ signal }) => readMarketIndustryDirectory(accessToken!, signal),
    enabled: Boolean(industry && forecast && accessToken && user),
    retry: false,
  });
  const sectors = Array.from(new Set(selected?.rows.flatMap((row) =>
    row.industry_code ? [row.industry_code] : [],
  ))).sort();
  const sectorFilter = sectors.includes(sector) ? sector : "all";
  const sectorName = (code: string) => directory.data?.level_one?.[code] ?? code;
  const searchText = search.trim().toUpperCase();
  const matched = selected?.rows.filter((row) => stockLabel(row.entity_id).toUpperCase().includes(searchText)
    && (sectorFilter === "all" || row.industry_code === sectorFilter)) ?? [];
  const { page: currentPage, pageSize, setPage, props: pagination } = useListPagination(matched.length, 25);
  const rows = matched.slice(currentPage * pageSize, (currentPage + 1) * pageSize);
  const messages = [...(query.data?.input_messages ?? []), forecast?.model_message].filter(Boolean);

  return <WorkspacePage title={`${industry ? "S02" : "S01"} · ${title}`}
    description={industry ? "预测股票相对形成日所属申万一级行业的同期超额收益。"
      : "预测股票未来复权收益减去同期中证全指价格收益的差值。"}
    actionItems={[{ href: PREDICTION_RESEARCH_PATH, label: "返回预测研究", variant: "outline" }]}
  >
    {!accessToken || !user ? <LoginRequiredState>登录后查看已授权的选股研究。</LoginRequiredState> : <>
      <Card>
        <CardContent layout="grid">
          <FieldGroup layout="filters">
            <SelectField label="预测周期" options={periods} value={horizon} onChange={(value) => {
              setHorizon(value);
              setPage(0);
            }} />
            <DatePickerField label="预测截面" id={dateId} aria-label="预测截面" value={sampleDate} onChange={(value) => {
              setSampleDate(value);
              setPage(0);
            }} placeholder="最新已发布结果" />
            {industry ? <SelectField label="行业归属口径"
              description="来源历史区间仅用于回顾研究。"
              options={historyModes} value={history}
              onChange={(value) => { setHistory(value); setPage(0); }} /> : null}
            {sampleDate ? <Button variant="outline" className="self-end justify-self-start"
              onClick={() => { setSampleDate(""); setPage(0); }}>查看最新截面</Button> : null}
          </FieldGroup>
          <ModelPublicationVersion data={query.data} version={version} selectVersion={selectVersion} />
          {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
            : query.isPending || query.data?.state === "pending"
              ? <LoadingState>正在读取已发布的选股报告</LoadingState>
              : forecast ? <>
                <FactGrid facts={[
                  { label: "预测日期", value: forecast.sample_date },
                  { label: "评分股票 / 当日入池", value: `${number.format(selected?.rows.length ?? 0)} / ${number.format(forecast.eligible_today)}` },
                  ...(industry ? [{ label: "有排名的一级行业", value: sectors.length }] : []),
                  { label: "成熟训练截面", value: number.format(forecast.training_dates) },
                  ...(industry ? [{
                    label: "训练日期行业组", value: number.format(forecast.training_groups ?? 0),
                  }] : []),
                  { label: "训练股票日期配对", value: number.format(forecast.training_rows) },
                  { label: "最近训练标签结束日", value: forecast.last_training_label_end },
                  ...(study ? [
                    { label: "标准样本范围", value: `${study.history_start} 至 ${study.history_end}` },
                    { label: "历史股票 / 交易日", value: `${number.format(study.securities)} / ${number.format(study.sessions)}` },
                    { label: "入模 / 候选特征", value: `${forecast.features.filter((item) => item.used).length} / ${study.candidate_features}` },
                  ] : []),
                  { label: study ? "独立测试截面" : retrospective ? "回顾留出日期" : "共同样本外截面", value: number.format(forecast.validation_dates.length) },
                ]} />
                {messages.length ? <Alert><AlertDescription>{messages.join(" ")}</AlertDescription></Alert> : null}
              </> : query.data?.state === "failed"
                ? <EmptyState title={`${title}报告未发布`}
                  action={<Button variant="outline" onClick={() => void query.refetch()}>重新读取</Button>}>
                  {query.data.message}
                </EmptyState>
                : <EmptyState title={`暂无${title}结果`}>{query.data?.message}</EmptyState>}
        </CardContent>
      </Card>
      <ReportViews standalone views={{
        "股票排名": forecast && selected ? (
          <Card>
            <CardHeading level={2} title={industry ? "申万一级行业内排名" : "股票横截面排名"} />
            <CardContent layout="grid">
              <FieldGroup layout="filters">
                <SelectField label="排序模型" value={selected.model}
                  options={forecast.models.map((item) => ({ value: item.model, label: models[item.model] }))}
                  onChange={(value) => { setModel(value); setPage(0); }} />
                {industry ? <SelectField label="一级行业" value={sectorFilter}
                  options={[industryFilterAll, ...sectors.map((code) => ({ value: code, label: sectorName(code) }))]}
                  onChange={(value) => { setSector(value); setPage(0); }} /> : null}
                <InputField label="搜索股票名称或代码" id={searchId} type="search" value={search} placeholder="输入名称或代码"
                  onChange={(event) => { setSearch(event.target.value); setPage(0); }} />
              </FieldGroup>
              {rows.length ? <>
                <StockList scope={industry ? "forecast-industry" : "forecast-ranking"} fixedIds={["code"]} label={industry ? "行业内股票排名" : "全市场股票排名"} rows={rows} rowKey={(row) => row.entity_id}
                  resetKey={`${currentPage}:${selected.model}:${forecast.sample_date}`}
                  columns={[
                    { id: "rank", label: industry ? "行业内名次" : "全市场名次", numeric: true, render: (row) => row.rank },
                    { id: "code", label: "股票", render: (row) => stockLabel(row.entity_id) },
                    ...(industry ? [{
                      id: "industry", label: "一级行业",
                      render: (row: (typeof rows)[number]) => sectorName(row.industry_code ?? "—"),
                    }] : []),
                    { id: "score", label: selected.model === "regressor" ? (industry ? "预期行业超额" : "预期超额收益")
                      : selected.model === "ranker" ? "排序分值" : "过去 20 日收益",
                      numeric: true, render: (row) => selected.model === "ranker" ? decimal.format(row.score) : excess(row.score) },
                  ]} />
                <TablePagination label="股票排名" {...pagination} />
              </> : <EmptyState title="没有匹配的股票" />}
            </CardContent>
          </Card>
        ) : null,
        "样本外对照": forecast && selected ? (
          <Card>
            <CardHeading level={2} title={study ? "滚动训练与样本外对照" : retrospective ? "历史区间回顾对照" : "共同截面样本外对照"} />
            <CardContent layout="grid">
              {study ? <>
                <FieldGroup layout="filters">
                  <SelectField label="评估阶段" options={phases} value={phase}
                    onChange={(value) => setPhase(value === "validation" ? "validation" : "test")} />
                </FieldGroup>
                <FactGrid facts={[
                  { label: `${phases[phase]}形成日`, value: `${study[phase].first_date} 至 ${study[phase].last_date}` },
                  { label: "滚动训练窗", value: `${study.initial_training_years} 年` },
                  ...(phase === "validation" && study.validation_windows?.length ? [
                    { label: "验证时段", value: `${study.validation_windows.length} 个` },
                  ] : []),
                  { label: "配置搜索数", value: study.trials.length },
                  { label: "验证选定模型", value: models[study.primary_model] },
                ]} />
              </> : null}
              {metrics.length ? <>
                <p className="text-sm text-muted-foreground">{study
                  ? "验证按 Rank IC 选参。逐日比较采用共同成熟样本，远期收益日期可能重叠。"
                  : `留出期从 ${forecast.validation_fit_date} 开始。`}分组收益使用等权超额，未扣交易成本。</p>
                <div className="grid gap-4 lg:grid-cols-2">
                  <ModelMetricBars label="Rank IC 对比" format={(value) => decimal.format(value)}
                    rows={metrics.map((row) => ({ name: models[row.model], value: row.rank_ic }))} />
                  <ModelMetricBars label="前 20% 平均超额收益" format={(value) => percent.format(value)}
                    rows={metrics.map((row) => ({ name: models[row.model], value: row.top_quintile_excess }))} />
                </div>
                <WorkspaceBoardTable label={study ? `${phases[phase]}指标` : retrospective ? "历史区间回顾指标" : `${title}样本外指标`} rows={metrics} rowKey={(row) => row.model}
                  columns={[
                    { id: "model", label: "模型", render: (row) => models[row.model] },
                    { id: "ic", label: "Rank IC", numeric: true, render: (row) => row.rank_ic == null ? "—" : decimal.format(row.rank_ic) },
                    { id: "top", label: "前 20% 平均超额", numeric: true, render: (row) => excess(row.top_quintile_excess) },
                    { id: "bottom", label: "后 20% 平均超额", numeric: true, render: (row) => excess(row.bottom_quintile_excess) },
                    { id: "dates", label: "有效 Rank IC 截面", numeric: true, render: (row) => number.format(row.valid_dates) },
                    ...(industry ? [{
                      id: "groups", label: "有效日期行业组", numeric: true,
                      render: (row: (typeof forecast.scores)[number]) => number.format(row.valid_groups ?? 0),
                    }] : []),
                    { id: "pairs", label: "有效配对", numeric: true, render: (row) => number.format(row.pairs) },
                  ]} />
              </> : <EmptyState title="暂无成熟的留出验证截面">当前数据可训练最新预测，留出期仍缺可用样本。</EmptyState>}
              {phase === "test" && study?.test_diagnostics
                ? <StockSelectionDiagnostics report={study.test_diagnostics} models={models} /> : null}
              {study ? <StudyDetails study={study} phase={phase} /> : null}
              <Button variant="outline" className="justify-self-start" aria-expanded={showFeatures}
                onClick={() => setShowFeatures(!showFeatures)}>{showFeatures ? "收起因子覆盖" : "查看因子覆盖"}</Button>
              {showFeatures ? <WorkspaceBoardTable label={`${title}因子覆盖`} rows={forecast.features} rowKey={(row) => row.name}
                columns={[
                  { id: "factor", label: "标准因子", render: (row) => row.label },
                  { id: "train", label: "训练覆盖率", numeric: true, render: (row) => coverage.format(row.training_coverage) },
                  { id: "today", label: "当日有值", numeric: true, render: (row) => number.format(row.scored_today) },
                  { id: "used", label: "入模", render: (row) => row.used ? "已采用" : "未采用" },
                ]} /> : null}
            </CardContent>
          </Card>
        ) : null,
        "模型优化": !industry && query.data?.optimization ? <StockSelectionOptimization report={query.data.optimization} /> : null,
        "因子消融": !industry && query.data?.round_one ? <StockSelectionAblation report={query.data.round_one} /> : null,
        "前向跟踪": !industry && query.data?.forward ? <StockSelectionForward forward={query.data.forward} /> : null,
      }} />
    </>}
  </WorkspacePage>;
}
