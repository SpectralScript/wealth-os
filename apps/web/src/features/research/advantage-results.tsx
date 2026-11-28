"use client";

import { useId, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { AdvantageReport } from "@/lib/api/advantage-research";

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

function Metrics({ values }: { values: [string, string | number][] }) {
  return <dl className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-3">{values.map(([label, value]) =>
    <div key={label}><dt className="text-muted-foreground">{label}</dt><dd className="font-medium tabular-nums">{value}</dd></div>
  )}</dl>;
}

function FactorResults({ result, sample }: { result: Factor; sample: Sample }) {
  const slices = result.slices.filter((row) => row.sample === sample);
  const main = slices.find((row) => row.parameter === "base" && row.control === "raw" && row.regime === null);
  return <>
    <p className="text-sm text-muted-foreground">因子 {result.factor} · 跨入验证期的参照记录已排除 {result.embargoed_rows} 条。</p>
    <Table aria-label="因子参数与中性化对照">
      <TableCaption>Rank ICIR 使用原观测频率。最高组净端要求该截面的组内收益齐全，基准差使用同组配对数据。</TableCaption>
      <Head columns={["参数", "处理 / 环境", "配对 / 输入", "Rank IC / ICIR", "有效截面", "分组单调性", "最高组净收益 / 超额", "净收益完整期", "中性化排除期"]} />
      <TableBody>{slices.map((row) => <TableRow key={JSON.stringify([row.parameter, row.control, row.regime])}>
        <TableCell>{row.parameter === "base" ? "基础参数" : row.parameter}</TableCell>
        <TableCell>{row.control === "raw" ? "原始排序" : "行业与市值中性"}{row.regime ? ` · ${row.regime}` : ""}</TableCell>
        <TableCell>{row.pairs} / {row.rows}</TableCell><TableCell>{fmt(row.rank_ic)} / {fmt(row.rank_icir)}</TableCell>
        <TableCell>{row.ic_sections}</TableCell><TableCell>{fmt(row.monotonicity)}</TableCell>
        <TableCell>{pct(row.top_net_mean)} / {pct(row.top_excess_mean)}</TableCell>
        <TableCell>{row.top_complete_sections}</TableCell><TableCell>{row.excluded_neutral_sections}</TableCell>
      </TableRow>)}</TableBody>
    </Table>
    <details>
      <summary className="cursor-pointer text-sm font-medium">五组毛收益</summary>
      <Table aria-label="因子分组毛收益"><Head columns={["参数", "处理 / 环境", "最低组", "第二组", "第三组", "第四组", "最高组"]} />
        <TableBody>{slices.map((row) => <TableRow key={JSON.stringify([row.parameter, row.control, row.regime])}>
          <TableCell>{row.parameter === "base" ? "基础参数" : row.parameter}</TableCell>
          <TableCell>{row.control === "raw" ? "原始排序" : "行业与市值中性"}{row.regime ? ` · ${row.regime}` : ""}</TableCell>
          {[1, 2, 3, 4, 5].map((group) => <TableCell key={group}>{pct(row.groups[group])}</TableCell>)}
        </TableRow>)}</TableBody>
      </Table>
    </details>
    {main?.sections.length ? <details>
      <summary className="cursor-pointer text-sm font-medium">基础参数最近 24 个截面</summary>
      <Table aria-label="基础因子逐日诊断"><Head columns={["交易日", "环境", "证券数", "最高组证券数", "Rank IC", "最高组净收益", "最高组超额"]} />
        <TableBody>{main.sections.slice(-24).reverse().map((row) => <TableRow key={row.day}>
          <TableCell>{row.day}</TableCell><TableCell>{row.regime}</TableCell><TableCell>{row.members}</TableCell><TableCell>{row.top_members}</TableCell>
          <TableCell>{fmt(row.rank_ic)}</TableCell><TableCell>{pct(row.net_long)}</TableCell><TableCell>{pct(row.excess)}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </details> : null}
  </>;
}

function EdgeResults({ result, sample }: { result: Edge; sample: Sample }) {
  const row = result[sample];
  const groups = row.clusters;
  const maxBin = Math.max(1, ...row.histogram.map((bin) => bin.count));
  return <>
    <Metrics values={[
      ["已知结果净收益均值", pct(row.net_expectancy)], ["配对基准增量", pct(row.benchmark_increment)],
      ["净收益中位数", pct(row.median_net_return)],
      ["净收益 10%／90% 分位", `${pct(row.return_quantile_10)} / ${pct(row.return_quantile_90)}`],
      ["匹配 / 已知结果", `${row.matched} / ${row.known_outcomes}`],
      ["现金结果 / 基准配对", `${row.cash} / ${row.benchmark_pairs}`], ["正收益比例", pct(row.positive_ratio)],
      ["平均净盈利 / 净亏损", `${pct(row.avg_win)} / ${pct(row.avg_loss)}`],
      ["平均资金占用交易日", fmt(row.occupied_mean)], ["平均盈亏比", fmt(row.payoff)], ["最差 5% 平均净收益", pct(row.tail_loss)],
      ["估计有效样本量", fmt(groups.effective_count)], ["形成日 / 重叠区块 / 依赖区块", `${groups.dates} / ${groups.overlap_blocks} / ${groups.dependent_blocks}`],
      ["主题 / 市场周期", `${groups.themes} / ${groups.cycles}`], ["最大主题占比", pct(groups.largest_theme_share)],
      ["净期望 95% 区间", groups.confidence_lower == null ? "证据不足" : `${pct(groups.confidence_lower)} 至 ${pct(groups.confidence_upper)}`],
      ["区间判断", row.known_outcomes < row.matched ? "匹配结果尚未齐全" : confidenceLabels[groups.confidence_state]],
    ]} />
    <p className="text-sm text-muted-foreground">提交 {result.supplied} 条 · 未匹配 {result.unmatched} 条 · 条件缺失 {result.missing_conditions} 条 · 跨入验证期 {result.embargoed} 条。</p>
    {row.known_outcomes ? <Table aria-label="已知净收益分布">
      <Head columns={["净收益区间", "结果数", "分布"]} /><TableBody>{row.histogram.map((bin) => <TableRow key={String(bin.lower)}>
        <TableCell>{bin.lower == null ? `低于 ${pct(bin.upper)}` : bin.upper == null ? `${pct(bin.lower)} 及以上` : `[${pct(bin.lower)}, ${pct(bin.upper)})`}</TableCell>
        <TableCell>{bin.count}</TableCell><TableCell className="w-1/2"><div className="h-2 rounded-full bg-muted" aria-hidden="true">
          <div className="h-full rounded-full bg-primary" style={{ width: `${100 * bin.count / maxBin}%` }} />
        </div></TableCell>
      </TableRow>)}</TableBody>
    </Table> : <p className="text-sm text-muted-foreground">该区间暂无已实现的净收益结果。</p>}
  </>;
}

function HealthResults({ result }: { result: Health }) {
  return <section className="flex flex-col gap-3 border-t pt-3" aria-label="策略健康度">
    <div className="flex flex-wrap items-center gap-2">
      <h4 className="font-medium">策略健康度</h4><Badge variant="outline">{healthLabels[result.state]}</Badge>
    </div>
    <p className="text-sm text-muted-foreground">同环境参照期日均净收益 {pct(result.reference_ev)} · 每 {result.window_sessions} 个交易日复核一次。</p>
    {result.windows.length ? <details>
      <summary className="cursor-pointer text-sm font-medium">最近 24 个监测窗口</summary>
      <Table aria-label="策略健康度监测窗口">
        <Head columns={["窗口", "建议", "参照块 / 有效日", "净期望 / 分位", "平均 Rank IC", "平均盈亏比", "假突破率", "日均信号", "成交率", "滑点（基点）", "尾部亏损", "观察环境"]} />
        <TableBody>{result.windows.slice(-24).reverse().map((row) => <TableRow key={row.start}>
          <TableCell>{row.start}<span className="block">{row.end}</span></TableCell><TableCell>{healthLabels[row.status]}</TableCell>
          <TableCell>{row.historical_blocks} / {row.measured_sessions}</TableCell><TableCell>{pct(row.net_ev)} / {pct(row.percentile)}</TableCell>
          <TableCell>{fmt(row.rolling_rank_ic)}</TableCell><TableCell>{fmt(row.payoff)}</TableCell><TableCell>{pct(row.false_breakout_rate)}</TableCell>
          <TableCell>{fmt(row.signals_per_session)}</TableCell><TableCell>{pct(row.fill_rate)}</TableCell>
          <TableCell>{fmt(row.slippage_bps)}</TableCell><TableCell>{pct(row.tail_loss)}</TableCell>
          <TableCell>{Object.entries(row.regimes).map(([key, count]) => `${key} ${count} 日`).join("、") || "—"}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </details> : null}
  </section>;
}

function PortfolioResults({ result }: { result: Portfolio }) {
  return <section className="flex flex-col gap-3 border-t pt-3" aria-label="共同资金组合">
    <h4 className="font-medium">共同资金组合</h4>
    {result.state === "incomplete" ? <p className="text-sm text-muted-foreground">缺少 {result.missing_sessions} 个验证期交易日的共同资金账本，暂无法比较组合表现。</p> : <>
      <Metrics values={[["组合累计净收益", pct(result.net_return)], ["最大回撤", pct(result.drawdown)], ["平均现金占比", pct(result.mean_cash_weight)]]} />
      <details><summary className="cursor-pointer text-sm font-medium">策略贡献与相关性</summary>
        <Table aria-label="共同资金策略贡献"><Head columns={["策略", "平均配置", "配置交易日", "日均净贡献"]} />
          <TableBody>{result.strategy.map((row) => <TableRow key={row.strategy}><TableCell>{row.strategy}</TableCell>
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

export function AdvantageResults({ report }: { report: AdvantageReport }) {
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
    {report.edge ? <EdgeResults result={report.edge} sample={sample} /> : null}
    {sample === "validation" && report.health ? <HealthResults result={report.health} /> : null}
    {sample === "validation" && report.portfolio ? <PortfolioResults result={report.portfolio} /> : null}
  </div>;
}
