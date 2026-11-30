"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState } from "react";

import { Fact } from "@/components/ui/fact-grid";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import { Textarea } from "@/components/ui/textarea";
import { MetricHistoryButton, type HistoryDataset, type HistoryMetric } from "@/features/metrics/metric-history";
import { metricPoints, reportNumber } from "@/features/metrics/metric-history-data";
import { createRequestId } from "@/lib/api/core";
import { approvePortfolioRiskException, type PortfolioRiskRead } from "@/lib/api/portfolio-risks";
import { formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";

import type { OpenApiSchemas } from "@/types/openapi.generated";

const percentage = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 4 });
export const percent = (value: string | number) => percentage.format(Number(value));
const coverage = { ready: "计算完成", partial: "数据不完整", pending: "等待平台计算", failed: "计算未完成" };
const decision = { blocked: "审核未通过", review_required: "超出阈值待复核", within_limits: "在风险限额内", exception_active: "例外有效" };

export function PortfolioRiskResult({ report, earlier, token, canApprove, onApproved }: {
  report: PortfolioRiskRead; earlier?: OpenApiSchemas["PortfolioRiskListEntry"][]; token: string; canApprove: boolean; onApproved: (report: PortfolioRiskRead) => void;
}) {
  const request = report.inputs.request;
  const snapshots: OpenApiSchemas["PortfolioRiskListEntry"][] = [
    { ...report, history_metrics: report.technical, history_exposures: report.inputs.exposures },
    ...(earlier ?? []).filter((item) => item.id !== report.id),
  ];
  const source: HistoryDataset = {
    name: "账户固定风险", description: "已载入的历史评估，按各版本的估值日期标注", frequency: "研究窗口",
    points: metricPoints(snapshots, (row) => todayChinaIsoDate(new Date(row.valued_at)), (row) => ({
      volatility: row.history_metrics?.annualized_volatility,
      var: row.history_metrics?.daily_var_95, shortfall: row.history_metrics?.daily_expected_shortfall_95,
      ...Object.fromEntries(Object.entries(row.history_metrics?.variance_contributions ?? {})
        .map(([key, value]) => [`variance:${key}`, value])),
      ...Object.fromEntries((row.history_exposures ?? []).flatMap((entry) => [
        [`weight:${entry.instrument_id}`, reportNumber(entry.weight)],
        [`value:${entry.instrument_id}`, reportNumber(entry.market_value)],
      ])),
    }), (row) => `${formatChinaDateTime(row.valued_at)} · 评估 ${row.id.slice(0, 8)}`),
  };
  const view = (key: string, label: string, value: string, comparison?: HistoryMetric) =>
    <MetricHistoryButton subject={source} metric={{ key, label, unit: "percent", chart: "points" }} comparison={comparison}>{value}</MetricHistoryButton>;
  const params = new URLSearchParams({ portfolio: request.portfolio_id, account: request.account_id });
  return <Card id="risk-assessment">
    <CardHeader>
      <div className="flex flex-wrap items-center gap-2">
        <CardTitle asChild><h2>固定风险记录</h2></CardTitle>
        <Badge variant="outline">{coverage[report.coverage]}</Badge>
      </div>
      <CardDescription>{formatChinaDateTime(report.valued_at)} · 20 个交易日收益 · 未复权收盘价</CardDescription>
    </CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-5">
      {report.inputs.blocker && <p role="status">{report.inputs.blocker.message}</p>}
      {!report.is_current && <p role="status">这份评估对应的账本版本已失效。可查看历史结果，后续操作需重新评估。</p>}
      {report.coverage === "pending" && <p aria-live="polite">正在等待平台 Worker 返回技术风险结果。</p>}
      {report.coverage === "failed" && <p role="status">技术计算缺少可用结果，请查看运行状态。</p>}
      <section className="flex flex-col gap-3" aria-label="估值暴露">
        <h3 className="font-medium">估值暴露</h3>
        <dl className="grid gap-3 sm:grid-cols-3">
          {report.inputs.exposures.map((exposure) => <Fact key={exposure.instrument_id}
            label={exposure.symbol} value={view(`weight:${exposure.instrument_id}`, `${exposure.symbol}权重`, `${percent(exposure.weight)} · ${exposure.market_value} CNY`, { key: `value:${exposure.instrument_id}`, label: `${exposure.symbol}市值`, unit: "money", chart: "points" })} />)}
        </dl>
      </section>
      <Separator />
      <section className="flex flex-col gap-3" aria-label="技术风险">
        <h3 className="font-medium">技术风险</h3>
        {report.technical ? <>
          <dl className="grid gap-3 sm:grid-cols-3">
            <Fact label="年化波动率" value={view("volatility", "年化波动率", percent(report.technical.annualized_volatility))} />
            <Fact label="日度 95% VaR" value={view("var", "日度 95% 风险价值 VaR", percent(report.technical.daily_var_95))} />
            <Fact label="日度 95% 预期损失" value={view("shortfall", "日度 95% 预期损失", percent(report.technical.daily_expected_shortfall_95))} />
          </dl>
          <dl className="grid gap-3 sm:grid-cols-3" aria-label="方差贡献">
            {report.inputs.exposures.map((exposure) => <Fact key={exposure.instrument_id}
              label={`${exposure.symbol} 方差贡献`} value={view(`variance:${exposure.instrument_id}`, `${exposure.symbol}方差贡献`, percent(report.technical!.variance_contributions[exposure.instrument_id]))} />)}
          </dl>
          <p className="text-xs text-muted-foreground">按 252 日年化。现金按零波动处理，VaR 和预期损失采用正态假设。</p>
        </> : <p className="text-sm text-muted-foreground">波动率、VaR 与方差贡献暂不可用。</p>}
      </section>
      <Separator />
      <section className="flex flex-col gap-3" aria-label="业务阈值与例外">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="font-medium">业务阈值与例外</h3>
          <Badge variant={report.decision === "blocked" ? "destructive" : "secondary"}>{decision[report.decision]}</Badge>
        </div>
        <dl className="grid gap-3 sm:grid-cols-2">
          <Fact label="单证券权重上限" value={percent(request.limits.single_security_weight)} />
          <Fact label="年化波动率上限" value={percent(request.limits.annualized_volatility)} />
        </dl>
        {report.breaches.length > 0 && <ul aria-label="超限项" className="flex flex-col gap-2 text-sm">
          {report.breaches.map((breach) => <li key={breach.instrument_id ?? breach.metric}>
            {breach.metric === "annualized_volatility" ? "年化波动率" : report.inputs.exposures.find((row) => row.instrument_id === breach.instrument_id)?.symbol}
            {" · "}{percent(breach.observed)} 超出 {percent(breach.limit)}
          </li>)}
        </ul>}
        {report.exception && <dl className="grid gap-3 sm:grid-cols-2">
          <Fact label="最新例外理由" value={report.exception.reason} />
          <Fact label="例外到期时间" value={formatChinaDateTime(report.exception.expires_at)} />
        </dl>}
        {report.decision === "review_required" && (canApprove ?
          <ExceptionForm key={report.id} token={token} report={report} onApproved={onApproved} /> :
          <p className="text-sm text-muted-foreground">例外批准需要管理员权限。</p>)}
      </section>
      {report.inputs.history && <>
        <Separator />
        <dl className="grid gap-3 sm:grid-cols-2" aria-label="固定风险来源">
          <Fact label="固定交易日历" value={report.inputs.history.calendar.version_id} />
          <Fact label="固定日行情" value={report.inputs.history.prices.version_id} />
          {report.inputs.history.sessions.length > 0 && <Fact label="收盘窗口" value={`${report.inputs.history.sessions[0]} 至 ${report.inputs.history.sessions.at(-1)}`} />}
          {report.result_hash && <Fact label="技术结果摘要" value={report.result_hash} />}
        </dl>
      </>}
      <div className="flex flex-wrap gap-2">
        <Button asChild variant="outline" size="sm"><Link href={`/portfolio/performance?${params}&valuation=${report.valuation_id}`}>查看固定估值</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href={`/risk/simulations?${params}&valuation=${report.valuation_id}`}>用该估值做风控模拟</Link></Button>
        {report.run_id && <Button asChild variant="outline" size="sm"><Link href={`/tasks/runs?runId=${report.run_id}#run-detail`}>查看风险运行</Link></Button>}
        {(report.decision === "within_limits" || report.decision === "exception_active") &&
          <Button asChild variant="outline" size="sm"><Link href={`/decisions/proposals?${params}&risk=${report.id}`}>比较调整方案</Link></Button>}
        <Button asChild variant="outline" size="sm"><Link href={`/risk/exceptions?${params}&assessment=${report.id}`}>例外固定链接</Link></Button>
      </div>
    </CardContent>
  </Card>;
}

function ExceptionForm({ token, report, onApproved }: {
  token: string; report: PortfolioRiskRead; onApproved: (report: PortfolioRiskRead) => void;
}) {
  const [reason, setReason] = useState("");
  const [days, setDays] = useState("");
  const key = useRef<string | null>(null);
  const request = report.inputs.request;
  const approve = useMutation({
    mutationFn: () => {
      key.current ??= createRequestId();
      return approvePortfolioRiskException(token, request.portfolio_id, request.account_id, report.id,
        { reason: reason.trim(), duration_days: Number(days), result_hash: report.result_hash! }, key.current);
    },
    onSuccess: onApproved,
  });
  const valid = reason.trim().length > 0 && /^\d{1,2}$/.test(days) && Number(days) >= 1 && Number(days) <= 30;
  return <form className="flex flex-col gap-3" onSubmit={(event) => {
    event.preventDefault();
    if (valid && !approve.isPending && report.result_hash) approve.mutate();
  }}>
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      <Field><FieldLabel htmlFor="risk-exception-reason">例外理由</FieldLabel>
        <Textarea id="risk-exception-reason" value={reason} maxLength={1000} disabled={approve.isPending}
          onChange={(event) => { setReason(event.target.value); key.current = null; }} />
      </Field>
      <Field><FieldLabel htmlFor="risk-exception-days">有效天数</FieldLabel>
        <Input id="risk-exception-days" value={days} inputMode="numeric" placeholder="1–30 天" maxLength={2}
          disabled={approve.isPending} onChange={(event) => { setDays(event.target.value); key.current = null; }} />
      </Field>
    </FieldGroup>
    <div><Button type="submit" disabled={!valid || approve.isPending}>{approve.isPending ? "正在保存…" : "批准限期例外"}</Button></div>
    {approve.isError && <ApiErrorAlert error={approve.error} />}
  </form>;
}
