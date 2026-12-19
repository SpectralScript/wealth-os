import { PagedItems } from "@/components/ui/paged-items";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import { fetchRotationStudy, type RotationReview, type RotationStudyDetail } from "@/lib/api/research-judgments";

import type { JudgmentAccess } from "./research-evidence";
import { downloadResearchJson } from "./research-download";
import { rotationHoldingReasons, rotationHoldingStates, rotationStates, rotationStudyReasons } from "./rotation-decision-labels";
import { rotationConfirmations, rotationVersions } from "./rotation-plan-fields";
import { RotationReplay } from "./rotation-replay";

const RotationTrendChart = dynamic(
  () => import("./rotation-trend-chart").then((module) => module.RotationTrendChart),
  { ssr: false },
);

const productReasons: Record<string, string> = { unavailable: "时点或资料待齐", unmapped_index: "当时无有效指数映射",
  product_type: "并非境内股票行业 ETF", not_listed: "当时未上市或已退市", not_tradeable: "不可交易",
  liquidity: "成交额不足", tracking: "跟踪误差偏高", premium: "折溢价异常",
  listing_history: "上市未满 60 日或待核", index_history: "指数历史少于 120 日或待核", fund_size: "基金规模不足 2 亿元或待核" };
const sectorReasons: Record<string, string> = { unavailable: "当时不可用", missing_factors: "缺少因子", absolute_trend: "绝对趋势未转正",
  relative_trend: "相对动量未转正", sector_risk: "行业风险未放行", no_product: "无合格 ETF", exposure_overlap: "敞口重叠",
  fundamentals: "景气弱化", breadth: "广度不足", missing_exposure: "重合度或相关性待核",
  below_ma20: "收盘未站上 20 日均线", overextended: "价格偏离超过 3 倍 ATR", right_confirmation: "右侧形态未确认", rank_cutoff: "未进入候选名次" };
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const pct = (value: number | null | undefined) => value == null ? "待齐" : percent.format(value);
const reasons = (values: readonly string[], labels: Record<string, string>) => values.map((key) => labels[key] ?? "待复核").join("、");

export function SectorRotationSummary({ access, versionId, review }: {
  access: JudgmentAccess; versionId: string; review: RotationReview;
}) {
  const [open, setOpen] = useState(false);
  const query = useQuery({
    queryKey: ["sector-rotation-study", access.owner, access.id, versionId],
    queryFn: ({ signal }) => fetchRotationStudy(access.token, access.id, versionId, signal),
    enabled: open, retry: false,
  });
  return <section className="flex min-w-0 flex-col gap-3 border-t border-border pt-3 text-sm" aria-label="行业 ETF 轮动">
    <InlineGroup><h4 className="font-semibold">{strategyDisplayCode(review.version)} · {rotationVersions[review.version]}</h4>
      <Badge variant={review.state === "source_unavailable" ? "destructive" : "outline"}>{rotationStates[review.state]}</Badge>
      <span className="text-muted-foreground">{review.trade_date} · {review.scope === "industry" ? "一级行业" : "产业专题"}</span>
    </InlineGroup>
    <InlineGroup align="stretch">
      <Button variant="outline" size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "收起轮动对照" : "查看轮动对照"}</Button>
      <Button asChild variant="outline" size="sm"><Link href={`/research/projects/${access.id}?evidence=${review.evidence_id}#evidence`}>查看快照来源</Link></Button>
    </InlineGroup>
    {open ? <>
      {query.isPending ? <LoadingState>正在读取研究快照</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.data ? <>
        <Button className="w-fit" variant="outline" size="sm" type="button"
          onClick={() => downloadResearchJson(`sector-rotation-${query.data.result.trade_date}.json`, query.data)}>下载快照和对照结果</Button>
        <SectorRotationDetail study={query.data} sourceUnavailable={review.state === "source_unavailable"} />
        {access.canManage && review.state !== "source_unavailable" && query.data.review.state !== "source_unavailable"
          ? <RotationReplay access={access} versionId={versionId} study={query.data} /> : null}
      </> : null}
    </> : null}
  </section>;
}

export function SectorRotationDetail({ study, sourceUnavailable }: { study: RotationStudyDetail; sourceUnavailable?: boolean }) {
  const [selected, setSelected] = useState(study.review.version);
  const [chartSector, setChartSector] = useState("");
  const section = useId();
  const result = study.result.versions.find((row) => row.version === selected);
  if (!result) return null;
  const policy = study.plan.policy;
  const core = policy?.profile === "b_core";
  const market = study.result.market;
  const buffered = ["B-V6", "B-V7", "B-V8"].includes(selected);
  const weighted = selected === "B-V8" && policy?.allocation === "inverse_volatility";
  const paths = study.result.trend_paths;
  const trendSectors = paths ? result.sectors.filter((row) => paths[row.code]?.length >= 2) : [];
  const chart = trendSectors.find((row) => row.code === chartSector);
  const unavailable = sourceUnavailable || study.review.state === "source_unavailable";
  return <ContentLayout>
    {unavailable ? <Alert><AlertDescription>来源当前不可用，以下为已冻结的历史记录。请核对来源后再继续研究。</AlertDescription></Alert> : null}
    <Field>
      <FieldLabel htmlFor={section}>对照版本</FieldLabel>
      <Select value={selected} onValueChange={(value) => setSelected(value as typeof selected)}>
        <SelectTrigger id={section} className="w-full sm:max-w-sm"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>{study.result.versions.map(({ version }) => <SelectItem key={version} value={version}>{strategyDisplayCode(version)} · {rotationVersions[version]}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </Field>
    <p className="text-muted-foreground">
      {core ? "行业轮动核心口径" : "历史轮动"} · 基准 {study.result.benchmark}{study.result.benchmark_basis === "total_return" ? "（全收益）" : ""}
      {policy?.entry_count ? ` · 前 ${policy.entry_count} 名进入` : ""}
      {policy?.rebalance_sessions ? ` · 每 ${policy.rebalance_sessions} 个交易日调整` : ""}
      {buffered && policy?.exit_rank ? ` · 前 ${policy.exit_rank} 名保留` : ""}
      {core && policy.confirmation && policy.confirmation !== "none" ? ` · ${rotationConfirmations[policy.confirmation]}` : ""}
    </p>
    {market ? <FactGrid columns={4} className="gap-3">
      <div><dt>市场广度</dt><dd className="tabular-nums">{pct(market.breadth20)}</dd></div>
      <div><dt>上涨行业 / 有收益数据</dt><dd className="tabular-nums">{market.positive_sectors} / {market.observed_sectors}</dd></div>
      <div><dt>20 日行业离散度</dt><dd className="tabular-nums">{pct(market.dispersion20)}</dd></div>
      <div><dt>行业排名相关</dt><dd className="tabular-nums">{market.rank_stability == null ? "待齐" : number.format(market.rank_stability)}</dd></div>
    </FactGrid> : null}
    <InlineGroup role="status">
      <Badge variant="outline">{unavailable ? `冻结时 · ${rotationStates[result.state]}` : rotationStates[result.state]}</Badge>
      <span>{result.market_veto === true ? "系统性风险否决新增" : result.market_veto == null ? "市场风险待核对" : result.rebalance_due ? "到达调整日" : "尚未到调整日"}</span>
      {result.blockers?.length ? <span className="text-muted-foreground">{reasons(result.blockers, rotationStudyReasons)}</span> : null}
    </InlineGroup>
    {Object.keys(result.targets).length ? <div><h5 className="font-semibold">{weighted ? "逆波动率研究候选" : "等权研究候选"}</h5>
      <ul className="mt-1 flex flex-wrap gap-2">{Object.entries(result.targets).map(([symbol, weight]) => <li key={symbol}><Badge variant="secondary">{symbol} · {pct(weight)}</Badge></li>)}</ul></div> : null}
    <PagedItems items={result.sectors} label="行业评分与准入">{(visible) => (
      <Table aria-label="行业评分与准入" className="text-sm">
        <TableCaption>{core ? "相对收益按行业与基准的累计价格比计算。" : "绝对动量和相对收益按对数口径展示。"}</TableCaption>
        <TableColumns columns={["名次", "行业与主指数", "AM20", "RS20", "RS60", "Slope20", ...(core ? ["Breadth20", "偏离（ATR）"] : []), "得分与准入"]} />
        <TableBody>{visible.map((row) => <TableRow key={row.code}>
          <TableCell>{row.rank ?? "—"}</TableCell><TableCell>{row.name}<span className="block text-muted-foreground">{row.index ?? "待核对"}</span></TableCell>
          <TableCell className="tabular-nums">{pct(core ? row.absolute20 : row.absolute_log20)}</TableCell><TableCell className="tabular-nums">{pct(core ? row.relative20 : row.relative_log20)}</TableCell>
          <TableCell className="tabular-nums">{pct(core ? row.relative60 : row.relative_log60)}</TableCell><TableCell className="tabular-nums">{row.slope20 == null ? "待齐" : number.format(row.slope20)}</TableCell>
          {core ? <><TableCell className="tabular-nums">{pct(row.breadth20)}</TableCell>
            <TableCell className="tabular-nums">{row.extension == null ? "待齐" : number.format(row.extension)}</TableCell></> : null}
          <TableCell>{row.score == null ? "—" : number.format(row.score)}{row.blockers.length ? <span className="block text-muted-foreground">{reasons(row.blockers, sectorReasons)}</span> : null}
            {row.rule_codes?.length ? <span className="block font-mono text-xs text-muted-foreground">{row.rule_codes.join(" · ")}</span> : null}
            {Object.keys(row.groups).length ? <details><summary>因子组百分位</summary><FactorGroups groups={row.groups} /></details> : null}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    )}</PagedItems>
    {trendSectors.length ? <Field>
      <FieldLabel htmlFor={`${section}-trend`}>行业与基准走势</FieldLabel>
      <Select value={chart?.code ?? ""} onValueChange={setChartSector}>
        <SelectTrigger id={`${section}-trend`} className="w-full sm:max-w-sm"><SelectValue placeholder="选择行业" /></SelectTrigger>
        <SelectContent><SelectGroup>{trendSectors.map((row) => <SelectItem key={row.code} value={row.code}>{row.name}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
      {chart && paths ? <RotationTrendChart points={paths[chart.code]} industry={chart.name} benchmark={study.result.benchmark} /> : null}
    </Field> : null}
    {result.holdings.length ? <div><h5 className="font-semibold">已有模拟头寸</h5><ul className="mt-2 flex flex-col gap-2">{result.holdings.map((row) => (
      <li key={row.symbol} className="flex flex-wrap items-center gap-2"><span>{row.symbol}</span><Badge variant="outline">{rotationHoldingStates[row.state]}</Badge>{reasons(row.reasons, rotationHoldingReasons)}</li>
    ))}</ul></div> : null}
    <details>
      <summary className="cursor-pointer font-medium">ETF 映射与产品核对</summary>
      {study.result.products.length ? <PagedItems items={study.result.products} label="产品核对">{(visible) => (
        <Table aria-label="ETF 映射与产品核对">
          <TableColumns columns={["基金", "跟踪指数", "敞口分组", "日均成交额（元）", ...(core ? ["规模（元）", "上市 / 指数历史（交易日）"] : []), "跟踪误差", "折溢价", "核对结果"]} />
          <TableBody>{visible.map((item) => <TableRow key={item.symbol}>
            <TableCell>{item.name}<span className="block text-muted-foreground">{item.symbol}</span></TableCell><TableCell>{item.index ?? "待齐"}</TableCell>
            <TableCell>{item.exposure_group ?? "待齐"}</TableCell><TableCell className="tabular-nums">{item.amount20 == null ? "待齐" : number.format(item.amount20)}</TableCell>
            {core ? <><TableCell className="tabular-nums">{item.aum == null ? "待齐" : number.format(item.aum)}</TableCell>
              <TableCell className="tabular-nums">{item.listing_sessions ?? "待齐"} / {item.index_sessions ?? "待齐"}</TableCell></> : null}
            <TableCell className="tabular-nums">{pct(item.tracking_error)}</TableCell><TableCell className="tabular-nums">{pct(item.premium)}</TableCell>
            <TableCell>{item.blockers.length ? reasons(item.blockers, productReasons) : "符合产品过滤"}</TableCell>
          </TableRow>)}</TableBody>
        </Table>
      )}</PagedItems> : <p className="mt-2 text-muted-foreground">这份快照尚未关联 ETF 产品。</p>}
    </details>
  </ContentLayout>;
}

function FactorGroups({ groups }: { groups: Record<string, number> }) {
  const labels: Record<string, string> = { momentum: "动量", fundamentals: "景气", behavior: "行为", breadth: "广度" };
  return <ul className="flex flex-col gap-1">{Object.entries(groups).map(([key, value]) => <li key={key}>{labels[key]} {pct(value)}</li>)}</ul>;
}
