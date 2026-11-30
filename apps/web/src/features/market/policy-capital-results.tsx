import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { MetricHistoryButton, type HistoryDataset } from "@/features/metrics/metric-history";
import { metricPoints, reportNumber } from "@/features/metrics/metric-history-data";
import type { PolicyCapitalReport } from "@/lib/api/policy-capital";
import { formatChinaDateTime } from "@/lib/time";

const FlowChart = dynamic(() => import("./policy-capital-flow-chart").then((module) => module.CapitalFlowChart), { ssr: false });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const pct = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const fmt = (n: string | number | null | undefined) => n == null ? "—" : number.format(Number(n));
const yi = (n: string | number | null | undefined) => n == null ? "—" : number.format(Number(n) / 1e8);
const ratio = (n: number | null | undefined) => n == null ? "—" : pct.format(n);

export const styles: Record<string, string> = { large: "大盘", mid: "中盘", small: "小盘", growth: "成长", control: "对照组" };
const states: Record<string, string> = {
  data_insufficient: "资料待齐", normal: "常态", watch: "弱异常观察", suspected: "疑似支持迹象",
  strong: "较强支持迹象", extreme: "极强异常", official_confirmed: "近期记录有官方增持确认",
  historical_reduction: "历史披露支持直接持仓减少", support_effective: "迹象与企稳同时出现",
  support_ineffective: "迹象较强，市场继续走弱", suspected_exit: "历史重仓产品异常赎回",
};
const scopeNames = { listed_etf: "ETF 持有人", top_shareholders: "十大股东", top_float_shareholders: "十大流通股东" };
const purposeNames = { market_stability: "稳市用途", strategic: "战略股权", long_term: "长期配置", unknown: "用途待核" };
const changes: Record<string, string> = {
  first_visible: "首次见于本资料", increase: "披露份额增加", decrease: "披露份额减少",
  unchanged: "披露份额持平", not_comparable: "跨期口径待核",
};
const flowIssues: Record<string, string> = {
  missing_adjacent_session: "相邻交易日资料待齐", unverified_share_basis: "份额折算或口径待核", missing_shares_or_nav: "份额或净值待齐",
};
const eventKinds = {
  support_policy: "政策支持", intention: "增持意向", confirmed_increase: "披露确认增持", confirmed_reduction: "披露确认减持",
};
const factors: Record<string, string> = {
  subscriptions: "ETF 申购异常", turnover: "同期成交额异常", against_market: "逆势申购",
  resonance: "产品共振", index_support: "权重与市场背离", premium: "参考净值溢价",
};
const volume: Record<string, string> = {
  unknown: "待齐", normal: "水平正常", slight: "轻度放量", elevated: "显著放量", high: "高度异常", extreme: "极端异常",
};
const capIssues: Record<string, string> = {
  scope_not_verified: "机构分类或份额口径待核", earlier_named_missing: "前期实名披露待齐",
  earlier_denominator_unknown: "前期份额分母待核", inconsistent_named_units: "实名份额与合计冲突",
};
const cohorts: Record<string, string> = {
  oversold: "普通超跌", subscription: "超跌与异常申购",
  subscription_repair: "超跌、异常申购与企稳", official_repair: "超跌、官方确认增持与企稳",
};

function SourceLink({ report, id }: { report: PolicyCapitalReport; id?: string | null }) {
  const item = report.sources.find((row) => row.id === id);
  return item ? <a href={item.url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-4">
    {item.title}{item.location ? <span className="block text-muted-foreground">{item.location}</span> : null}
  </a> : <span className="text-muted-foreground">—</span>;
}

export function CapitalOverview({ report, sample }: { report: PolicyCapitalReport; sample: boolean }) {
  const data = report.context;
  const tracked = new Set(report.funds.filter((fund) => fund.role === "monitor").map((fund) => fund.symbol));
  const volumeRows = report.anomalies.filter((row) => tracked.has(row.symbol) && row.rvol != null);
  const history: HistoryDataset = {
    name: "宽基 ETF 合计", description: "当前政策资金报告保存的逐日估算净申购", frequency: "日线",
    points: metricPoints(report.flow_history, (row) => row.day, (row) => ({ amount: reportNumber(row.cny) }),
      (row) => `有效产品 ${row.observed}／${row.expected}`),
  };
  const flow = (label: string, value: string) =>
    <MetricHistoryButton subject={history} metric={{ key: "amount", label, unit: "amount", chart: "bar" }}>{value}</MetricHistoryButton>;
  const rows: [string, React.ReactNode][] = [
    ["估算净申购（亿元）", flow("逐日估算净申购", yi(report.total?.cny))],
    ["近五日累计（亿元）", flow("累计净申购对应的逐日金额", yi(report.total?.cumulative5_cny))],
    ["干预迹象评分", fmt(report.score)],
    ["显著放量 / 覆盖", `${volumeRows.filter((row) => (row.rvol ?? 0) >= 2).length} / ${volumeRows.length}`],
    ["指数 / 全市场个股中位数", `${ratio(data.large_return)} / ${ratio(data.stock_median)}`],
    ["上涨广度 / 五日变化", `${ratio(data.breadth)} / ${ratio(data.breadth_change5)}`],
    [report.mode === "intraday" ? "放量覆盖" : "申购覆盖",
      ({ broad: "大小盘共振", large: "大盘为主", non_large: "中小盘或成长为主", none: "暂无显著变化" })[data.support_scope as "broad" | "large" | "non_large" | "none"] ?? "待齐"],
    ["市场修复反馈", ({ improving: "改善", deteriorating: "走弱", mixed: "方向未统一", unknown: "待齐" })[data.market_repair as "improving" | "deteriorating" | "mixed" | "unknown"]],
  ];
  return <Card>
    <CardHeader>
      <div className="flex flex-wrap items-center gap-2"><CardTitle asChild><h2>市场研判</h2></CardTitle>
        <Badge variant="outline">{states[report.state]}</Badge></div>
      <CardDescription>{sample ? "公开报告历史样本 · " : "本人导入资料 · "}{report.mode === "intraday" ? "盘中研判" : "盘后研判"} · 截至 {formatChinaDateTime(report.as_of)}（北京时间）</CardDescription>
    </CardHeader>
    <CardContent className="flex flex-col gap-4">
      <dl className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{rows.map(([label, value]) => <div key={label}>
        <dt className="text-sm text-muted-foreground">{label}</dt><dd className="text-lg font-semibold tabular-nums">{value}</dd>
      </div>)}</dl>
      <div className="flex flex-wrap gap-2">{report.evidence_states.filter((item) => item !== "data_insufficient")
        .map((item) => <Badge key={item} variant="secondary">{states[item]}</Badge>)}</div>
      <details><summary className="cursor-pointer text-sm font-medium">展开评分与覆盖</summary>
        <Table aria-label="政策资金评分因子">
          <TableCaption>评分衡量行为相似度。官方公告独立记录。</TableCaption>
          <TableHeader><TableRow><TableHead>因子</TableHead><TableHead>权重</TableHead><TableHead>分值</TableHead><TableHead>有效 / 应有</TableHead></TableRow></TableHeader>
          <TableBody>{report.factors.map((item) => <TableRow key={item.code}>
            <TableCell>{factors[item.code]}</TableCell><TableCell>{item.weight}%</TableCell>
            <TableCell>{fmt(item.points)}</TableCell><TableCell>{item.observed} / {item.expected}</TableCell>
          </TableRow>)}</TableBody>
        </Table>
      </details>
    </CardContent>
  </Card>;
}

export function CapitalFlows({ report }: { report: PolicyCapitalReport }) {
  const mapped = new Map(report.flows.map((row) => [row.symbol, row]));
  const anomalies = new Map(report.anomalies.map((row) => [row.symbol, row]));
  return <Card>
    <CardHeader><CardTitle asChild><h2>宽基 ETF 申赎与分钟异动</h2></CardTitle>
      <CardDescription>申赎金额按份额变化乘以单位净值估算，反映全体持有人。盘中使用最近一个已收盘交易日的基金份额。</CardDescription></CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-4">
      {report.flow_history.some((row) => row.cny != null) ? <FlowChart rows={report.flow_history} /> : null}
      {report.groups.length ? <Table aria-label="宽基 ETF 分组流向" className="tabular-nums">
        <TableHeader><TableRow>{["指数", "份额覆盖", "日净申购（亿元）", "五日累计（亿元）"].map((label) => <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{report.groups.map((item) => <TableRow key={item.index}>
          <TableCell>{item.index}</TableCell><TableCell>{item.observed} / {item.expected}</TableCell>
          <TableCell>{yi(item.cny)}</TableCell><TableCell>{yi(item.cumulative5_cny)}</TableCell>
        </TableRow>)}</TableBody>
      </Table> : null}
      {report.funds.length ? <Table aria-label="ETF 份额与分钟异常" className="tabular-nums">
        <TableHeader><TableRow>{["产品", "份额日 / 份额变化（亿份）", "1／3／5 日（亿元）", "20／60 日（亿元）",
          "相对规模 / 历史分位", "净值 / 规模变化（亿元）", "同期成交额 / 溢价"].map((label) => <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{report.funds.map((fund) => {
          const flow = mapped.get(fund.symbol);
          const minute = anomalies.get(fund.symbol);
          return <TableRow key={fund.symbol}>
            <TableCell><Link href={`/market/instruments?kind=fund&symbol=${encodeURIComponent(fund.symbol)}`}
              className="font-medium underline underline-offset-4">{fund.name}</Link>
              <span className="block text-muted-foreground">{fund.symbol} · {fund.index}{fund.role === "control" ? " · 对照" : ""}</span></TableCell>
            <TableCell>{flow?.day ?? "—"} / {yi(flow?.delta_units)}
              {flow?.issue ? <span className="block text-muted-foreground">{flowIssues[flow.issue]}</span> : null}</TableCell>
            <TableCell>{[1, 3, 5].map((days) => yi(flow?.windows_cny?.[String(days)])).join(" / ")}</TableCell>
            <TableCell>{[20, 60].map((days) => yi(flow?.windows_cny?.[String(days)])).join(" / ")}</TableCell>
            <TableCell>{ratio(flow?.relative_size)} / {ratio(flow?.percentile)}</TableCell>
            <TableCell>{ratio(flow?.nav_return)} / {yi(flow?.assets_change_cny)}</TableCell>
            <TableCell>{fmt(minute?.rvol)} / {ratio(minute?.premium)}<span className="block text-muted-foreground">
              {minute ? volume[minute.volume_state] : "待齐"} · {minute?.history ?? 0} / 20 个历史同分钟</span>
              {minute?.observed_at ? <span className="block text-muted-foreground">{formatChinaDateTime(minute.observed_at)}</span> : null}</TableCell>
          </TableRow>;
        })}</TableBody>
      </Table> : <EmptyState title="该时点暂无可用的 ETF 数据">请导入带交易日历和来源说明的 ETF 名单。</EmptyState>}
    </CardContent>
  </Card>;
}

export function CapitalHoldings({ report }: { report: PolicyCapitalReport }) {
  const id = useId();
  const [scope, setScope] = useState("all");
  const [search, setSearch] = useState("");
  const term = search.trim().toLowerCase();
  const matches = (value: string) => value.toLowerCase().includes(term);
  const holdings = report.holdings.filter(({ observation }) =>
    (scope === "all" || observation.scope === scope) &&
    matches([observation.symbol, observation.holder, observation.industry].join(" ")),
  );
  const caps = scope === "all" || scope === "listed_etf" ? report.bounds.filter((row) => matches(row.cap.symbol)) : [];
  const distribution = report.exposures.filter((row) =>
    (scope === "all" || row.scope === scope) && (!term || matches(row.entity) || matches(row.bucket)),
  );
  return <Card>
    <CardHeader><CardTitle asChild><h2>实名持仓与披露区间</h2></CardTitle>
      <CardDescription>按报告期展示持有量。减少下限适用于同一产品、指定主体和可比口径。</CardDescription></CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-4">
      <FieldGroup className="grid gap-3 sm:grid-cols-2">
        <Field><FieldLabel htmlFor={`${id}-scope`}>持仓口径</FieldLabel>
          <Select value={scope} onValueChange={setScope}><SelectTrigger id={`${id}-scope`} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup><SelectItem value="all">全部口径</SelectItem>
              {Object.entries(scopeNames).map(([key, label]) => <SelectItem key={key} value={key}>{label}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
        <Field><FieldLabel htmlFor={`${id}-search`}>证券、股东或行业</FieldLabel>
          <Input id={`${id}-search`} value={search} onChange={(event) => setSearch(event.target.value)} />
        </Field>
      </FieldGroup>
      {caps.length ? <Table aria-label="ETF 持仓区间">
        <TableHeader><TableRow>{["证券与报告期", "前期实名（亿份）", "后期区间（亿份）", "至少减少（亿份）", "依据"].map((label) =>
          <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{caps.map(({ cap, issue, earlier_named_units, lower_units, upper_units, minimum_reduction, named_source_ids }) =>
          <TableRow key={`${cap.symbol}-${cap.report_on}-${cap.earlier_on}-${cap.entity_ids.join("-")}`}>
            <TableCell>{cap.symbol}<span className="block text-muted-foreground">{cap.earlier_on} 至 {cap.report_on}</span>
              <span className="block text-muted-foreground">{cap.excludes_link_fund ? "机构口径剔除单列联接基金" : "机构口径包含联接基金"}</span></TableCell>
            <TableCell>{yi(earlier_named_units)}</TableCell><TableCell>{yi(lower_units)} ～ {yi(upper_units)}</TableCell>
            <TableCell className="font-semibold tabular-nums">{issue ? capIssues[issue] : yi(minimum_reduction)}</TableCell>
            <TableCell className="whitespace-normal"><SourceLink report={report} id={cap.source_id} />
              {named_source_ids.filter((source) => source !== cap.source_id).map((source) => <div key={source} className="mt-1"><SourceLink report={report} id={source} /></div>)}
            </TableCell>
          </TableRow>)}</TableBody>
      </Table> : null}
      {distribution.length ? <details>
        <summary className="cursor-pointer text-sm font-medium">查看主体、行业与指数分布</summary>
        <Table aria-label="实名持仓分布">
          <TableCaption>按报告期、主体、持仓口径与用途分组。占比以同组已录入且可比的完整参考金额为分母。</TableCaption>
          <TableHeader><TableRow>{["主体", "报告期与口径", "行业或指数", "估值覆盖", "参考金额（亿元）", "同组占比"].map((label) =>
            <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
          <TableBody>{distribution.slice(0, 100).map((row) => <TableRow
            key={`${row.report_on}-${row.scope}-${row.entity}-${row.purpose}-${row.bucket}`}>
            <TableCell>{row.entity}</TableCell><TableCell>{row.report_on} · {scopeNames[row.scope]} · {purposeNames[row.purpose]}</TableCell>
            <TableCell>{row.bucket}</TableCell><TableCell>{row.valued} / {row.securities}</TableCell>
            <TableCell>{yi(row.value_cny)}</TableCell>
            <TableCell>{ratio(row.share_of_disclosed)}
              {row.share_of_disclosed == null ? null : <div aria-hidden="true" className="mt-1 h-1 w-28 rounded-full bg-muted">
                <div className="h-full rounded-full bg-primary/70" style={{ width: `${row.share_of_disclosed * 100}%` }} /></div>}
            </TableCell>
          </TableRow>)}</TableBody>
        </Table>
      </details> : null}
      {holdings.length ? <Table aria-label="实名持仓明细">
        <TableHeader><TableRow>{["证券 / 行业", "实名持有人", "报告期 / 可知时间", "持有量 / 占比", "参考金额（亿元）", "用途与变化", "原始披露"].map((label) =>
          <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{holdings.slice(0, 100).map(({ observation: o, ratio: weight, change, delta_units, market_value, entity_id }) => {
          const related = report.holdings.filter(({ observation, entity_id: entity }) =>
            observation.symbol === o.symbol && observation.scope === o.scope && observation.purpose === o.purpose &&
            (entity_id ? entity === entity_id : observation.holder === o.holder));
          const subject: HistoryDataset = {
            name: `${o.symbol} · ${o.holder}`, description: `同主体与同披露口径 · ${scopeNames[o.scope]}`, frequency: "报告期",
            points: metricPoints(related, (row) => row.observation.report_on, (row) => ({
              units: reportNumber(row.observation.units), weight: row.ratio, value: reportNumber(row.market_value),
            }), (row) => `可知时间 ${formatChinaDateTime(row.observation.known_at)}`),
          };
          return <TableRow key={`${o.symbol}-${o.scope}-${o.report_on}-${o.holder}`}>
            <TableCell>{o.symbol}<span className="block text-muted-foreground">{o.industry ?? scopeNames[o.scope]}</span></TableCell>
            <TableCell>{o.holder}{entity_id ? null : <span className="block text-muted-foreground">主体待核</span>}</TableCell>
            <TableCell>{o.report_on}<span className="block text-muted-foreground">{formatChinaDateTime(o.known_at)}</span></TableCell>
            <TableCell className="tabular-nums"><MetricHistoryButton subject={subject} metric={{ key: "units", label: o.scope === "listed_etf" ? "持有份额" : "持股数量", unit: "count", chart: "points" }}>
                {yi(o.units)} {o.scope === "listed_etf" ? "亿份" : "亿股"}
              </MetricHistoryButton> · <MetricHistoryButton subject={subject} metric={{ key: "weight", label: "披露持有占比", unit: "percent", chart: "points" }}>
                {ratio(weight)}
              </MetricHistoryButton>
              {weight == null ? null : <div aria-hidden="true" className="mt-1 h-1 w-28 rounded-full bg-muted"><div className="h-full rounded-full bg-primary/70" style={{ width: `${weight * 100}%` }} /></div>}
            </TableCell>
            <TableCell><MetricHistoryButton subject={subject} metric={{ key: "value", label: "披露持仓参考金额", unit: "amount", chart: "points" }}>{yi(market_value)}</MetricHistoryButton>{o.valuation_basis ? <span className="block text-muted-foreground">{o.valuation_basis === "nav" ? "按单位净值估算" : "按收盘价估算"}</span> : null}</TableCell>
            <TableCell>{purposeNames[o.purpose]}<span className="block text-muted-foreground">{changes[change]}{delta_units == null ? "" : ` · ${fmt(delta_units)}`}</span></TableCell>
            <TableCell className="whitespace-normal"><SourceLink report={report} id={o.source_id} /></TableCell>
          </TableRow>;
        })}</TableBody>
      </Table> : <EmptyState title="暂无符合条件的实名披露">可更换筛选条件或导入披露资料。</EmptyState>}
      {holdings.length > 100 ? <p className="text-sm text-muted-foreground">展示最近的 100 条记录。完整数据可从截面下载。</p> : null}
    </CardContent>
  </Card>;
}

export function CapitalEvidence({ report }: { report: PolicyCapitalReport }) {
  return <Card>
    <CardHeader><CardTitle asChild><h2>官方公告与资料来源</h2></CardTitle></CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-4">
      {report.events.length ? <Table aria-label="稳市公告时间线">
        <TableHeader><TableRow>{["事件", "披露类别", "可知时点", "来源"].map((label) => <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{report.events.map((event) => <TableRow key={event.id}>
          <TableCell>{event.title}</TableCell><TableCell><Badge variant="outline">{eventKinds[event.kind]}</Badge></TableCell>
          <TableCell>{formatChinaDateTime(event.known_at)}</TableCell><TableCell className="whitespace-normal"><SourceLink report={report} id={event.source_id} /></TableCell>
        </TableRow>)}</TableBody>
      </Table> : <EmptyState title="截至所选时点，暂无可确认的官方事件" />}
      <dl className="grid gap-3 text-sm sm:grid-cols-2">{report.sources.map((source) => <div key={source.id}>
        <dt><SourceLink report={report} id={source.id} /></dt>
        <dd className="text-muted-foreground">披露 {formatChinaDateTime(source.published_at)} · 可知 {formatChinaDateTime(source.available_at)}</dd>
      </div>)}</dl>
    </CardContent>
  </Card>;
}

export function CapitalStudy({ report }: { report: PolicyCapitalReport }) {
  const id = useId();
  const [horizon, setHorizon] = useState("5");
  return <Card>
    <CardHeader><CardTitle asChild><h2>超跌修复对照</h2></CardTitle>
      <CardDescription>从信号后的下一交易日开盘观察 {report.benchmark_symbol} 的基准路径。成本情景采用 {report.round_trip_bps} 个基点的往返成本。</CardDescription></CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-4">
      {report.study.length ? <>
        <Field className="max-w-52"><FieldLabel htmlFor={id}>持有窗口</FieldLabel>
          <Select value={horizon} onValueChange={setHorizon}><SelectTrigger id={id} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>{[1, 5, 10, 20, 60].map((days) =>
              <SelectItem key={days} value={String(days)}>{days} 个交易日</SelectItem>)}</SelectGroup></SelectContent>
          </Select>
        </Field>
        <Table aria-label="修复事件基准表现" className="tabular-nums">
          <TableHeader><TableRow>{["事件组", "有效 / 形成", "均值 / 中位数", "10%／90% 分位", "胜率 / 盈亏比", "平均最大不利变动", "成本情景"].map((label) =>
            <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
          <TableBody>{report.study.filter((row) => row.horizon === Number(horizon)).map((row) =>
            <TableRow key={row.cohort}><TableCell>{cohorts[row.cohort]}</TableCell><TableCell>{row.complete} / {row.signals}</TableCell>
              <TableCell>{ratio(row.mean_return)} / {ratio(row.median_return)}</TableCell><TableCell>{ratio(row.p10_return)} / {ratio(row.p90_return)}</TableCell>
              <TableCell>{ratio(row.win_rate)} / {fmt(row.payoff_ratio)}</TableCell><TableCell>{ratio(row.mean_adverse)}</TableCell><TableCell>{ratio(row.mean_after_cost)}</TableCell>
            </TableRow>)}</TableBody>
        </Table>
        <p className="text-sm text-muted-foreground">组别可以重叠。样本不足的结果留空，基准路径用于研究对照。</p>
      </> : <EmptyState title="暂无事件研究结果">在盘后资料中登记研究起点、指数日线和连续交易日历。</EmptyState>}
    </CardContent>
  </Card>;
}
