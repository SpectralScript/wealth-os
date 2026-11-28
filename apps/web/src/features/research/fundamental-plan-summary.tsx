import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import type { ResearchHypothesis } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { chainLabels, confirmationLabels, dimensionLabels, exitLabels, industryPhases } from "./fundamental-plan-fields";

const states = { collecting: "待补证据", contested: "待复核反方证据", paper_tracking: "纸面跟踪", research_review: "待人工研究复核" };
const linkStates = { supported: "有支持事实", contested: "有反方证据", pending: "待补事实" };
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero" });
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const metric = (value: string | number | null | undefined, format = percent) => value == null ? "待齐" : format.format(Number(value));

export function FundamentalPlanSummary({ item, projectUrl }: { item: ResearchHypothesis; projectUrl: string }) {
  const plan = item.fundamental_plan;
  const review = item.fundamental_review;
  if (!plan || !review) return null;
  const earnings = item.earnings_event;
  const quality = item.operating_quality;
  const evidence = (identifier: string, label: string) => <Link className="underline underline-offset-4" href={`${projectUrl}?evidence=${identifier}#evidence`}>{label}</Link>;
  return <section aria-label="基本面研究" className="flex min-w-0 flex-col gap-3 border-t border-border pt-3 text-sm">
    <div className="flex flex-wrap items-center gap-2">
      <h4 className="font-semibold">{plan.mode === "A1" ? `${plan.experiment} · ${review.method}` : `A2 · ${review.method}`}</h4>
      <Badge variant={review.state === "contested" ? "destructive" : "outline"}>{states[review.state]}</Badge>
    </div>
    <p className="text-muted-foreground">研究截止 {formatChinaDateTime(plan.as_of)}（北京时间）</p>
    {review.blockers.length ? <ul className="flex flex-col gap-1 text-muted-foreground">{review.blockers.map((reason) => <li key={reason}>{reason}</li>)}</ul> : null}
    {plan.mode === "A1" && earnings ? <>
      <dl className="grid gap-x-5 gap-y-2 sm:grid-cols-2">
        <Metric title="证券与报告期" value={`${plan.symbol} · ${plan.period}`} />
        <Metric title="行业对照" value={plan.industry_benchmark} />
        <Metric title="首次实质披露" value={earnings.first_disclosure_id ?? "待核实"} />
        <Metric title="首次披露可知时间（北京时间）" value={earnings.event_available_at ? formatChinaDateTime(earnings.event_available_at) : "待核实"} />
        <Metric title="同一报告期后续披露" value={`${earnings.later_material_disclosures} 条`} />
        <Metric title={earnings.surprise_basis === "alternate_scale" ? "盈利预期差（替代分母）" : "盈利预期差"} value={metric(earnings.surprise)} />
        <Metric title="SUE 与事前历史窗" value={`${metric(earnings.sue, decimal)} · ${earnings.sue_observations} 个季度`} />
        <Metric title="同期可投股票池 SUE 前 20%" value={`${earnings.top_sue_quintile == null ? "待核对" : earnings.top_sue_quintile ? "已进入" : "未进入"}${earnings.cohort_size ? ` · ${earnings.cohort_size} 只证券` : ""}`} />
        <Metric title="同财年盈利预测调整" value={metric(earnings.forecast_revision)} />
        <Metric title="公告异常隔夜收益" value={metric(earnings.abnormal_overnight)} />
        <Metric title="首个完整交易日行业超额" value={metric(earnings.reaction_excess_return)} />
        <Metric title="下一模拟观察会话（北京时间）" value={earnings.next_session_open_at ? formatChinaDateTime(earnings.next_session_open_at) : "待确认"} />
        {Object.entries(earnings.feedback_car).map(([day, value]) => <Metric key={day} title={`反应日起 ${day} 日 CAR`} value={metric(value)} />)}
      </dl>
      <div className="flex flex-wrap gap-3">{plan.disclosures.map((entry) => <span key={entry.disclosure_id}>
        {evidence(entry.evidence_id, entry.disclosure_id === earnings.first_disclosure_id ? "查看首次披露事实" : "查看披露事实")}
      </span>)}</div>
      {quality ? <details>
        <summary className="cursor-pointer font-medium">盈利质量核对</summary>
        <dl className="mt-2 grid gap-2 sm:grid-cols-2">
          <Metric title="经营现金流与净利润之比" value={metric(quality.cash_flow_to_profit)} />
          <Metric title="扣非净利润（元）" value={metric(quality.recurring_profit, decimal)} />
          <Metric title="应收账款增长" value={metric(quality.receivables_growth)} />
          <Metric title="存货增长" value={metric(quality.inventory_growth)} />
          <Metric title="毛利率变化" value={metric(quality.gross_margin_change)} />
          <Metric title="ROIC 变化" value={metric(quality.roic_change)} />
        </dl>
      </details> : null}
      {earnings.holding_windows?.length ? <p className="text-muted-foreground">持有实验使用 {earnings.holding_windows.join("、")} 个交易日，实际成交在回测中核对。</p> : null}
    </> : null}
    {plan.mode === "A2" ? <>
      <dl><Metric title="产业生命周期" value={plan.industry_phase ? industryPhases[plan.industry_phase] : "待判断"} /></dl>
      <ol className="divide-y">{Object.entries(chainLabels).map(([key, title]) => {
        const row = plan.links?.[key];
        const status = review.links?.[key] ?? "pending";
        return <li key={key} className="py-2">
          <div className="flex flex-wrap items-center gap-2"><span className="font-medium">{title}</span><Badge variant="outline">{linkStates[status]}</Badge></div>
          {row ? <p className="my-1 whitespace-pre-wrap break-words text-muted-foreground">{row.measurement}</p> : null}
          <div className="flex flex-wrap gap-3">{row?.support_id ? evidence(row.support_id, "查看支持事实") : null}
            {row?.oppose_id ? evidence(row.oppose_id, "查看反方证据") : null}</div>
        </li>;
      })}</ol>
      {(plan.confirmations ?? []).map((row) => <p key={row.metric}>{evidence(row.evidence_id, confirmationLabels[row.metric])}</p>)}
      <details>
        <summary className="cursor-pointer font-medium">研究维度与持有退出条件</summary>
        <dl className="mt-2 grid gap-2 sm:grid-cols-2">{Object.entries(dimensionLabels).map(([key, label]) => (
          <Metric key={key} title={label} value={plan.dimensions?.[key] ?? "待填写"} />
        ))}{Object.entries(exitLabels).map(([key, label]) => (
          <Metric key={key} title={label} value={plan.exit_rules?.[key] ?? "待填写"} />
        ))}</dl>
      </details>
    </> : null}
  </section>;
}

function Metric({ title, value }: { title: string; value: string }) {
  return <div className="min-w-0"><dt className="text-muted-foreground">{title}</dt>
    <dd className="whitespace-pre-wrap break-words tabular-nums">{value}</dd></div>;
}
