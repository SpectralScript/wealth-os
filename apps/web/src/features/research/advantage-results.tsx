"use client";

import { useId, useState, type ReactNode } from "react";

import { SignedRankList } from "@/components/visualization/signed-rank-list";
import { Badge } from "@/components/ui/badge";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { MetricHistoryButton, type HistoryDataset, type HistoryMetric } from "@/features/metrics/metric-history";
import { metricPoints } from "@/features/metrics/metric-history-data";
import { marketV5Label } from "@/features/market/market-mechanisms";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import type { AdvantageReport, AdvantageStudy } from "@/lib/api/advantage-research";

import { EdgeComparison, edgeBinLabel, ResearchTimePlot } from "./advantage-visuals";

type Sample = "reference" | "validation";
type Factor = NonNullable<AdvantageReport["factor"]>;
type Edge = NonNullable<AdvantageReport["edge"]>;
type Health = NonNullable<AdvantageReport["health"]>;
type Portfolio = NonNullable<AdvantageReport["portfolio"]>;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const pct = (value: number | null | undefined) => value == null ? "—" : percent.format(value);
const fmt = (value: number | null | undefined) => value == null ? "—" : number.format(value);
const healthLabels = {
  insufficient: "证据不足", normal: "继续监测", watch: "加强复核", pause: "建议暂停新增风险", review: "建议重新认证或淘汰",
};
const confidenceLabels = {
  insufficient: "独立证据不足", positive: "区间高于零", negative: "区间低于零", uncertain: "区间包含零",
};

function Head({ columns }: { columns: string[] }) {
  return <TableHeader><TableRow>{columns.map((label) => <TableHead scope="col" key={label}>{label}</TableHead>)}</TableRow></TableHeader>;
}

function Metrics({ values }: { values: [string, ReactNode][] }) {
  return <dl className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-3">{values.map(([label, value]) =>
    <div key={label}><dt className="text-muted-foreground">{label}</dt><dd className="font-medium tabular-nums">{value}</dd></div>
  )}</dl>;
}

function chartValue(subject: HistoryDataset, key: string, label: string, unit: HistoryMetric["unit"], value: ReactNode) {
  return <MetricHistoryButton subject={subject} metric={{ key, label, unit }}>{value}</MetricHistoryButton>;
}

function FactorResults({ result, sample }: { result: Factor; sample: Sample }) {
  const slices = result.slices.filter((row) => row.sample === sample);
  const main = slices.find((row) => row.parameter === "base" && row.control === "raw" && row.regime === null);
  const sectionData = (row: Factor["slices"][number]): HistoryDataset => ({
    name: result.factor, description: "本次实验保存的截面观测", frequency: "日线",
    points: metricPoints(row.sections, (section) => section.day, (section) => ({
      members: section.members, topMembers: section.top_members,
      rankIc: section.rank_ic, net: section.net_long, excess: section.excess,
    }), (section) => marketV5Label(section.regime)),
  });
  const mainHistory = main ? sectionData(main) : null;
  return <>
    <p className="text-sm text-muted-foreground">因子 {result.factor} · 跨入验证期的参照记录已排除 {result.embargoed_rows} 条。</p>
    {main ? <div className="grid min-w-0 items-start gap-3 lg:grid-cols-2">
      <section aria-label="基础因子五组收益" className="min-w-0 border-t pt-2">
        <h4 className="text-sm font-medium">基础因子五组毛收益</h4>
        <p className="text-xs text-muted-foreground">按因子从低到高排列</p>
        <SignedRankList label="按因子值分组的毛收益" items={[1, 2, 3, 4, 5].map((group) => ({
          id: String(group), name: group === 1 ? "最低组" : group === 5 ? "最高组" : `第 ${group} 组`,
          value: main.groups[group], display: pct(main.groups[group]),
        }))} />
      </section>
      <section aria-label="基础因子逐日 Rank IC" className="min-w-0 border-t pt-2">
        <h4 className="text-sm font-medium">逐日 Rank IC</h4>
        <ResearchTimePlot label="基础因子逐日 Rank IC" points={main.sections.map((point) => [point.day, point.rank_ic])}
          bar reference={{ value: 0, label: "零" }} />
      </section>
    </div> : null}
    <Table aria-label="因子参数与中性化对照">
      <TableCaption>Rank ICIR 使用原观测频率。最高组净端要求该截面的组内收益齐全，基准差使用同组配对数据。</TableCaption>
      <Head columns={["参数", "处理 / 环境", "配对 / 输入", "Rank IC / ICIR", "有效截面", "分组单调性", "最高组净收益 / 超额", "净收益完整期", "中性化排除期"]} />
      <TableBody>{slices.map((row) => {
        const history = sectionData(row);
        return <TableRow key={JSON.stringify([row.parameter, row.control, row.regime])}>
        <TableCell>{row.parameter === "base" ? "基础参数" : row.parameter}</TableCell>
        <TableCell>{row.control === "raw" ? "原始排序" : "行业与市值中性"}{row.regime ? ` · ${marketV5Label(row.regime)}` : ""}</TableCell>
        <TableCell>{row.pairs} / {row.rows}</TableCell><TableCell>{chartValue(history, "rankIc", "逐日 Rank IC", "number", fmt(row.rank_ic))} / {chartValue(history, "rankIc", "计算 ICIR 的逐日 Rank IC", "number", fmt(row.rank_icir))}</TableCell>
        <TableCell>{row.ic_sections}</TableCell><TableCell>{fmt(row.monotonicity)}</TableCell>
        <TableCell>{chartValue(history, "net", "最高组净收益", "percent", pct(row.top_net_mean))} / {chartValue(history, "excess", "最高组超额收益", "percent", pct(row.top_excess_mean))}</TableCell>
        <TableCell>{row.top_complete_sections}</TableCell><TableCell>{row.excluded_neutral_sections}</TableCell>
        </TableRow>;
      })}</TableBody>
    </Table>
    <details>
      <summary className="cursor-pointer text-sm font-medium">五组毛收益</summary>
      <Table aria-label="因子分组毛收益"><Head columns={["参数", "处理 / 环境", "最低组", "第二组", "第三组", "第四组", "最高组"]} />
        <TableBody>{slices.map((row) => <TableRow key={JSON.stringify([row.parameter, row.control, row.regime])}>
          <TableCell>{row.parameter === "base" ? "基础参数" : row.parameter}</TableCell>
          <TableCell>{row.control === "raw" ? "原始排序" : "行业与市值中性"}{row.regime ? ` · ${marketV5Label(row.regime)}` : ""}</TableCell>
          {[1, 2, 3, 4, 5].map((group) => <TableCell key={group}>{pct(row.groups[group])}</TableCell>)}
        </TableRow>)}</TableBody>
      </Table>
    </details>
    {main?.sections.length && mainHistory ? <details>
      <summary className="cursor-pointer text-sm font-medium">基础参数最近 24 个截面</summary>
      <Table aria-label="基础因子逐日诊断"><Head columns={["交易日", "环境", "证券数", "最高组证券数", "Rank IC", "最高组净收益", "最高组超额"]} />
        <TableBody>{main.sections.slice(-24).reverse().map((row) => <TableRow key={row.day}>
          <TableCell>{row.day}</TableCell><TableCell>{marketV5Label(row.regime)}</TableCell><TableCell>{chartValue(mainHistory, "members", "截面证券数", "count", row.members)}</TableCell><TableCell>{chartValue(mainHistory, "topMembers", "最高组证券数", "count", row.top_members)}</TableCell>
          <TableCell>{fmt(row.rank_ic)}</TableCell><TableCell>{pct(row.net_long)}</TableCell><TableCell>{pct(row.excess)}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </details> : null}
  </>;
}

function EdgeResults({ result, sample, plan }: { result: Edge; sample: Sample; plan: AdvantageStudy["plan"] }) {
  const row = result[sample];
  const groups = row.clusters;
  const history: HistoryDataset = {
    name: "条件收益证据", description: "在样本边界显示整段固定研究的统计值", frequency: "研究窗口",
    points: metricPoints([
      { end: plan.validation_start, summary: result.reference, detail: `参照期 ${plan.start} 起，在 ${plan.validation_start} 前结束` },
      { end: plan.end, summary: result.validation, detail: `样本外 ${plan.validation_start} 至 ${plan.end}` },
    ], (point) => point.end, ({ summary }) => ({
      expectancy: summary.net_expectancy, increment: summary.benchmark_increment,
      median: summary.median_net_return, low: summary.return_quantile_10, high: summary.return_quantile_90,
      matched: summary.matched, known: summary.known_outcomes, cash: summary.cash, pairs: summary.benchmark_pairs,
      positive: summary.positive_ratio, gain: summary.avg_win, loss: summary.avg_loss, occupied: summary.occupied_mean,
      payoff: summary.payoff, tail: summary.tail_loss, effective: summary.clusters.effective_count,
      theme: summary.clusters.largest_theme_share, lower: summary.clusters.confidence_lower, upper: summary.clusters.confidence_upper,
    }), (point) => point.detail),
  };
  const view = (key: string, label: string, unit: HistoryMetric["unit"], value: ReactNode, comparison?: HistoryMetric) =>
    <MetricHistoryButton subject={history} metric={{ key, label, unit, chart: "points" }} comparison={comparison}>{value}</MetricHistoryButton>;
  return <>
    <EdgeComparison result={result} sample={sample} />
    <Metrics values={[
      ["已知结果净收益均值", view("expectancy", "净收益均值", "percent", pct(row.net_expectancy))], ["配对基准增量", view("increment", "配对基准增量", "percent", pct(row.benchmark_increment))],
      ["净收益中位数", view("median", "净收益中位数", "percent", pct(row.median_net_return))],
      ["净收益 10%／90% 分位", view("low", "净收益第 10 分位", "percent", `${pct(row.return_quantile_10)} / ${pct(row.return_quantile_90)}`, { key: "high", label: "净收益第 90 分位", unit: "percent" })],
      ["匹配 / 已知结果", view("matched", "匹配样本数", "count", `${row.matched} / ${row.known_outcomes}`, { key: "known", label: "已知结果数", unit: "count" })],
      ["现金结果 / 基准配对", view("cash", "现金结果数", "count", `${row.cash} / ${row.benchmark_pairs}`, { key: "pairs", label: "基准配对数", unit: "count" })], ["正收益比例", view("positive", "正收益比例", "percent", pct(row.positive_ratio))],
      ["平均净盈利 / 净亏损", view("gain", "平均净盈利", "percent", `${pct(row.avg_win)} / ${pct(row.avg_loss)}`, { key: "loss", label: "平均净亏损", unit: "percent" })],
      ["平均资金占用交易日", view("occupied", "平均资金占用交易日", "number", fmt(row.occupied_mean))], ["平均盈亏比", view("payoff", "平均盈亏比", "number", fmt(row.payoff))], ["最差 5% 平均净收益", view("tail", "最差 5% 平均净收益", "percent", pct(row.tail_loss))],
      ["估计有效样本量", view("effective", "估计有效样本量", "number", fmt(groups.effective_count))], ["形成日 / 重叠区块 / 依赖区块", `${groups.dates} / ${groups.overlap_blocks} / ${groups.dependent_blocks}`],
      ["主题 / 市场周期", `${groups.themes} / ${groups.cycles}`], ["最大主题占比", view("theme", "最大主题占比", "percent", pct(groups.largest_theme_share))],
      ["净期望 95% 区间", view("lower", "95% 置信区间下限", "percent", groups.confidence_lower == null ? "证据不足" :
        `${pct(groups.confidence_lower)} 至 ${pct(groups.confidence_upper)}`, { key: "upper", label: "95% 置信区间上限", unit: "percent" })],
      ["区间判断", row.known_outcomes < row.matched ? "匹配结果尚未齐全" : confidenceLabels[groups.confidence_state]],
    ]} />
    <p className="text-sm text-muted-foreground">提交 {result.supplied} 条 · 未匹配 {result.unmatched} 条 · 条件缺失 {result.missing_conditions} 条 · 跨入验证期 {result.embargoed} 条。</p>
    {row.known_outcomes ? <details>
      <summary className="cursor-pointer text-sm font-medium">查看所选区间的收益分布明细</summary>
      <Table aria-label="已知净收益分布">
        <Head columns={["净收益区间", "结果数"]} /><TableBody>{row.histogram.map((bin) => <TableRow key={String(bin.lower)}>
          <TableCell>{edgeBinLabel(bin)}</TableCell><TableCell>{bin.count}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </details> : <p className="text-sm text-muted-foreground">该区间暂无已实现的净收益结果。</p>}
  </>;
}

function HealthResults({ result }: { result: Health }) {
  const history: HistoryDataset = {
    name: "策略健康度", description: "本次实验保存的监测窗口，以窗口结束日显示", frequency: "研究窗口",
    points: metricPoints(result.windows, (row) => row.end, (row) => ({
      ev: row.net_ev, percentile: row.percentile, ic: row.rolling_rank_ic, payoff: row.payoff,
      failure: row.false_breakout_rate, signals: row.signals_per_session, fill: row.fill_rate,
      slippage: row.slippage_bps, tail: row.tail_loss, blocks: row.historical_blocks, sessions: row.measured_sessions,
    }), (row) => `${row.start} 至 ${row.end} · ${healthLabels[row.status]}`),
  };
  const view = (key: string, label: string, unit: HistoryMetric["unit"], value: ReactNode) =>
    chartValue(history, key, label, unit, value);
  return <section className="flex flex-col gap-3 border-t pt-3" aria-label="策略健康度">
    <div className="flex flex-wrap items-center gap-2">
      <h4 className="font-medium">策略健康度</h4><Badge variant="outline">{healthLabels[result.state]}</Badge>
    </div>
    <p className="text-sm text-muted-foreground">同环境参照期日均净收益 {pct(result.reference_ev)} · 每 {result.window_sessions} 个交易日复核一次。</p>
    <ResearchTimePlot label="滚动净期望" points={result.windows.map((row) => [row.end, row.net_ev])}
      reference={result.reference_ev == null ? undefined : { value: result.reference_ev, label: "参照期净期望" }} percentage />
    {result.windows.length ? <details>
      <summary className="cursor-pointer text-sm font-medium">最近 24 个监测窗口</summary>
      <Table aria-label="策略健康度监测窗口">
        <Head columns={["窗口", "建议", "参照块 / 有效日", "净期望 / 分位", "平均 Rank IC", "平均盈亏比", "假突破率", "日均信号", "成交率", "滑点（基点）", "尾部亏损", "观察环境"]} />
        <TableBody>{result.windows.slice(-24).reverse().map((row) => <TableRow key={row.start}>
          <TableCell>{row.start}<span className="block">{row.end}</span></TableCell><TableCell>{healthLabels[row.status]}</TableCell>
          <TableCell>{view("blocks", "参照块数", "count", row.historical_blocks)} / {view("sessions", "有效交易日", "count", row.measured_sessions)}</TableCell><TableCell>{view("ev", "滚动净期望", "percent", pct(row.net_ev))} / {view("percentile", "净期望分位", "percent", pct(row.percentile))}</TableCell>
          <TableCell>{view("ic", "平均 Rank IC", "number", fmt(row.rolling_rank_ic))}</TableCell><TableCell>{view("payoff", "平均盈亏比", "number", fmt(row.payoff))}</TableCell><TableCell>{view("failure", "假突破率", "percent", pct(row.false_breakout_rate))}</TableCell>
          <TableCell>{view("signals", "日均信号数", "number", fmt(row.signals_per_session))}</TableCell><TableCell>{view("fill", "成交率", "percent", pct(row.fill_rate))}</TableCell>
          <TableCell>{view("slippage", "滑点（基点）", "number", fmt(row.slippage_bps))}</TableCell><TableCell>{view("tail", "尾部亏损", "percent", pct(row.tail_loss))}</TableCell>
          <TableCell>{Object.entries(row.regimes).map(([key, count]) => `${marketV5Label(key)} ${count} 日`).join("、") || "—"}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </details> : null}
  </section>;
}

function PortfolioResults({ result }: { result: Portfolio }) {
  const history: HistoryDataset = {
    name: "共同资金组合", description: "本次实验保存的逐日组合账本", frequency: "日线",
    points: metricPoints(result.equity, (row) => row.day, (row) => ({ equity: row.equity, cash: row.cash_weight })),
  };
  return <section className="flex flex-col gap-3 border-t pt-3" aria-label="共同资金组合">
    <h4 className="font-medium">共同资金组合</h4>
    {result.state === "incomplete" ? <p className="text-sm text-muted-foreground">缺少 {result.missing_sessions} 个验证期交易日的共同资金账本，暂无法比较组合表现。</p> : <>
      <Metrics values={[
        ["组合累计净收益", chartValue(history, "equity", "累计收益对应的逐日净值", "number", pct(result.net_return))],
        ["最大回撤", chartValue(history, "equity", "回撤对应的逐日净值", "number", pct(result.drawdown))],
        ["平均现金占比", chartValue(history, "cash", "逐日现金占比", "percent", pct(result.mean_cash_weight))],
      ]} />
      <ResearchTimePlot label="共同资金逐日净值" points={result.equity.map((row) => [row.day, row.equity])} />
      <details><summary className="cursor-pointer text-sm font-medium">策略贡献与相关性</summary>
        <Table aria-label="共同资金策略贡献"><Head columns={["策略", "平均配置", "配置交易日", "日均净贡献"]} />
          <TableBody>{result.strategy.map((row) => <TableRow key={row.strategy}><TableCell>{strategyLabel(row.strategy)}</TableCell>
            <TableCell>{pct(row.mean_allocation)}</TableCell><TableCell>{row.active_days}</TableCell><TableCell>{pct(row.mean_contribution)}</TableCell>
          </TableRow>)}</TableBody>
        </Table>
        {result.correlations.length ? <Table aria-label="日净贡献相关性"><Head columns={["策略配对", "日净贡献相关性"]} />
          <TableBody>{result.correlations.map((row) => <TableRow key={`${row.left}/${row.right}`}>
            <TableCell>{row.left} / {row.right}</TableCell><TableCell>{fmt(row.correlation)}</TableCell>
          </TableRow>)}</TableBody>
        </Table> : null}
      </details>
      <details><summary className="cursor-pointer text-sm font-medium">最近 24 个组合会话</summary>
        <Table aria-label="共同资金净值"><Head columns={["交易日", "净值", "现金占比"]} />
          <TableBody>{result.equity.slice(-24).reverse().map((row) => <TableRow key={row.day}><TableCell>{row.day}</TableCell>
            <TableCell>{fmt(row.equity)}</TableCell><TableCell>{pct(row.cash_weight)}</TableCell>
          </TableRow>)}</TableBody>
        </Table>
      </details>
    </>}
  </section>;
}

export function AdvantageResults({ report, plan }: { report: AdvantageReport; plan: AdvantageStudy["plan"] }) {
  const id = useId();
  const [sample, setSample] = useState<Sample>("validation");
  return <div className="flex min-w-0 flex-col gap-4">
    <Field><FieldLabel htmlFor={id}>研究区间</FieldLabel>
      <Select value={sample} onValueChange={(value) => setSample(value === "reference" ? "reference" : "validation")}>
        <SelectTrigger id={id} className="w-full sm:max-w-xs"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup><SelectItem value="validation">样本外</SelectItem><SelectItem value="reference">历史参照</SelectItem></SelectGroup></SelectContent>
      </Select>
    </Field>
    {report.factor ? <FactorResults result={report.factor} sample={sample} /> : null}
    {report.edge ? <EdgeResults result={report.edge} sample={sample} plan={plan} /> : null}
    {sample === "validation" && report.health ? <HealthResults result={report.health} /> : null}
    {sample === "validation" && report.portfolio ? <PortfolioResults result={report.portfolio} /> : null}
  </div>;
}
