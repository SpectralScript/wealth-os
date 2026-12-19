"use client";

import { useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketBoardChoices, MarketBoardInfo } from "./market-board-controls";
import { MarketBoardHeader } from "./market-board-layout";
import { formatMarketExcess, formatMarketPercent } from "./market-monitor-client";

export type UptrendEvaluation = OpenApiSchemas["MarketUptrendEvaluationRead"];
export type UptrendForecast = OpenApiSchemas["UptrendForecast"];
type Check = OpenApiSchemas["UptrendForecastCheck"];

const horizonOptions = [
  { value: "5", label: "5 日" },
  { value: "10", label: "10 日" },
  { value: "20", label: "20 日" },
] as const;
const sources = [
  { value: "replay", label: "历史回放" },
  { value: "recorded", label: "已归档信号" },
] as const;
const reboundSources = [
  { value: "recent", label: "近期回放" },
  ...sources,
] as const;
const groups = {
  all: "全部持续阶段信号", confirmed: "稳涨确认", structure_watch: "结构待确认", pullback: "回踩观察",
  breakout_observation: "首次突破观察", breakout_confirmed: "首次站稳确认",
  rebound_observation: "首次反弹观察", rebound_confirmed: "首次反弹确认",
};
const percent = (value: number | null) => value === null ? "—" : new Intl.NumberFormat("zh-CN", {
  style: "percent", maximumFractionDigits: 1,
}).format(value);
const amount = new Intl.NumberFormat("zh-CN");
const score = (value: number | null) => value === null ? "—" : value.toFixed(3);
const percentagePoints = (value: number | null) => value === null ? "—" : `${(value * 100).toFixed(2)} 个百分点`;

export function UptrendForecastEvidence({ forecasts, breakout = false, rebound = false }: {
  forecasts: readonly UptrendForecast[];
  breakout?: boolean;
  rebound?: boolean;
}) {
  const probabilityLabel = rebound ? "守前低概率" : breakout ? "守箱顶概率" : "稳涨概率";
  return <section className="grid gap-2 border-t border-border pt-2">
    <h4 className="text-xs font-semibold text-muted-foreground">同类样本历史参考</h4>
    {forecasts.length ? <Table aria-label={`个股${probabilityLabel}与预期收益`}
      scrollLabel="滚动查看个股收益估计" density="compact" className="[&_td]:px-2 [&_th]:px-2">
      <TableHeader><TableRow>
        <TableHead scope="col" className="whitespace-nowrap">期限</TableHead>
        <TableHead scope="col" numeric className="whitespace-nowrap">{probabilityLabel}</TableHead>
        <TableHead scope="col" numeric className="whitespace-nowrap">收益估计</TableHead>
        <TableHead scope="col" numeric className="whitespace-nowrap">样本</TableHead>
      </TableRow></TableHeader>
      <TableBody>{forecasts.map((row) => <TableRow key={row.horizon}>
        <TableCell className="whitespace-nowrap">{row.horizon} 日</TableCell>
        <TableCell numeric>{percent(rebound ? row.rebound_low_hold_probability ?? null
          : breakout ? row.box_hold_probability ?? null : row.steady_probability)}</TableCell>
        <TableCell numeric>
          <span className="block whitespace-nowrap">均值 {formatMarketPercent(row.expected_return)}</span>
          {row.median_return != null ? <span className="block whitespace-nowrap text-xs text-muted-foreground">
            中位数 {formatMarketPercent(row.median_return)}
          </span> : null}
          {row.return_p25 != null && row.return_p75 != null
            ? <span className="block whitespace-nowrap text-xs text-muted-foreground">
              {formatMarketPercent(row.return_p25)} 至 {formatMarketPercent(row.return_p75)}
            </span> : null}
          <span className="block whitespace-nowrap text-xs text-muted-foreground">
            超额 <span>{formatMarketExcess(row.expected_excess)}</span>
          </span>
        </TableCell>
        <TableCell numeric className="whitespace-nowrap">
          <span className="block">{amount.format(row.observed)} 个</span>
          <span className="block text-xs text-muted-foreground">{amount.format(row.signal_days)} 个信号日</span>
          {rebound && row.basis === "stage" ? <span className="block text-xs text-muted-foreground">阶段基准</span> : null}
        </TableCell>
      </TableRow>)}</TableBody>
    </Table> : <p className="text-xs text-muted-foreground">该日暂无匹配的历史估计。</p>}
    {forecasts.length ? <p className="text-xs text-muted-foreground">
      {rebound
        ? forecasts.every(row => row.basis === "stage_clearance")
          ? "按反弹阶段和较原低点反弹幅度分组估计。"
          : "标记为阶段基准的期限使用同阶段历史样本。其余期限按离低涨幅分档。"
        : breakout
        ? forecasts.every(row => row.basis === "stage_clearance")
          ? "按信号阶段和收盘高出原箱顶的幅度分组估计。"
          : "同幅度样本不足的周期使用同阶段历史样本。"
        : forecasts.every(row => row.basis === "stage_speed")
          ? "按相同结构和日涨速分组估计。"
          : "同涨速样本不足的周期使用同结构历史样本。"}
      从信号后首个交易日收盘起算。超额对比同期沪深 A 股等权。
      {forecasts.some(row => row.return_p25 != null && row.return_p75 != null)
        ? " 收益区间为同类样本中间 50% 的实际毛收益。" : null}
    </p> : null}
  </section>;
}

export function forecastUseful(check?:Check) {
  return Boolean(check && check.observed>=30 && check.signal_days>=10 && check.brier!=null && check.baseline_brier!=null &&
    check.return_mae!=null && check.baseline_return_mae!=null && check.brier<check.baseline_brier &&
    check.return_mae<check.baseline_return_mae);
}

function ForwardCheck({ check, label, rebound = false }: { check: Check; label?: string; rebound?: boolean }) {
  if (check.brier === null || check.baseline_brier === null ||
      check.return_mae === null || check.baseline_return_mae === null ||
      check.observed < 30 || check.signal_days < 10) {
    return <p className="text-xs text-muted-foreground">
      {label ? `${label} · ` : ""}时间前推检验样本不足，估计仅作历史参考。
    </p>;
  }
  const baseline = rebound ? "同阶段基准" : "全量基准";
  const aboveBaseline = rebound
    ? check.brier > check.baseline_brier || check.return_mae > check.baseline_return_mae
      || check.brier === check.baseline_brier && check.return_mae === check.baseline_return_mae
    : check.brier >= check.baseline_brier || check.return_mae >= check.baseline_return_mae;
  return <p className="text-xs leading-relaxed text-muted-foreground">
    {label ? `${label} · ` : ""}时间前推检验 {amount.format(check.observed)} 个样本 · {amount.format(check.signal_days)} 个信号日 ·
    布里尔分数 {score(check.brier)}（{baseline} {score(check.baseline_brier)}） ·
    收益平均绝对误差 {percentagePoints(check.return_mae)}（{baseline} {percentagePoints(check.baseline_return_mae)}）
    {aboveBaseline ? rebound ? " · 分档未占优，使用阶段基准" : " · 估计仅作历史参考" : ""}
  </p>;
}

export function MarketUptrendEvaluationPanel({ report, pending, error, retry, early = false, breakout = false, rebound = false }: {
  report?: UptrendEvaluation;
  pending: boolean;
  error: Error | null;
  retry: () => void;
  early?: boolean;
  breakout?: boolean;
  rebound?: boolean;
}) {
  const [horizon, setHorizon] = useState<(typeof horizonOptions)[number]["value"]>("10");
  const [selectedSource, setSource] = useState<(typeof reboundSources)[number]["value"]>();
  const uptrend = early ? report?.early : report;
  const reboundReport = rebound ? report?.rebound : undefined;
  const support = rebound ? reboundReport : breakout ? report?.breakout : undefined;
  const recentFrom = reboundReport?.recent_window_from;
  const source = selectedSource === "recorded" || selectedSource === "replay"
    ? selectedSource : recentFrom ? "recent" : "replay";
  const usesSupport = breakout || rebound;
  const series = usesSupport ? support : uptrend;
  const samples = source === "recent" ? reboundReport?.recent_replay : series?.[source];
  const rows = samples?.filter(row => String(row.horizon) === horizon && (!early || row.group === "all")) ?? [];
  const check = uptrend?.checks?.find(row => String(row.horizon) === horizon);
  const timing = early ? report?.early?.timing : undefined;
  const observationCheck = support?.observation_checks.find(row => String(row.horizon) === horizon);
  const confirmationCheck = support?.confirmation_checks.find(row => String(row.horizon) === horizon);
  const title = rebound ? "下跌后回升概率与收益评估" : breakout
    ? "箱体突破概率与收益评估" : early ? "稳涨初期概率与收益评估" : "持续阶段概率与收益评估";
  const tableLabel = rebound ? "下跌后回升收益评估" : breakout ? "箱体突破收益评估" : "稳涨收益评估";
  const settlementHeaders = <>
    <TableHead scope="col" numeric>已结算</TableHead>
    <TableHead scope="col" numeric>到期缺数</TableHead>
    <TableHead scope="col" numeric>待成熟</TableHead>
  </>;
  return <Card className="min-w-0 overflow-hidden">
    <MarketBoardHeader title={title} meta={report?.as_of ? `评估截至 ${report.as_of} · 评估规则版本 ${support?.rule_version ?? report.rule_version}` : undefined}
      actions={<MarketBoardInfo label="评估口径" title={`${tableLabel}口径`} wide>
        <p>信号后首个交易日以收盘价为观察起点，再持有 5、10 或 20 个交易日。同一股票 20 个交易日内重复出现只计一次。</p>
        {rebound ? <>
          <p>从信号次日收盘到持有期结束，每个收盘都高于反弹前固定低点，记为守住前低。全部信号按首次展示结算，观察和确认分别按该阶段第一次出现结算。</p>
          <p>近期回放纳入最近 80 个交易日启动的信号。历史回放覆盖完整可用窗口。</p>
          <p>估计按阶段及离低涨幅分档，分为不足 6%、6% 至不足 12%、至少 12%。分档样本充分，且概率与收益的前推检验均不弱于同阶段基准、至少一项更好时使用分档估计。</p>
        </> : breakout ? <>
          <p>从信号次日收盘到持有期结束，所有收盘都高于首次突破所用的箱顶，记为守住箱顶。全部按首次展示结算，观察和确认分别按该阶段第一次出现结算。</p>
          <p>估计按信号阶段和收盘超出原箱顶的幅度分组。幅度分为不足 1.5%、1.5% 至不足 3%、至少 3%。同组样本不足时使用同阶段样本。</p>
          <p>从观察到确认的间隔按每次箱体突破统计，要求跟踪窗口内行情完整。</p>
        </> : <>
          <p>未来稳涨要求持有期收益为正、最大回撤不超过 6%，净涨幅至少占总绝对价格变动的 20%。</p>
          <p>已结算样本用于估计同结构、同涨速的稳涨概率及收益。样本不足时回退到同结构。涨速分为日均低于 0.25%、0.25% 至未满 0.50%、至少 0.50%。</p>
        </>}
        <p>超额收益对比同期沪深 A 股等权，收益未扣交易成本。</p>
        <p>时间前推检验使用每个信号日当时已结算的数据。概率用布里尔分数衡量，收益用平均绝对误差衡量，两项均越低越好。</p>
        {early ? <p>提前发现只统计未来 20 日行情完整的回放样本。若此前 20 日或当天已命中持续阶段规则，计为持续阶段已识别。</p> : null}
      </MarketBoardInfo>} />
    {error ? <CardContent><ApiErrorAlert error={error} onRetry={retry} /></CardContent>
      : pending ? <CardContent><LoadingState>正在读取收益评估…</LoadingState></CardContent>
        : report?.status !== "ready" || !series ? <CardContent>
          <EmptyState title={report?.status === "unconfigured" ? "行情数据源尚未配置" : "等待盘后评估"}>
            个股扫描和收盘数据就绪后生成评估。
          </EmptyState></CardContent>
          : <CardContent layout="grid" spacing="compact">
            <InlineGroup>
              <MarketBoardChoices label="评估样本" value={source} options={recentFrom ? reboundSources : sources} onChange={setSource} />
              <MarketBoardChoices label="信号后持有期" value={horizon} options={horizonOptions} onChange={setHorizon} />
            </InlineGroup>
            <p className="text-xs text-muted-foreground">
              {source === "recent" ? `近期信号 ${recentFrom} 至 ${report.as_of}`
                : source === "replay" ? `行情回放 ${report.window_from} 至 ${report.as_of} · 有效交易日 ${report.available_sessions}/${report.history_sessions}`
                : `已归档 ${series.archived_sessions} 个交易日 · 待成熟样本按收盘日逐日结算`}
            </p>
            {source === "replay" && timing?.observed ? <p className="text-xs text-muted-foreground">
              {amount.format(timing.observed)} 个初期样本有完整 20 日跟踪 ·
              持续阶段随后识别 {amount.format(timing.detected_later)} 个
              {timing.median_lead_sessions != null ? `，中位提前 ${timing.median_lead_sessions} 个交易日` : ""} ·
              持续阶段已经识别 {amount.format(timing.already_detected)} 个
            </p> : null}
            {source === "replay" && support?.timing.observed ? <p className="text-xs text-muted-foreground">
              {amount.format(support.timing.observed)} 个首次观察信号有完整跟踪 ·
              五日内确认 {amount.format(support.timing.confirmed)} 个
              {support.timing.median_confirmation_lag != null
                ? ` · 由观察到确认的中位间隔 ${support.timing.median_confirmation_lag} 个交易日` : ""}
            </p> : null}
            <Table aria-label={tableLabel} scrollLabel={`滚动查看${tableLabel}`} className="min-w-max" density="compact">
              <TableHeader><TableRow>
                <TableHead scope="col">信号结构</TableHead>
                {!rebound ? settlementHeaders : null}
                <TableHead scope="col" numeric>{rebound ? "守前低率" : breakout ? "守箱顶率" : "稳涨率"}</TableHead>
                {breakout ? <TableHead scope="col" numeric>正收益率</TableHead> : null}
                <TableHead scope="col" numeric>平均收益</TableHead>
                {rebound ? <TableHead scope="col" numeric>正收益率</TableHead> : null}
                <TableHead scope="col" numeric>平均超额</TableHead>
                <TableHead scope="col" numeric>最大回撤中位数</TableHead>
                {rebound ? settlementHeaders : null}
              </TableRow></TableHeader>
              <TableBody>{rows.map(row => {
                const settlementCells = <>
                  <TableCell numeric>{amount.format(row.observed)}</TableCell>
                  <TableCell numeric>{amount.format(row.mature - row.observed)}</TableCell>
                  <TableCell numeric>{amount.format(row.events - row.mature)}</TableCell>
                </>;
                const positiveRate = <TableCell numeric>{percent(row.positive_rate)}</TableCell>;
                return <TableRow key={row.group}>
                  <TableCell>{early ? "全部稳涨初期信号" : usesSupport && row.group === "all" ? "全部首次信号" : groups[row.group]}</TableCell>
                  {!rebound ? settlementCells : null}
                  <TableCell numeric>{percent(rebound ? row.rebound_low_hold_rate ?? null
                    : breakout ? row.box_hold_rate ?? null : row.steady_rate)}</TableCell>
                  {breakout ? positiveRate : null}
                  <TableCell numeric>{formatMarketPercent(row.mean_return)}</TableCell>
                  {rebound ? positiveRate : null}
                  <TableCell numeric>{formatMarketExcess(row.mean_excess)}</TableCell>
                  <TableCell numeric>{percent(row.median_drawdown)}</TableCell>
                  {rebound ? settlementCells : null}
                </TableRow>;
              })}</TableBody>
            </Table>
            {source === "replay" ? <>
              {!usesSupport && check ? <ForwardCheck check={check} /> : null}
              {observationCheck ? <ForwardCheck label={rebound ? "首次反弹观察" : "首次突破观察"} check={observationCheck} rebound={Boolean(recentFrom)} /> : null}
              {confirmationCheck ? <ForwardCheck label={rebound ? "首次反弹确认" : "首次站稳确认"} check={confirmationCheck} rebound={Boolean(recentFrom)} /> : null}
            </> : null}
          </CardContent>}
  </Card>;
}
