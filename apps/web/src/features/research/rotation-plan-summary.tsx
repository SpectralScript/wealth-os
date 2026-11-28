import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fetchRotationStudy, type RotationReview, type RotationStudyDetail } from "@/lib/api/research-judgments";

import type { JudgmentAccess } from "./research-evidence";
import { rotationVersions } from "./rotation-plan-fields";
import { RotationReplay } from "./rotation-replay";

const states = { cash: "现金观察", observe: "等待调整日", research: "研究候选", source_unavailable: "来源当前不可用" };
const productReasons: Record<string, string> = { unavailable: "时点或资料待齐", unmapped_index: "当时无有效指数映射",
  product_type: "并非境内股票行业 ETF", not_listed: "当时未上市或已退市", not_tradeable: "不可交易",
  liquidity: "成交额不足", tracking: "跟踪误差偏高", premium: "折溢价异常" };
const sectorReasons: Record<string, string> = { unavailable: "当时不可用", missing_factors: "缺少因子", absolute_trend: "绝对趋势未转正",
  relative_trend: "相对动量未转正", sector_risk: "行业风险未放行", no_product: "无合格 ETF", exposure_overlap: "敞口重叠",
  fundamentals: "景气弱化", breadth: "广度不足" };
const holdingReasons: Record<string, string> = { rank: "跌出名次范围", absolute_trend: "绝对趋势失效", relative_trend: "相对动量失效", fundamentals: "景气恶化",
  breadth: "广度不足", risk: "市场或行业风险否决", product: "产品条件失效", missing_data: "数据待核对" };
const holdingStates = { keep: "继续复核", buffer: "保留在缓冲区", exit_review: "待审核退出", data_review: "待补证据" };
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const pct = (value: number | null) => value == null ? "待齐" : percent.format(value);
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
    <div className="flex flex-wrap items-center gap-2"><h4 className="font-semibold">{review.version} · {rotationVersions[review.version]}</h4>
      <Badge variant={review.state === "source_unavailable" ? "destructive" : "outline"}>{states[review.state]}</Badge>
      <span className="text-muted-foreground">{review.trade_date} · {review.scope === "industry" ? "一级行业" : "产业专题"}</span>
    </div>
    <div className="flex flex-wrap gap-2">
      <Button variant="outline" size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "收起轮动对照" : "查看轮动对照"}</Button>
      <Button asChild variant="outline" size="sm"><Link href={`/research/projects/${access.id}?evidence=${review.evidence_id}#evidence`}>核对截面来源</Link></Button>
    </div>
    {open ? <>
      {query.isPending ? <LoadingState>正在读取冻结截面</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.data ? <>
        <SectorRotationDetail study={query.data} sourceUnavailable={review.state === "source_unavailable"} />
        {access.canManage && review.state !== "source_unavailable" && query.data.review.state !== "source_unavailable"
          ? <RotationReplay access={access} versionId={versionId} study={query.data} /> : null}
      </> : null}
    </> : null}
  </section>;
}

export function SectorRotationDetail({ study, sourceUnavailable }: { study: RotationStudyDetail; sourceUnavailable?: boolean }) {
  const [selected, setSelected] = useState(study.review.version);
  const section = useId();
  const result = study.result.versions.find((row) => row.version === selected);
  if (!result) return null;
  const policy = study.plan.policy;
  const unavailable = sourceUnavailable || study.review.state === "source_unavailable";
  return <div className="flex min-w-0 flex-col gap-4">
    {unavailable ? <Alert><AlertDescription>来源当前不可用，以下为已冻结的历史记录。请核对来源后再继续研究。</AlertDescription></Alert> : null}
    <Field>
      <FieldLabel htmlFor={section}>对照版本</FieldLabel>
      <Select value={selected} onValueChange={(value) => setSelected(value as typeof selected)}>
        <SelectTrigger id={section} className="w-full sm:max-w-sm"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>{study.result.versions.map(({ version }) => <SelectItem key={version} value={version}>{version} · {rotationVersions[version]}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </Field>
    <p className="text-muted-foreground">基准 {study.result.benchmark} · 前 {policy?.entry_count} 名进入 · 每 {policy?.rebalance_sessions} 个交易日调整{selected === "B-V6" ? ` · 前 ${policy?.exit_rank} 名保留` : ""}</p>
    <div role="status" className="flex flex-wrap items-center gap-2">
      <Badge variant="outline">{unavailable ? `冻结时 · ${states[result.state]}` : states[result.state]}</Badge>
      <span>{result.market_veto === true ? "系统性风险否决新增" : result.market_veto == null ? "市场风险待核对" : result.rebalance_due ? "到达调整日" : "尚未到调整日"}</span>
    </div>
    {Object.keys(result.targets).length ? <div><h5 className="font-semibold">等权研究候选</h5>
      <ul className="mt-1 flex flex-wrap gap-2">{Object.entries(result.targets).map(([symbol, weight]) => <li key={symbol}><Badge variant="secondary">{symbol} · {pct(weight)}</Badge></li>)}</ul></div> : null}
    <Table aria-label="行业评分与准入" className="text-sm">
      <TableCaption>绝对动量和相对收益按对数口径展示。</TableCaption>
      <TableHeader><TableRow>{["名次", "行业与主指数", "AM20", "RS20", "RS60", "Slope20", "得分与准入"].map((label) => <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
      <TableBody>{result.sectors.map((row) => <TableRow key={row.code}>
        <TableCell>{row.rank ?? "—"}</TableCell><TableCell>{row.name}<span className="block text-muted-foreground">{row.index ?? "待核对"}</span></TableCell>
        <TableCell className="tabular-nums">{pct(row.absolute_log20)}</TableCell><TableCell className="tabular-nums">{pct(row.relative_log20)}</TableCell>
        <TableCell className="tabular-nums">{pct(row.relative_log60)}</TableCell><TableCell className="tabular-nums">{row.slope20 == null ? "待齐" : number.format(row.slope20)}</TableCell>
        <TableCell>{row.score == null ? "—" : number.format(row.score)}{row.blockers.length ? <span className="block text-muted-foreground">{reasons(row.blockers, sectorReasons)}</span> : null}
          {Object.keys(row.groups).length ? <details><summary>因子组百分位</summary><FactorGroups groups={row.groups} /></details> : null}</TableCell>
      </TableRow>)}</TableBody>
    </Table>
    {result.holdings.length ? <div><h5 className="font-semibold">已有模拟头寸</h5><ul className="mt-2 flex flex-col gap-2">{result.holdings.map((row) => (
      <li key={row.symbol} className="flex flex-wrap items-center gap-2"><span>{row.symbol}</span><Badge variant="outline">{holdingStates[row.state]}</Badge>{reasons(row.reasons, holdingReasons)}</li>
    ))}</ul></div> : null}
    <details>
      <summary className="cursor-pointer font-medium">ETF 映射与产品核对</summary>
      {study.result.products.length ? <Table aria-label="ETF 映射与产品核对">
        <TableHeader><TableRow>{["基金", "跟踪指数", "敞口分组", "日均成交额（元）", "跟踪误差", "折溢价", "核对结果"].map((label) => <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{study.result.products.map((item) => <TableRow key={item.symbol}>
          <TableCell>{item.name}<span className="block text-muted-foreground">{item.symbol}</span></TableCell><TableCell>{item.index ?? "待齐"}</TableCell>
          <TableCell>{item.exposure_group ?? "待齐"}</TableCell><TableCell className="tabular-nums">{item.amount20 == null ? "待齐" : number.format(item.amount20)}</TableCell>
          <TableCell className="tabular-nums">{pct(item.tracking_error)}</TableCell><TableCell className="tabular-nums">{pct(item.premium)}</TableCell>
          <TableCell>{item.blockers.length ? reasons(item.blockers, productReasons) : "符合产品过滤"}</TableCell>
        </TableRow>)}</TableBody>
      </Table> : <p className="mt-2 text-muted-foreground">截面未登记 ETF 产品。</p>}
    </details>
  </div>;
}

function FactorGroups({ groups }: { groups: Record<string, number> }) {
  const labels: Record<string, string> = { momentum: "动量", fundamentals: "景气", behavior: "行为", breadth: "广度" };
  return <ul className="flex flex-col gap-1">{Object.entries(groups).map(([key, value]) => <li key={key}>{labels[key]} {pct(value)}</li>)}</ul>;
}
