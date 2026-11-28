import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { SentimentReplayRead, SentimentStudyDetail } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

export const phases = { ice: "低迷", repair: "修复", ferment: "发酵", climax: "高潮", retreat: "退潮", mixed: "混合" };
const eventStates = {
  unverified: "尚未核实", awaiting_feedback: "等候完整会话反馈", observing: "观察中", spreading: "正在扩散",
  negative_feedback: "负反馈", falsified: "已证伪", exhausted: "事件观察已结束", fundamental_review: "转基本面研究（A）",
};
const phaseEvidence: Record<string, string> = {
  negative_feedback: "活跃股负反馈", limit_down_rising: "跌停率上升", relay_weak: "接力转弱",
  limit_up_low: "涨停率处于低位", limit_down_high: "跌停率处于高位", limit_up_high: "涨停率处于高位",
  theme_concentrated: "题材交易集中", limit_down_falling: "跌停率下降", limit_up_rising: "涨停率上升",
  active_feedback_up: "昨日强势股反馈改善", theme_spreading: "题材活跃家数增加",
};
const gates: Record<string, string> = {
  risk: "系统性风险", liquidity: "流动性", relative_strength: "相对强度", repair: "低迷后修复",
  theme_persistence: "题材持续性", public_event: "当时已公开事件", spread: "题材扩散", positive_feedback: "后续正反馈",
};
const variants: Record<string, string> = {
  strength_only: "仅短期相对强度", repair: "加入情绪修复", public_event: "公开事件基线", with_spread: "加入题材扩散", full: "完整方案",
};
const status: Record<string, string> = {
  pending: "等待会话", closed: "已完成模拟", blocked: "未成交", queue_unverified: "排队成交未核实",
  missing_minute: "缺分钟盘口", missing_rules: "制度待核对", corporate_action: "权益处理待核对",
  missing_mark: "缺每日结算原价", cancelled: "入场前事件已变更", entry_blocked: "入场受阻",
  exit_blocked: "退出受阻", filled: "已成交", partial: "部分成交",
};
const reasons: Record<string, string> = {
  suspended: "停牌", minute_unavailable: "没有计划分钟的可知盘口", missing_queue: "缺限价队列证据",
  limit_queue_model: "限价排队观察", no_opposite_size: "无可见对手份额",
  event_invalidated_before_entry: "事件在入场前被证伪、终止或转基本面研究",
  systemic_risk: "系统性风险", event_finished: "事件证伪、消退或转基本面研究", negative_feedback: "情绪退潮",
};
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const pct = (value: number | string | null | undefined) => value == null ? "待齐" : percent.format(Number(value));
const fmt = (value: number | string | null | undefined) => value == null ? "—" : number.format(Number(value));

export function SentimentMeasures({ result }: { result: SentimentStudyDetail["result"] }) {
  const row = result.latest;
  const values = [
    ["分组覆盖率", pct(row.coverage)], ["涨停率 / 历史分位", `${pct(row.up_rate)} / ${pct(row.up_percentile)}`],
    ["跌停率 / 历史分位", `${pct(row.down_rate)} / ${pct(row.down_percentile)}`], ["炸板率", pct(row.failed_rate)],
    ["连板晋级率", pct(row.promotion_rate)], ["昨日涨停组今收收益", pct(row.sealed_next_return)],
    ["昨日强势组今收收益", pct(row.active_return)], ["昨日强势组隔夜开盘收益", pct(row.opening_feedback)],
    ["强势组高开低走 / 高开家数", `${pct(row.high_open_fade)} / ${row.high_open_count}`],
    ["强势组极端亏损 / 跌停", `${pct(row.severe_loss)} / ${pct(row.active_limit_down)}`],
    ["活跃交易题材覆盖 / 集中度", `${pct(row.theme_coverage)} / ${fmt(row.theme_hhi)}`],
  ];
  return <>
    <div className="flex flex-wrap items-center gap-2">
      <Badge variant="outline">{row.phase ? phases[row.phase] : "状态待齐"}</Badge>
      <span className="text-muted-foreground">{row.phase_evidence.map((code) => phaseEvidence[code] ?? code).join("、")}</span>
    </div>
    <dl className="grid gap-3 sm:grid-cols-2">{values.map(([label, value]) =>
      <div key={label}><dt className="text-muted-foreground">{label}</dt><dd className="tabular-nums">{value}</dd></div>)}</dl>
    <p className="text-muted-foreground">历史母集 {row.universe ?? "待齐"} 只 · 有效 {row.eligible} 只 · 停牌 {row.suspended} 只 · 晋级可核验 {row.promotion_eligible} 只 · 晋级待齐 {row.promotion_unavailable} 只</p>
    <details><summary className="cursor-pointer font-medium">近期情绪会话</summary>
      <Table aria-label="近期历史分组情绪">
        <TableCaption>次日反馈来自前一交易日已冻结的强势组、涨停组。</TableCaption>
        <TableHeader><TableRow>{["会话", "有效家数", "涨停 / 跌停", "炸板", "情绪状态"].map((name) =>
          <TableHead key={name}>{name}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{result.observations.slice(-25).reverse().map((item) => <TableRow key={item.day}>
          <TableCell>{item.day}</TableCell><TableCell>{item.eligible}</TableCell>
          <TableCell>{pct(item.up_rate)} / {pct(item.down_rate)}</TableCell><TableCell>{pct(item.failed_rate)}</TableCell>
          <TableCell>{item.phase ? phases[item.phase] : "待齐"}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </details>
    {row.themes.length ? <details><summary className="cursor-pointer font-medium">题材扩散与集中度</summary>
      <Table aria-label="题材扩散"><TableHeader><TableRow>{["题材", "有效 / 已知成分", "昨日 / 今日活跃", "活跃成交份额", "盘中收益中位数"].map((label) =>
        <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{row.themes.map((item) => <TableRow key={item.theme}>
          <TableCell>{item.theme}</TableCell><TableCell>{item.observed_members} / {item.known_members}</TableCell>
          <TableCell>{item.active_previous ?? "—"} / {item.active_members}</TableCell>
          <TableCell>{pct(item.share)}</TableCell><TableCell>{pct(item.median_intraday)}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </details> : null}
  </>;
}

export function SentimentTimeline({ result, events, project }: {
  result: SentimentStudyDetail["result"]; events: NonNullable<SentimentStudyDetail["plan"]["snapshot"]["events"]>; project: string;
}) {
  return <Table aria-label="短线公开事件时间线">
    <TableCaption>盘中公开事件的日线反馈从下一完整会话开始。</TableCaption>
    <TableHeader><TableRow>{["事件 / 题材", "发生 / 首次公开", "初始反馈", "最新扩散", "状态与来源"].map((label) =>
      <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
    <TableBody>{result.events.map((item) => {
      const revisions = events.filter((row) => row.event_id === item.event_id)
        .sort((a, b) => Date.parse(a.known_at) - Date.parse(b.known_at));
      return <TableRow key={item.event_id}>
        <TableCell>{item.event_id}<span className="block text-muted-foreground">{item.theme}</span></TableCell>
        <TableCell>{formatChinaDateTime(item.occurred_at)}<span className="block">{formatChinaDateTime(item.first_public_at)}</span></TableCell>
        <TableCell>{item.initial_feedback_on ?? "待齐"}<span className="block">{pct(item.initial_median_intraday)} · {item.initial_active ?? "—"} 只</span></TableCell>
        <TableCell>{item.latest_feedback_on ?? "待齐"}<span className="block">{item.latest_active ?? "—"} 只 · 增量 {item.excess_active ?? "—"} 只</span>
          <span className="block text-muted-foreground">成交份额 {pct(item.latest_share)} · 盘中 {pct(item.latest_median_intraday)}</span>
        </TableCell>
        <TableCell className="whitespace-normal"><Badge variant="outline">{eventStates[item.state]}</Badge>
          {item.ended_on ? <span className="block">结束于 {item.ended_on}</span> : null}
          <details className="mt-1"><summary className="cursor-pointer">判断与修订</summary>{revisions.map((row) =>
            <div className="mt-1 text-muted-foreground" key={row.known_at}>
              <span className="block">{formatChinaDateTime(row.known_at)} · {row.rationale}</span>
              <Link className="underline underline-offset-4" href={`/research/projects/${project}?evidence=${row.evidence_id}#evidence`}>核对来源</Link>
            </div>)}</details>
        </TableCell>
      </TableRow>;
    })}
    {!result.events.length ? <TableRow><TableCell colSpan={5}>当前切片没有可知的公开事件。</TableCell></TableRow> : null}</TableBody>
  </Table>;
}

export function SentimentCandidates({ result }: { result: SentimentStudyDetail["result"] }) {
  const relevant = result.candidates.filter((row) => Object.values(row.variants).some((value) => value === true));
  return <Table aria-label="短线实验候选">
    <TableHeader><TableRow>{["证券", "相对强度 / 成交额（元）", "题材 / 事件", "通过方案与计划观察"].map((label) =>
      <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
    <TableBody>{relevant.map((row) => <TableRow key={row.symbol}>
      <TableCell>{row.symbol}</TableCell><TableCell>{pct(row.relative_strength)} / {fmt(row.turnover_yuan)}</TableCell>
      <TableCell>{row.themes.join("、") || "—"}<span className="block text-muted-foreground">{row.event_id ?? ""}</span></TableCell>
      <TableCell>{Object.entries(row.variants).filter(([, value]) => value).map(([key]) => variants[key]).join("、")}
        {row.signal_at ? <span className="block">{row.planned_open_at ? formatChinaDateTime(row.planned_open_at) : "后续会话待齐"}</span> : null}
        <span className="block text-muted-foreground">{Object.entries(row.gates).filter(([, value]) => value !== true)
          .map(([key, value]) => `${gates[key] ?? key}${value == null ? "待齐" : "未满足"}`).join("、")}</span>
      </TableCell>
    </TableRow>)}
    {!relevant.length ? <TableRow><TableCell colSpan={4}>当前截面暂无符合实验规则的候选。</TableCell></TableRow> : null}</TableBody>
  </Table>;
}

export function SentimentReplayTables({ result, horizon, variant }: {
  result: Pick<SentimentReplayRead, "comparisons" | "outcomes">; horizon: number; variant: string;
}) {
  const rows = result.outcomes.filter((row) => row.variant === variant && row.executions.some((fill) => fill.entry));
  return <>
    <Table aria-label="短线成本后对照">
      <TableCaption>用每笔独立研究资金计量。均值计入已确定的现金结果，未知成交单列。</TableCaption>
      <TableHeader><TableRow>{["方案", "母集 / 尝试", "已入场 / 已清仓", "现金 / 未结", "平均净收益", "隔夜反馈", "配对净收益差"].map((label) =>
        <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
      <TableBody>{result.comparisons.filter((item) => item.horizon === horizon).map((row) => <TableRow key={row.variant}>
        <TableCell>{variants[row.variant]}</TableCell><TableCell>{row.population} / {row.attempted}</TableCell>
        <TableCell>{row.entered} / {row.completed}</TableCell><TableCell>{row.cash} / {row.unresolved}</TableCell>
        <TableCell>{pct(row.net_mean)}</TableCell><TableCell>{pct(row.overnight_mean)}
          <span className="block text-muted-foreground">{row.overnight_negative} / {row.overnight_count} 笔负反馈</span>
        </TableCell><TableCell>{pct(row.net_difference)} {row.reference_variant ? <span className="block text-muted-foreground">
          对比{variants[row.reference_variant]} · {row.paired_count} 对</span> : null}</TableCell>
      </TableRow>)}</TableBody>
    </Table>
    <Table aria-label="定时纸面订单">
      <TableCaption>触及买入涨停或卖出跌停时，排队资料用于显示可观察容量，成交研判单列。</TableCaption>
      <TableHeader><TableRow>{["证券 / 方向", "计划时点", "报价 / 可见股数", "队列证据", "模拟成交 / 状态", "未结与费用"].map((label) =>
        <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
      <TableBody>{rows.flatMap((row) => {
        const fill = row.executions.find((item) => item.horizon === horizon);
        if (!fill) return [];
        return [fill.entry, fill.exit].filter((entry) => entry != null).map((order) =>
          <TableRow key={`${row.symbol}-${order.side}`}>
            <TableCell>{row.symbol} · {order.side === "buy" ? "买入" : "卖出"}</TableCell>
            <TableCell>{formatChinaDateTime(order.at)}</TableCell><TableCell>{fmt(order.price)} / {fmt(order.visible)}
              {order.quote_source ? <span className="block text-muted-foreground">{order.quote_source}</span> : null}</TableCell>
            <TableCell>{order.ahead == null ? "—" : <>排在前方 {order.ahead} 股 · 同价成交 {order.traded} 股
              <span className="block text-muted-foreground">前方撤单 {order.cancellations} 股 · 保守容量 {fmt(order.possible_after_queue)} 股</span>
              <span className="block text-muted-foreground">{order.queue_source} · {formatChinaDateTime(order.queue_through)}</span></>}</TableCell>
            <TableCell>{order.filled} / {order.requested} 股 · {status[order.status] ?? "待核对"}
              {order.reason ? <span className="block text-muted-foreground">{reasons[order.reason] ?? order.reason}</span> : null}</TableCell>
            <TableCell>余 {fill.remaining} 股 · 费 {fmt(fill.fees)} 元
              {row.exit_reason ? <span className="block text-muted-foreground">{reasons[row.exit_reason]}</span> : null}</TableCell>
          </TableRow>);
      })}
      {!rows.length ? <TableRow><TableCell colSpan={6}>所选方案暂无计划订单。</TableCell></TableRow> : null}</TableBody>
    </Table>
  </>;
}
