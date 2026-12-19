import { useStockLabel } from "@/features/market/stock-label";
import { ActionLink } from "@/components/layout/action-link";
import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { MetricHistoryButton, type HistoryDataset, type HistoryMetric } from "@/features/metrics/metric-history";
import { metricPoints, reportNumber } from "@/features/metrics/metric-history-data";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import type { ResearchHypothesis } from "@/lib/api/research-judgments";
import { formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";

import { a1Methods, a2Methods, chainLabels, confirmationLabels, dimensionLabels, exitLabels, industryPhases } from "./fundamental-plan-fields";
import { companyDimensions, industrialStages, industryDimensions, scenarioNames, trendMetrics } from "./industrial-assessment-fields";

const fundamentalReviewLabels = { collecting: "待补证据", contested: "待复核反方证据", paper_tracking: "纸面跟踪", research_review: "待人工研究复核", risk_warning: "利润保护复核", exit_review: "退出复核" };
const linkStates = { supported: "有支持事实", contested: "有反方证据", pending: "待补事实" };
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero" });
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const metric = (value: string | number | null | undefined, format = percent) => value == null ? "待齐" : format.format(Number(value));

export function FundamentalPlanSummary({ item, projectUrl }: { item: ResearchHypothesis; projectUrl: string }) {
  const stockLabel = useStockLabel();
  const plan = item.fundamental_plan;
  const review = item.fundamental_review;
  if (!plan || !review) return null;
  const earnings = item.earnings_event;
  const quality = item.operating_quality;
  const earningsHistory: HistoryDataset | undefined = plan.mode === "A1" && earnings ? {
    name: plan.symbol, description: "此项基本面研究冻结的证据，按资料可知日显示", frequency: "报告期",
    points: [
      ...metricPoints((plan.quarters ?? []).filter((row) => Date.parse(row.known_at) <= Date.parse(plan.as_of)),
        (row) => todayChinaIsoDate(new Date(row.known_at)), (row) => ({ eps: reportNumber(row.value) }), (row) => row.period),
      ...metricPoints((plan.annual_forecasts ?? []).filter((row) => Date.parse(row.known_at) <= Date.parse(plan.as_of)),
        (row) => todayChinaIsoDate(new Date(row.known_at)), (row) => ({ forecast: reportNumber(row.value) }), (row) => row.period),
      ...metricPoints([{ ...earnings, knownAt: earnings.signal_known_at ?? earnings.event_available_at ?? plan.as_of }],
        (row) => todayChinaIsoDate(new Date(row.knownAt)), (row) => ({ surprise: reportNumber(row.surprise), sue: reportNumber(row.sue) }),
        () => `${plan.period} · 已冻结的公告事件`),
    ],
  } : undefined;
  const history = (key: string, label: string, unit: HistoryMetric["unit"], value: string, comparison?: HistoryMetric) =>
    <MetricHistoryButton subject={earningsHistory ? { ...earningsHistory, points: earningsHistory.points.filter((row) =>
      row.values[key] != null || (comparison && row.values[comparison.key] != null)) } : undefined}
      metric={{ key, label, unit, chart: "points" }} comparison={comparison}>{value}</MetricHistoryButton>;
  const method = plan.mode === "A1"
    ? `${strategyDisplayCode(plan.experiment)} · ${a1Methods[plan.experiment] ?? review.method}`
    : `${strategyLabel(plan.mode)} · ${plan.control.startsWith("A2-") ? `${strategyDisplayCode(plan.control)} · ` : ""}${a2Methods[plan.control] ?? review.method}`;
  const evidence = (identifier: string, label: string) => <Link className="underline underline-offset-4" href={`${projectUrl}?evidence=${identifier}#evidence`}>{label}</Link>;
  return <section aria-label="基本面研究" className="flex min-w-0 flex-col gap-3 border-t border-border pt-3 text-sm">
    <InlineGroup>
      <h4 className="font-semibold">{method}</h4>
      <Badge variant={review.state === "contested" ? "destructive" : "outline"}>{fundamentalReviewLabels[review.state]}</Badge>
    </InlineGroup>
    <p className="text-muted-foreground">研究截止 {formatChinaDateTime(plan.as_of)}（北京时间）</p>
    {review.blockers.length ? <ul className="flex flex-col gap-1 text-muted-foreground">{review.blockers.map((reason) => <li key={reason}>{reason}</li>)}</ul> : null}
    {plan.mode === "A1" && earnings ? <>
      <dl className="grid gap-x-5 gap-y-2 sm:grid-cols-2">
        <Fact label="证券与报告期" value={`${stockLabel(plan.symbol)} · ${plan.period}`} />
        <Fact label="行业对照" value={plan.industry_benchmark} />
        <Fact label="首次实质披露" value={earnings.first_disclosure_id ?? "待核实"} />
        <Fact label="首次披露可知时间（北京时间）" value={earnings.event_available_at ? formatChinaDateTime(earnings.event_available_at) : "待核实"} />
        <Fact label="同一报告期后续披露" value={`${earnings.later_material_disclosures} 条`} />
        <Fact label={earnings.surprise_basis === "alternate_scale" ? "盈利预期差（替代分母）" : "盈利预期差"} value={history("surprise", "本次公告盈利预期差", "percent", metric(earnings.surprise))} />
        <Fact label="SUE 与事前历史窗" value={history("sue", "本次公告标准化盈余惊喜 SUE", "number", `${metric(earnings.sue, decimal)} · ${earnings.sue_observations} 个季度`, { key: "eps", label: "研究登记的季度每股收益", unit: "eps", chart: "points" })} />
        <Fact label="同期可投股票池 SUE 前 20%" value={`${earnings.top_sue_quintile == null ? "待核对" : earnings.top_sue_quintile ? "已进入" : "未进入"}${earnings.cohort_size ? ` · ${earnings.cohort_size} 只证券` : ""}`} />
        <Fact label="同财年盈利预测调整" value={history("forecast", "研究登记的盈利预测快照", "eps", metric(earnings.forecast_revision))} />
        {plan.revision_window ? <>
          <Fact label="30 交易日盈利预测修正（ER30）" value={metric(earnings.forecast_revision_30)} />
          <Fact label="30 交易日预测修正广度（RB30）" value={metric(earnings.revision_breadth_30)} />
        </> : null}
        <Fact label="行业调整的隔夜反应（代理）" value={metric(earnings.abnormal_overnight)} />
        <Fact label="首个完整交易日行业超额" value={metric(earnings.reaction_excess_return)} />
        {plan.confirmation_rule === "post_earnings_v2" ? <>
          <Fact label="价格确认" value={earnings.confirmation_path === "first_session" ? "公告首日强势" : earnings.confirmation_path === "follow_up_breakout" ? "后续突破" : earnings.confirmation === "unconfirmed" ? "窗口内未通过" : "等待确认"} />
          <Fact label="公告隔夜收益" value={metric(earnings.overnight_return)} />
          <Fact label="收盘位置 CLV" value={metric(earnings.close_location, decimal)} />
          <Fact label="成交量／此前 20 日均量" value={metric(earnings.volume_ratio, decimal)} />
        </> : null}
        <Fact label="下一模拟观察会话（北京时间）" value={earnings.next_session_open_at ? formatChinaDateTime(earnings.next_session_open_at) : "待确认"} />
        {Object.entries(earnings.feedback_car).map(([day, value]) => <Fact key={day} label={`反应日起 ${day} 日 CAR`} value={metric(value)} />)}
      </dl>
      <div className="flex flex-wrap gap-3">{plan.disclosures.map((entry) => <span key={entry.disclosure_id}>
        {evidence(entry.evidence_id, entry.disclosure_id === earnings.first_disclosure_id ? "查看首次披露事实" : "查看披露事实")}
      </span>)}</div>
      {quality ? <details>
        <summary className="cursor-pointer font-medium">盈利质量核对</summary>
        <FactGrid columns={2} className="mt-2 gap-2">
          <Fact label="经营现金流与净利润之比" value={metric(quality.cash_flow_to_profit)} />
          <Fact label="扣非净利润（元）" value={metric(quality.recurring_profit, decimal)} />
          <Fact label="应收账款增长" value={metric(quality.receivables_growth)} />
          <Fact label="存货增长" value={metric(quality.inventory_growth)} />
          <Fact label="毛利率变化" value={metric(quality.gross_margin_change)} />
          <Fact label="ROIC 变化" value={metric(quality.roic_change)} />
        </FactGrid>
      </details> : null}
      {earnings.holding_windows?.length ? <p className="text-muted-foreground">持有实验使用 {earnings.holding_windows.join("、")} 个交易日，实际成交在回测中核对。</p> : null}
    </> : null}
    {plan.mode === "A2" ? <>
      {plan.assessment ? <>
        <FactGrid columns={3} className="gap-3">
          <Fact label="产业阶段" value={plan.assessment.stage ? industrialStages[plan.assessment.stage] : "待判断"} />
          <Fact label="产业六维评分（满分 100）" value={metric(item.industrial_assessment?.industry_score, decimal)} />
          <Fact label="公司六维评分（满分 100）" value={metric(item.industrial_assessment?.company_score, decimal)} />
        </FactGrid>
        {item.industrial_assessment?.valuation ? <>
          <Table aria-label="三情景与反向估值">
            <TableColumns columns={["估值情景", "情景股价（元）", "相对参考价", "当前股价隐含 EPS（元）", "隐含 EPS 增幅"]} />
            <TableBody>{(Object.keys(scenarioNames) as Array<keyof typeof scenarioNames>).map((key) => {
              const scenario = item.industrial_assessment?.valuation?.scenarios[key];
              return <TableRow key={key}><TableCell>{scenarioNames[key]}</TableCell><TableCell>{metric(scenario?.price, decimal)}</TableCell>
                <TableCell>{metric(scenario?.relative_change)}</TableCell><TableCell>{metric(scenario?.implied_eps, decimal)}</TableCell>
                <TableCell>{metric(scenario?.implied_eps_growth)}</TableCell></TableRow>;
            })}</TableBody>
          </Table>
          <FactGrid columns={2} className="gap-3"><Fact label="基准上涨空间／悲观下行空间（倍）" value={metric(item.industrial_assessment.valuation.base_to_bear, decimal)} />
            <Fact label="基准情景盈利增长" value={metric(item.industrial_assessment.valuation.base_eps_growth)} /></FactGrid>
          {plan.assessment.valuation?.evidence_id ? evidence(plan.assessment.valuation.evidence_id, "查看估值依据") : null}
        </> : null}
        <details>
          <summary className="cursor-pointer font-medium">评分与右侧确认依据</summary>
          <FactGrid columns={2} className="mt-2 gap-2">
            {[...Object.entries(plan.assessment.industry ?? {}), ...Object.entries(plan.assessment.company ?? {})].map(([key, row]) => <div key={key}>
              <dt>{(key in industryDimensions ? industryDimensions[key as keyof typeof industryDimensions] : companyDimensions[key as keyof typeof companyDimensions])} · {row.level} 分</dt>
              <dd className="break-words text-muted-foreground">{row.measurement} {row.evidence_id ? evidence(row.evidence_id, "查看事实") : null}</dd>
            </div>)}
            {Object.entries(plan.assessment.trend ?? {}).map(([key, row]) => <div key={key}>
              <dt>{trendMetrics[key as keyof typeof trendMetrics]}</dt><dd>{metric(row.value)} · {item.industrial_assessment?.trend_checks?.[key] ? "通过" : "待复核"} · {evidence(row.evidence_id, "查看固定结果")}</dd>
            </div>)}
          </FactGrid>
        </details>
      </> : <dl><Fact label="产业生命周期" value={plan.industry_phase ? industryPhases[plan.industry_phase] : "待判断"} /></dl>}
      <ol className="divide-y">{Object.entries(chainLabels).map(([key, title]) => {
        const row = plan.links?.[key];
        const status = review.links?.[key] ?? "pending";
        return <li key={key} className="py-2">
          <InlineGroup><span className="font-medium">{title}</span><Badge variant="outline">{linkStates[status]}</Badge></InlineGroup>
          {row ? <p className="my-1 whitespace-pre-wrap break-words text-muted-foreground">{row.measurement}</p> : null}
          <div className="flex flex-wrap gap-3">{row?.support_id ? evidence(row.support_id, "查看支持事实") : null}
            {row?.oppose_id ? evidence(row.oppose_id, "查看反方证据") : null}</div>
        </li>;
      })}</ol>
      {(plan.confirmations ?? []).map((row) => <p key={row.metric}>{evidence(row.evidence_id, confirmationLabels[row.metric])}</p>)}
      <details>
        <summary className="cursor-pointer font-medium">研究维度与持有退出条件</summary>
        <FactGrid columns={2} className="mt-2 gap-2">{(!plan.assessment ? Object.entries(dimensionLabels) : []).map(([key, label]) => (
          <Fact key={key} label={label} value={plan.dimensions?.[key] ?? "待填写"} />
        ))}{Object.entries(exitLabels).map(([key, label]) => (
          <Fact key={key} label={label} value={plan.exit_rules?.[key] ?? "待填写"} />
        ))}</FactGrid>
      </details>
      <ActionLink href={`${projectUrl}#holding-studies`}>继续持有与退出实验</ActionLink>
    </> : null}
  </section>;
}
