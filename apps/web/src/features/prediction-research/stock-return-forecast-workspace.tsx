"use client";

import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { WorkspaceBoardDelta, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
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
import { readMarketIndustryDirectory } from "@/features/market/market-monitor-client";
import { fetchModelPublications, fetchStockReturns, PREDICTION_RESEARCH_PATH, type StockReturnComparison } from "@/lib/api/prediction-research";
import { ModelPublicationVersion, useModelVersion } from "./model-publication-version";

const periods = { "1": "1 个交易日", "5": "5 个交易日", "20": "20 个交易日", "60": "60 个交易日" };
const historyModes = { observed: "归档时点", restated: "来源历史区间（回顾）" };
const modelNames = { direct: "直接回归", hierarchical: "三级合成", zero: "零收益基准" };
const number = new Intl.NumberFormat("zh-CN");
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const signed = new Intl.NumberFormat("zh-CN", {
  style: "percent", signDisplay: "exceptZero", maximumFractionDigits: 2,
});
const pageSize = 25;

function ReturnValue({ value }: { value: number | null }) {
  return value == null ? "—" : <WorkspaceBoardDelta value={value}>{signed.format(value)}</WorkspaceBoardDelta>;
}

function ReturnComparison({ title, report, empty }: {
  title: string;
  report: StockReturnComparison | null;
  empty: string;
}) {
  return <Card>
    <CardHeader><CardTitle asChild><h2>{title}</h2></CardTitle></CardHeader>
    <CardContent className="grid gap-4">
      {report ? <>
        <FactGrid facts={[
          { label: "留出期训练锚点", value: report.training_cutoff },
          { label: "最近训练标签结束日", value: report.latest_training_label_end },
          { label: "有效留出截面", value: report.dates.join("、") },
        ]} />
        <WorkspaceBoardTable label={title} rows={report.scores} rowKey={(row) => row.model}
          columns={[
            { id: "model", label: "候选模型", render: (row) => modelNames[row.model] },
            { id: "mae", label: "平均绝对误差（MAE）", numeric: true, render: (row) => percent.format(row.mae) },
            { id: "rmse", label: "均方根误差（RMSE）", numeric: true, render: (row) => percent.format(row.rmse) },
            { id: "direction", label: "收益方向命中率", numeric: true, render: (row) => row.model === "zero" ? "—" : percent.format(row.direction_accuracy) },
            { id: "bias", label: "平均预测偏差", numeric: true, render: (row) => signed.format(row.mean_error) },
            { id: "pairs", label: "有效股票日期配对", numeric: true, render: (row) => number.format(row.pairs) },
          ]} />
      </> : <EmptyState title={empty} />}
    </CardContent>
  </Card>;
}

export function StockReturnForecastWorkspace() {
  const { accessToken, user } = useSession();
  const dateId = useId();
  const searchId = useId();
  const [horizon, setHorizon] = useState("20");
  const [sampleDate, setSampleDate] = useState("");
  const [pickedHistory, setHistory] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const inventory = useQuery({
    queryKey: ["model-publications", user?.id],
    queryFn: ({ signal }) => fetchModelPublications(accessToken!, signal),
    enabled: Boolean(accessToken && user),
    retry: false,
  });
  const published = inventory.data?.filter((item) => item.task === "S03" && item.horizon === Number(horizon));
  const history = pickedHistory ?? (published?.length && !published.some((item) => item.variant === "observed")
    ? "restated" : "observed");
  const retrospective = history === "restated";
  const { version, selectVersion } = useModelVersion(horizon, sampleDate, history);
  const query = useQuery({
    queryKey: ["stock-return-forecast", user?.id, horizon, sampleDate, history, version],
    queryFn: ({ signal }) => fetchStockReturns(accessToken!, horizon, sampleDate, history, signal, version),
    enabled: Boolean(accessToken && user && !inventory.isPending),
    retry: false,
    staleTime: 60_000,
  });
  const forecast = query.data?.forecast;
  const directory = useQuery({
    queryKey: ["market-industry-directory", user?.id ?? ""],
    queryFn: ({ signal }) => readMarketIndustryDirectory(accessToken!, signal),
    enabled: Boolean(accessToken && user && forecast?.hierarchy_training_rows),
    retry: false,
  });
  const hierarchyCount = forecast?.rows.filter((row) => row.hierarchical != null).length ?? 0;
  const code = search.trim().toUpperCase();
  const matches = (code ? forecast?.rows.filter((row) => row.entity_id.includes(code)) : forecast?.rows) ?? [];
  const currentPage = Math.min(page, Math.max(0, Math.ceil(matches.length / pageSize) - 1));
  const offset = currentPage * pageSize;
  const rows = matches.slice(offset, offset + pageSize);

  return <PageStack>
    <PageHeader title="S03 · 个股绝对收益预测"
      description="预测股票未来收盘到收盘的复权收益，比较直接回归与市场、行业、个股三级合成。"
      actionItems={[{ href: PREDICTION_RESEARCH_PATH, label: "返回研究决策中心", variant: "outline" }]} />
    {!accessToken || !user ? <LoginRequiredState>登录后查看已授权的个股收益研究。</LoginRequiredState> : <>
      <Card>
        <CardContent className="grid gap-4">
          <FieldGroup layout="filters">
            <SelectField label="预测周期" options={periods} value={horizon}
              onChange={(value) => { setHorizon(value); setPage(0); }} />
            <Field>
              <FieldLabel htmlFor={dateId}>预测截面</FieldLabel>
              <DatePicker id={dateId} aria-label="预测截面" value={sampleDate}
                onChange={(value) => { setSampleDate(value); setPage(0); }} placeholder="最新已发布结果" />
            </Field>
            <SelectField label="行业归属口径" options={historyModes} value={history}
              onChange={(value) => { setHistory(value); setPage(0); }} />
            {sampleDate ? <Button variant="outline" className="self-end justify-self-start"
              onClick={() => { setSampleDate(""); setPage(0); }}>查看最新截面</Button> : null}
          </FieldGroup>
          <ModelPublicationVersion data={query.data} version={version} selectVersion={selectVersion} />
          {retrospective ? <Alert><AlertDescription>
            使用来源现存的历史归属区间回顾。归属可能含事后修订，结果只用于回顾研究。
          </AlertDescription></Alert> : null}
          {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
            : query.isPending || query.data?.state === "pending" ? <LoadingState>正在读取已发布的个股收益报告</LoadingState>
              : forecast ? <>
                <FactGrid facts={[
                  { label: "预测日期", value: forecast.sample_date },
                  { label: "市场基准", value: `中证全指（${query.data?.benchmark ?? "—"}）` },
                  { label: "直接回归覆盖", value: `${number.format(forecast.rows.length)} 只` },
                  { label: "三级合成覆盖", value: `${number.format(hierarchyCount)} 只` },
                  { label: "直接回归训练日期", value: number.format(forecast.training_dates) },
                  { label: "三级合成个股层训练日期", value: number.format(forecast.hierarchy_training_dates) },
                ]} />
                {forecast.hierarchy_message ? <Alert><AlertDescription>{forecast.hierarchy_message}</AlertDescription></Alert> : null}
              </> : query.data?.state === "failed"
                ? <EmptyState title="收益预测报告未发布"
                  action={<Button variant="outline" onClick={() => void query.refetch()}>重新读取</Button>}>
                  {query.data.message}
                </EmptyState>
                : <EmptyState title="暂无收益预测">{query.data?.message}</EmptyState>}
        </CardContent>
      </Card>
      {forecast ? <>
        <ReturnComparison title={retrospective ? "共同股票样本回顾对照" : "共同股票样本外对照"}
          report={forecast.matched_validation} empty="暂无两套模型均可验证的成熟样本" />
        <ReturnComparison title={retrospective ? "直接回归覆盖样本回顾" : "直接回归覆盖样本验证"}
          report={forecast.direct_validation} empty="暂无可验证的成熟收益样本" />
        <Card>
          <CardHeader><CardTitle asChild><h2>股票收益预测与分解</h2></CardTitle></CardHeader>
          <CardContent className="grid gap-4">
            <FieldGroup layout="filters">
              <Field>
                <FieldLabel htmlFor={searchId}>搜索股票代码</FieldLabel>
                <Input id={searchId} type="search" value={search} placeholder="如 600519"
                  onChange={(event) => { setSearch(event.target.value); setPage(0); }} />
              </Field>
            </FieldGroup>
            {rows.length ? <>
              <WorkspaceBoardTable label="股票收益预测" rows={rows} rowKey={(row) => row.entity_id}
                resetKey={`${currentPage}:${forecast.sample_date}:${history}:${horizon}`}
                columns={[
                  { id: "code", label: "股票代码", render: (row) => row.entity_id },
                  { id: "industry", label: "申万一级行业", render: (row) => row.industry_code
                    ? directory.data?.level_one?.[row.industry_code] ?? row.industry_code : "—" },
                  { id: "direct", label: "直接回归", numeric: true, render: (row) => <ReturnValue value={row.direct} /> },
                  { id: "hierarchical", label: "三级合成", numeric: true, render: (row) => <ReturnValue value={row.hierarchical} /> },
                  { id: "market", label: "市场收益", numeric: true, render: (row) => <ReturnValue value={row.market_return} /> },
                  { id: "group", label: "行业相对市场", numeric: true, render: (row) => <ReturnValue value={row.industry_excess} /> },
                  { id: "stock", label: "股票相对行业", numeric: true, render: (row) => <ReturnValue value={row.stock_excess} /> },
                ]} />
              <PagePagination label="股票收益预测" page={currentPage} hasNext={offset + pageSize < matches.length}
                description={`${number.format(offset + 1)}–${number.format(offset + rows.length)} / ${number.format(matches.length)} 只`}
                onPageChange={setPage} />
            </> : <EmptyState title="没有匹配的股票代码" />}
          </CardContent>
        </Card>
      </> : null}
    </>}
  </PageStack>;
}
