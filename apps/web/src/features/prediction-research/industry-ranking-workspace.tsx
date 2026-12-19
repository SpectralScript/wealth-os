"use client";

import { ReportViews } from "./report-views";

import { ContentLayout } from "@/components/ui/content-layout";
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
import { fetchIndustryRanking } from "@/lib/api/prediction-research";
import { ModelPublicationVersion, useModelVersion } from "./model-publication-version";

const periods = { "5": "5 个交易日", "10": "10 个交易日", "20": "20 个交易日", "60": "60 个交易日" };
const costs = { "0": "0 基点", "10": "10 基点", "20": "20 基点", "50": "50 基点" };
const models = { ranker: "LightGBM Ranker", ridge: "G01 Ridge 超额收益", momentum: "20 日行业动量" };
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", signDisplay: "exceptZero", maximumFractionDigits: 2 });
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
export const INDUSTRY_RANKING_ANCHOR = "industry-ranking";

function delta(value: number | undefined) {
  return value == null ? "—" : <WorkspaceBoardDelta value={value}>{percent.format(value)}</WorkspaceBoardDelta>;
}

function metric(value: number | null) {
  return value == null ? "—" : decimal.format(value);
}

export function IndustryRankingWorkspace({ token, owner }: { token: string; owner: string }) {
  const dateId = useId();
  const [horizon, setHorizon] = useState("10");
  const [sampleDate, setSampleDate] = useState("");
  const [cost, setCost] = useState("10");
  const [model, setModel] = useState("ranker");
  const { version, selectVersion } = useModelVersion(horizon, sampleDate, cost);
  const query = useQuery({
    queryKey: ["industry-ranking", owner, horizon, sampleDate, cost, version],
    queryFn: ({ signal }) => fetchIndustryRanking(token, horizon, sampleDate, cost, signal, version),
    staleTime: 60_000,
    retry: false,
  });
  const report = query.data?.report;
  const forecast = report?.forecast;
  const ranking = forecast?.models.find((item) => item.model === model)
    ?? forecast?.models.find((item) => item.model === "ridge");
  const comparisons = report?.comparisons ?? [];
  const byPeriod = new Map(comparisons.map((period) => [
    period.horizon, new Map(period.rows.map((row) => [row.entity_id, row])),
  ]));
  const codes = new Set(comparisons.flatMap((period) => period.rows.map((row) => row.entity_id)));
  const ranked = new Map(ranking?.rows.map((row) => [row.entity_id, row]));
  const opportunityRows = [...new Set([...ranked.keys(), ...[...codes].sort()])];
  const directory = useQuery({
    queryKey: ["market-industry-directory", owner],
    queryFn: ({ signal }) => readMarketIndustryDirectory(token, signal),
    enabled: opportunityRows.length > 0,
    retry: false,
  });
  const market10 = comparisons.find((period) => period.horizon === 10)?.market_expected_return;
  const messages = [...(query.data?.input_messages ?? []), forecast?.ranker_message].filter(Boolean);

  return <Card id={INDUSTRY_RANKING_ANCHOR} className="scroll-mt-24">
    <CardHeading level={2} title="G02 · 行业横截面排序"
      description="按交易日对申万一级行业分组，比较独立排序、G01 收益排序和行业动量。" />
    <CardContent layout="grid">
      <FieldGroup layout="filters">
        <SelectField label="行业排序周期" options={periods} value={horizon} onChange={setHorizon} />
        <DatePickerField label="排序截面" id={dateId} aria-label="排序截面" value={sampleDate} onChange={setSampleDate} placeholder="最新已发布结果" />
        <SelectField label="模拟组合往返成本" options={costs} value={cost} onChange={setCost} />
        {sampleDate ? <Button variant="outline" className="self-end justify-self-start"
          onClick={() => setSampleDate("")}>查看最新排序</Button> : null}
      </FieldGroup>
          <ModelPublicationVersion data={query.data} version={version} selectVersion={selectVersion} />
      {query.isPending ? <LoadingState>正在读取行业排序研究</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
          : report ? <>
            <FactGrid facts={[
              { label: "预测日期", value: report.sample_date },
              { label: "排序行业数", value: ranking ? `${ranking.rows.length} / ${query.data.universe_count}` : "—" },
              { label: "完整训练截面", value: forecast?.ranker_training_dates ?? "—" },
              { label: "共同样本外截面", value: forecast?.validation_dates.length ?? "—" },
              { label: "共同模拟窗口", value: forecast?.simulation_dates.length ?? "—" },
              { label: "最近完整训练标签结束日", value: forecast?.ranker_last_label_end ?? "—" },
            ]} />
            {messages.length ? <Alert><AlertDescription>{messages.join(" ")}</AlertDescription></Alert> : null}
            {!forecast ? <EmptyState title="该周期暂无行业排序">{report.message}</EmptyState> : null}
            <ReportViews views={{
              "行业机会": <>
            <ContentLayout layout="grid" spacing="tight">
              <h3 className="text-sm font-semibold">多周期行业机会</h3>
              <p className="text-sm text-muted-foreground">
                各周期收益来自 G01 Ridge。10 日超额为行业绝对收益预测减去中证全指同期 EWMA 预测
                {market10 == null ? "。" : `（${percent.format(market10)}）。`}
              </p>
            </ContentLayout>
            {ranking && forecast ? <FieldGroup layout="filters">
              <SelectField label="机会表排序模型" value={ranking.model} onChange={setModel}
                options={forecast.models.map((item) => ({ value: item.model, label: models[item.model] }))} />
            </FieldGroup> : null}
            {opportunityRows.length ? <WorkspaceBoardTable label="多周期行业机会" pageSize={10} resetKey={ranking?.model} rows={opportunityRows} rowKey={(code) => code}
              columns={[
                { id: "industry", label: "申万一级行业", render: (code) => directory.data?.level_one?.[code] ?? code },
                { id: "rank", label: `${horizon} 日排名`, numeric: true, render: (code) => ranked.get(code)?.rank ?? "—" },
                ...(ranking ? [{
                  id: "score", label: "排序分值", numeric: true, render: (code: string) => {
                    const value = ranked.get(code)?.score;
                    return ranking.model === "ranker" ? metric(value ?? null) : delta(value);
                  },
                }] : []),
                ...comparisons.map(({ horizon: period }) => ({
                  id: String(period), label: `${period} 日预测`, numeric: true,
                  render: (code: string) => delta(byPeriod.get(period)?.get(code)?.absolute_return),
                })),
                { id: "excess", label: "10 日超额预测", numeric: true,
                  render: (code) => delta(byPeriod.get(10)?.get(code)?.relative_to_market_forecast) },
              ]} /> : <EmptyState title="暂无成熟的行业收益预测" />}
            {comparisons.filter((item) =>
              item.message && (item.horizon !== report.horizon || item.message !== report.message),
            ).map((item) => (
              <p className="text-sm text-muted-foreground" key={item.horizon}>{item.horizon} 日预测 · {item.message}</p>
            ))}
              </>,
              "样本外对照": forecast?.validation_dates.length ? <>
              <h3 className="text-sm font-semibold">共同截面样本外对照</h3>
              <WorkspaceBoardTable label="行业排序样本外对照" rows={forecast.scores} rowKey={(row) => row.model}
                columns={[
                  { id: "model", label: "模型", render: (row) => models[row.model] },
                  { id: "ic", label: "Rank IC", numeric: true, render: (row) => metric(row.rank_ic) },
                  { id: "ndcg3", label: "NDCG@3", numeric: true, render: (row) => metric(row.ndcg_3) },
                  { id: "ndcg5", label: "NDCG@5", numeric: true, render: (row) => metric(row.ndcg_5) },
                  { id: "ic_dates", label: "有效 Rank IC 截面", numeric: true, render: (row) => row.rank_ic_dates },
                  { id: "ndcg_dates", label: "有效 NDCG 截面", numeric: true, render: (row) => row.ndcg_dates },
                ]} />
            </> : forecast ? <EmptyState title="暂无成熟的共同样本外截面" /> : null,
              "模拟组合": forecast?.portfolios.length ? <>
              <ContentLayout layout="grid" spacing="tight">
                <h3 className="text-sm font-semibold">Top 1 / 3 / 5 行业模拟组合</h3>
                <p className="text-sm text-muted-foreground">预测后的下一交易日收盘等权建仓，持有 {horizon} 个交易日。各轮扣除 {cost} 基点往返成本。</p>
              </ContentLayout>
              <WorkspaceBoardTable label="行业排序模拟组合" rows={forecast.portfolios} rowKey={(row) => `${row.model}:${row.top_k}`}
                columns={[
                  { id: "model", label: "模型", render: (row) => models[row.model] },
                  { id: "size", label: "持有行业数", numeric: true, render: (row) => row.top_k },
                  { id: "rounds", label: "模拟轮数", numeric: true, render: (row) => row.rounds },
                  { id: "gross", label: "平均毛收益", numeric: true, render: (row) => delta(row.mean_gross_return) },
                  { id: "net", label: "平均净收益", numeric: true, render: (row) => delta(row.mean_net_return) },
                  { id: "excess", label: "平均净超额", numeric: true, render: (row) => delta(row.mean_net_excess) },
                  { id: "cumulative", label: "累计净收益", numeric: true, render: (row) => delta(row.cumulative_net_return) },
                ]} />
            </> : forecast ? <EmptyState title="暂无已结束的模拟组合窗口" /> : null,
            }} />
          </> : <EmptyState title="暂无行业排序标准样本">{query.data.message}</EmptyState>}
    </CardContent>
  </Card>;
}
