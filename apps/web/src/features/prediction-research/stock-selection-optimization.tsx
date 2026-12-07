import { useState } from "react";

import { WorkspaceBoardTable, type WorkspaceBoardColumn } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { PagePagination } from "@/components/ui/table-pagination";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { ModelMetricBars } from "./model-metric-bars";

type Report = OpenApiSchemas["StockSelectionOptimizationRead"];
type Security = OpenApiSchemas["StockSelectionHorizonSecurityRead"];
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const percentage = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const decimal = (value: number | null | undefined) => value == null ? "—" : number.format(value);
const percent = (value: number | null | undefined) => value == null ? "—" : percentage.format(value);
const shortNames = { frozen: "冻结基线", deduplicated: "第一轮成交额去重", relative_amount: "成交额相对化", grouped_rank: "行业与市值组内排序" };
const longNames = { momentum: "250 日动量基准", ridge_trend: "趋势 Ridge", ridge_value_dividend: "趋势、价值与分红 Ridge", trees_value_dividend: "趋势、价值与分红 LightGBM", ridge_quality: "盈利质量扩展 Ridge" };
const securitiesColumns: WorkspaceBoardColumn<Security>[] = [
  { id: "security", label: "标的", render: (row) => row.name ? `${row.name} ${row.symbol}` : row.symbol },
  { id: "rank", label: "中长期排名", numeric: true, render: (row) => decimal(row.rank) },
  { id: "short-rank", label: "冻结 20 日排名", numeric: true, render: (row) => decimal(row.short_rank) },
  { id: "return", label: "预期绝对收益", numeric: true, render: (row) => percent(row.expected_return) },
  { id: "p10", label: "收益下 10% 分位估计", numeric: true, render: (row) => percent(row.return_p10) },
];
const pageSize = 10;

export function StockSelectionOptimization({ report }: { report: Report }) {
  const [horizon, setHorizon] = useState("120");
  const [page, setPage] = useState(0);
  const selected = report.horizons.find((row) => String(row.horizon) === horizon) ?? report.horizons[0];
  const forecasts = selected?.ranked ?? [];

  return <Card id="s01-optimization" className="scroll-mt-4">
    <CardHeader>
      <CardTitle asChild><h2>规模偏差与中长期选股研究</h2></CardTitle>
      <CardDescription>{report.conclusion}</CardDescription>
    </CardHeader>
    <CardContent className="grid gap-6">
      <section aria-label="20 日排序优化" className="grid gap-3">
        <h3 className="font-medium">20 日排序优化</h3>
        <FactGrid facts={[
          { label: "形成日", value: `${report.first_test_date} 至 ${report.last_test_date}` },
          { label: "成熟截面 / 有效配对", value: `${decimal(report.sections)} / ${decimal(report.pairs)}` },
          { label: "同配额换仓次数", value: decimal(report.rebalances) },
        ]} />
        <div className="grid gap-4 lg:grid-cols-2">
          <ModelMetricBars label="低波大盘组 Rank IC" format={decimal} rows={report.short_models.map((row) => ({ name: shortNames[row.model], value: row.low_vol_large_rank_ic ?? null }))} />
          <ModelMetricBars label="同配额扣费后收益" format={percent} rows={report.short_models.map((row) => ({ name: shortNames[row.model], value: row.net_return }))} />
        </div>
        <WorkspaceBoardTable label="20 日独立候选对照" rows={report.short_models} rowKey={(row) => row.model} columns={[
          { id: "model", label: "版本", render: (row) => shortNames[row.model] },
          { id: "top60", label: "前 60 名命中率", numeric: true, render: (row) => percent(row.top60_precision) },
          { id: "small", label: "前 60 名小市值占比", numeric: true, render: (row) => percent(row.small_cap_share) },
          { id: "market", label: "全市场 Rank IC", numeric: true, render: (row) => decimal(row.rank_ic) },
          { id: "low-vol", label: "低波大盘", numeric: true, render: (row) => decimal(row.low_vol_large_rank_ic) },
          { id: "dividend", label: "稳定分红", numeric: true, render: (row) => decimal(row.dividend_rank_ic) },
          { id: "trend", label: "长期趋势", numeric: true, render: (row) => decimal(row.trend_rank_ic) },
          { id: "net", label: "扣费后收益", numeric: true, render: (row) => percent(row.net_return) },
          { id: "weak", label: "弱势日扣费后收益", numeric: true, render: (row) => percent(row.weak_net_return) },
          { id: "drawdown", label: "最大回撤", numeric: true, render: (row) => percent(row.max_drawdown) },
          { id: "weak-drawdown", label: "弱势日最大回撤", numeric: true, render: (row) => percent(row.weak_max_drawdown) },
          { id: "exposure", label: "实际暴露最大差", numeric: true, render: (row) => percent(row.exposure_gap) },
        ]} />
      </section>
      {selected ? <section aria-label="中长期选股验证" className="grid gap-3">
        <h3 className="font-medium">中长期选股验证</h3>
        <ModelMetricBars label="趋势 Ridge 的跨周期 Rank IC（共同样本）" format={decimal}
          rows={report.horizons.map((row) => ({
            name: `${row.horizon} 个交易日`,
            value: row.scores.find((score) => score.model === "ridge_trend")?.common_rank_ic ?? null,
          }))} />
        <FieldGroup layout="filters">
          <SelectField label="中长期研究周期" value={String(selected.horizon)}
            options={report.horizons.map((row) => ({ value: String(row.horizon), label: `${row.horizon} 个交易日` }))}
            onChange={(value) => { setHorizon(value); setPage(0); }} />
        </FieldGroup>
        <FactGrid facts={[
          { label: "样本外形成日", value: `${report.long_first_date} 至 ${selected.last_formation_date}` },
          { label: "跨周期共同形成日结束", value: report.common_long_last_date },
          { label: "成熟截面 / 有效配对", value: `${decimal(selected.sections)} / ${decimal(selected.pairs)}` },
          { label: "最新预期收益覆盖 / 口径", value: `${decimal(selected.forecasts)} 只 / ${longNames[selected.reference_model]}` },
        ]} />
        <WorkspaceBoardTable label="中长期候选对照" rows={selected.scores} rowKey={(row) => row.model} columns={[
          { id: "model", label: "版本", render: (row) => longNames[row.model] },
          { id: "all", label: "全窗 Rank IC", numeric: true, render: (row) => decimal(row.rank_ic) },
          { id: "common", label: "共同窗口 Rank IC", numeric: true, render: (row) => decimal(row.common_rank_ic) },
          { id: "low-vol", label: "低波大盘", numeric: true, render: (row) => decimal(row.low_vol_large_rank_ic) },
          { id: "dividend", label: "稳定分红", numeric: true, render: (row) => decimal(row.dividend_rank_ic) },
          { id: "trend", label: "长期趋势", numeric: true, render: (row) => decimal(row.trend_rank_ic) },
          { id: "weak", label: "弱势 Rank IC", numeric: true, render: (row) => decimal(row.weak_rank_ic) },
          { id: "other", label: "其他阶段 Rank IC", numeric: true, render: (row) => decimal(row.other_rank_ic) },
          { id: "p10", label: "实际收益低于 P10", numeric: true, render: (row) => percent(row.below_p10_rate) },
          { id: "periods", label: "非重叠期数", numeric: true, render: (row) => decimal(row.nonoverlap_periods) },
          { id: "net", label: "前 60 名平均超额（费用情景）", numeric: true, render: (row) => percent(row.top60_excess_after_cost) },
        ]} />
        <h4 className="font-medium">中长期前 60 名</h4>
        <WorkspaceBoardTable label="中长期前 60 名收益与风险" rows={forecasts.slice(page * pageSize, (page + 1) * pageSize)} rowKey={(row) => row.symbol} columns={securitiesColumns} />
        <PagePagination label="中长期排名" page={page} hasNext={(page + 1) * pageSize < forecasts.length} onPageChange={setPage} />
        {selected.examples.length ? <>
          <h4 className="font-medium">六只诊断股票</h4>
          <WorkspaceBoardTable label="诊断股票的各周期收益与风险" rows={selected.examples} rowKey={(row) => row.symbol} columns={securitiesColumns} />
        </> : null}
      </section> : null}
      <ul className="grid gap-1 text-sm text-muted-foreground">
        {report.evidence_notes.map((note) => <li key={note}>{note}</li>)}
      </ul>
    </CardContent>
  </Card>;
}
