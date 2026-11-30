import { useMutation } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { businessNumberLabel } from "@/lib/business-number";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { replayLeadingStudy, type LeadingReplayInput, type LeadingReplayRead, type LeadingStudyDetail } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { downloadResearchJson } from "./research-download";
import type { JudgmentAccess } from "./research-evidence";

const maxSize = 10_000_000;
const pct = (value: number | string | null | undefined) => value == null ? "待齐" : percent.format(Number(value));
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero" });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const variants: Record<string, string> = { raw: "原始动量", residual: "行业内残差动量", residual_sector: "加入主线过滤", c1_origin: "突破日记录",
  c1_heat_unfiltered: "突破日记录（无过热上限）", c3_heat_unfiltered: "趋势加速（无过热上限）", c1_confirmed: "等待连续确认", c2_wait: "等待回踩修复",
  sector_equal: "主线行业等权事件", raw_sector: "主线内原始动量", c1_early: `${strategyLabel("C1")} · 初始风险与早期反馈`,
  c1_protected: `${strategyLabel("C1")} · 持有保护`, rm_q1: businessNumberLabel("RM-Q", 1, "残差动量最低组"), rm_q2: businessNumberLabel("RM-Q", 2, "残差动量次低组"), rm_q3: businessNumberLabel("RM-Q", 3, "残差动量中间组"), rm_q4: businessNumberLabel("RM-Q", 4, "残差动量次高组"), rm_q5: businessNumberLabel("RM-Q", 5, "残差动量最高组"),
  C1: strategyLabel("C1"), C2: strategyLabel("C2"), C3: strategyLabel("C3"), low: "较低", middle: "中等", high: "较高", extreme: "极端" };
const groupNames: Record<string, string> = Object.fromEntries(["C1", "C3"].flatMap((shape) =>
  ["low", "middle", "high", "extreme"].map((band) => [`${shape.toLowerCase()}_${band}`, `${strategyLabel(shape)} · ${variants[band]}偏离`]),
));
const paths: Record<string, string> = { missed_rally: "持续上涨，未出现回踩", trend_reversal: "回踩演变为反转", repaired: "回踩后确认", no_repair: "期限内未修复", pending: "观察期未满", incomplete: "观察缺口" };
const exitReasons: Record<string, string> = { market_risk: "系统性风险", industry_fade: "行业退潮", leader_decay: "残差领先衰减", failed_breakout: "回到突破区间", early_feedback_weak: "早期残差反馈不足", overheat_reversal: "极端偏离后转弱", negative_event: "负面信息" };
const protectionRules: Record<string, string> = { hard_risk: "市场或重大事件否决", initial_stop: "初始风险位失效", industry_fade: "主线退潮",
  leader_decay: "残差衰减", trailing_stop: "前一期保护位触发", early_feedback: "早期反馈不足", holding_limit: "持有期届满" };
const executionReasons: Record<string, string> = { below_trigger: "次开盘跌回触发区间", price_band: "计入滑点后超出入场区间" };
const cohortStates = { coverage_gap: "报价或制度待齐", pending: "仍有模拟头寸", closed: "已完成模拟组合", cash: "现金观察" };
const factorGroups = new Set(["rm_q1", "rm_q2", "rm_q3", "rm_q4", "rm_q5"]);
const statuses: Record<string, string> = { pending: "等待完整会话", no_trade: "规则未触发", missing_rules: "历史制度待齐", missing_path: "原价路径待齐",
  missing_price_basis: "同日原价与复权口径待齐", missing_quotes: "报价、容量时点或限价待核对", corporate_action: "权益事件待复核", entry_blocked: "入场受阻", exit_blocked: "退出受阻", closed: "已完成模拟出入场" };

function decode(value: string): LeadingReplayInput | undefined {
  try {
    const packet = JSON.parse(value);
    if (packet && Array.isArray(packet.sessions) && Array.isArray(packet.market) && Array.isArray(packet.execution) && packet.sectors && packet.stocks) return packet;
  } catch {
    return undefined;
  }
}

export function LeadingReplay({ access, versionId, study }: { access: JudgmentAccess; versionId: string; study: LeadingStudyDetail }) {
  const id = useId();
  const [packet, setPacket] = useState("");
  const [invalid, setInvalid] = useState("");
  const [stress, setStress] = useState("provided");
  const core = study.plan.policy?.profile === "c_core";
  const [horizon, setHorizon] = useState(String(core && study.review.shape !== "C3"
    ? 3 : study.result.holding_windows[0] ?? 5));
  const run = useMutation({ mutationFn: (input: LeadingReplayInput) => replayLeadingStudy(access.token, access.id, versionId, input) });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = decode(packet);
    if (!data) { setInvalid("请提供包含后续会话、观察资料与执行报价的 JSON。"); return; }
    setInvalid("");
    run.mutate(core && stress !== "provided" ? { ...data, cost: { ...data.cost, slippage_bps: stress } } : data);
  }
  const cohort = run.data?.portfolio?.find((row) => String(row.horizon) === horizon);
  return <details className="border-t border-border pt-3">
    <summary className="cursor-pointer font-medium">后续反馈与成本后回放</summary>
    <form className="mt-3 flex flex-col gap-3" onSubmit={submit}>
      <FieldGroup className="gap-3">
        <Field><FieldLabel htmlFor={`${id}-file`}>读取回放资料文件（可选）</FieldLabel>
          <Input id={`${id}-file`} type="file" accept=".json,application/json" disabled={run.isPending} onChange={(event) => {
            const file = event.target.files?.[0];
            if (!file) return;
            if (file.size > maxSize) { setInvalid("回放资料文件限 10 MB。"); return; }
            void file.text().then((value) => { setPacket(value); setInvalid(""); }, () => setInvalid("无法读取文件。"));
          }} />
        </Field>
        <Field data-invalid={Boolean(invalid)}><FieldLabel htmlFor={`${id}-packet`}>后续观察和原价（JSON）</FieldLabel>
          <Textarea id={`${id}-packet`} className="font-mono" rows={5} value={packet} maxLength={maxSize} required disabled={run.isPending}
            aria-describedby={`${id}-help`} onChange={(event) => { setPacket(event.target.value); setInvalid(""); }} />
          <FieldDescription id={`${id}-help`}>后续复权序列用于信号反馈。模拟成交使用未复权原价、涨跌停价、开盘前可知的成交容量口径及历史板块资料。各对照按独立事件计算。
            {core ? " 主线龙头核心口径的报价须填写容量可知时间和来源版本。形态超出入场区间后该次机会到期。" : ""}
          </FieldDescription>
          {invalid ? <FieldError>{invalid}</FieldError> : null}
        </Field>
        {core ? <Field><FieldLabel htmlFor={`${id}-stress`}>滑点压力实验</FieldLabel>
          <Select value={stress} onValueChange={setStress} disabled={run.isPending}>
            <SelectTrigger id={`${id}-stress`} className="w-full sm:max-w-xs" aria-describedby={`${id}-stress-help`}><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              <SelectItem value="provided">使用资料原设定</SelectItem>
              <SelectItem value="10">单边 10 基点</SelectItem>
              <SelectItem value="25">单边 25 基点</SelectItem>
              <SelectItem value="50">单边 50 基点</SelectItem>
            </SelectGroup></SelectContent>
          </Select>
          <FieldDescription id={`${id}-stress-help`}>佣金和税费仍按回放资料和历史规则计入。</FieldDescription>
        </Field> : null}
      </FieldGroup>
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" variant="outline" disabled={Boolean(packet) || run.isPending} onClick={() => setPacket(JSON.stringify({
          evidence_id: study.plan.evidence_id, as_of: "", sessions: study.plan.snapshot.calendar.filter((day) => day > study.result.formed_on),
          market: [], sectors: {}, stocks: {}, instruments: [], execution: [],
        }, null, 2))}>填入资料模板</Button>
        <Button type="submit" size="sm" disabled={run.isPending || !packet.trim()}>{run.isPending ? "正在回放" : "运行对照"}</Button>
      </div>
    </form>
    {run.isError ? <ApiErrorAlert error={run.error} /> : null}
    {run.data ? <div className="mt-4 flex min-w-0 flex-col gap-3" aria-live="polite">
      <p>反馈截止 {formatChinaDateTime(run.data.as_of)}（北京时间）</p>
      <Button type="button" className="w-fit" variant="outline" size="sm" onClick={() => downloadResearchJson(
        `leading-replay-${study.result.formed_on}.json`, { study: study.plan, input: run.variables, result: run.data },
      )}>下载主线回放结果</Button>
      <Field><FieldLabel htmlFor={`${id}-horizon`}>持有对照窗口</FieldLabel><Select value={horizon} onValueChange={setHorizon}>
        <SelectTrigger id={`${id}-horizon`} className="sm:max-w-xs"><SelectValue /></SelectTrigger><SelectContent><SelectGroup>{study.result.holding_windows.map((day) => <SelectItem key={day} value={String(day)}>{day} 个交易日</SelectItem>)}</SelectGroup></SelectContent>
      </Select></Field>
      <Comparison rows={run.data.comparison.filter((row) => String(row.horizon) === horizon && !factorGroups.has(row.variant))} name="成本后对照" />
      {cohort ? <details>
        <summary className="cursor-pointer font-medium">{strategyLabel("C1")} · 同截面共享资金</summary>
        <p className="mt-2">{cohortStates[cohort.state]} · 候选 {cohort.candidates} · 参与 {cohort.opened} · 成本后 {pct(cohort.net_return)}</p>
        {Object.keys(cohort.positions ?? {}).length ? <p className="text-muted-foreground">未退出 {Object.entries(cohort.positions ?? {}).map(([symbol, amount]) =>
          `${symbol} ${amount} 股`).join("、")}</p> : null}
        <Table aria-label={`${strategyLabel("C1")} · 组合逐日权益`}>
          <TableHeader><TableRow><TableHead>交易日</TableHead><TableHead>模拟权益（元）</TableHead><TableHead>现金（元）</TableHead></TableRow></TableHeader>
          <TableBody>{cohort.equity.map((row) => <TableRow key={row.day}><TableCell>{row.day}</TableCell>
            <TableCell className="tabular-nums">{number.format(Number(row.equity))}</TableCell>
            <TableCell className="tabular-nums">{number.format(Number(row.cash))}</TableCell>
          </TableRow>)}</TableBody>
        </Table>
      </details> : null}
      {core && run.data.comparison.some((row) => factorGroups.has(row.variant) && String(row.horizon) === horizon) ?
        <details><summary className="cursor-pointer font-medium">行业内残差动量五分组</summary>
          <Comparison rows={run.data.comparison.filter((row) => factorGroups.has(row.variant) && String(row.horizon) === horizon)} name="残差动量五分组" />
        </details> : null}
      <details><summary className="cursor-pointer font-medium">ATR 偏离分组</summary><Comparison rows={run.data.extension_comparison.filter((row) => String(row.horizon) === horizon)} name="ATR 偏离分组" /></details>
      <Table aria-label="早期残差反馈与失效复核"><TableHeader><TableRow>{["证券", "2 日残差", "3 日残差", "回踩结果", "复核依据"].map((label) => <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{run.data.feedback.map((row) => <TableRow key={row.symbol}><TableCell>{row.symbol}</TableCell>
          <TableCell className="tabular-nums">{pct(row.abnormal["2"])}</TableCell><TableCell className="tabular-nums">{pct(row.abnormal["3"])}</TableCell>
          <TableCell>{row.pullback_state ? paths[row.pullback_state] ?? "待核对" : "—"}</TableCell>
          <TableCell>{row.review_reasons.map((item) => exitReasons[item] ?? "待复核").join("、") || "—"}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
      <details><summary className="cursor-pointer font-medium">信号与成交明细</summary>
        <Table aria-label="信号与成交明细"><TableHeader><TableRow>{["证券与方案", "信号形成", "计划入场 / 退出", "成交股数", "结果", ...(core ? ["退出复核"] : [])].map((label) => <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
          <TableBody>{run.data.outcomes.map((row) => {
            const event = row.executions.find((item) => String(item.horizon) === horizon);
            return <TableRow key={`${row.symbol}-${row.variant}`}><TableCell>{row.symbol} · {variants[row.variant] ?? row.variant}</TableCell>
              <TableCell>{row.signal_at ? formatChinaDateTime(row.signal_at) : "—"}</TableCell><TableCell>{event?.buy_on ?? "—"} / {event?.sell_on ?? "—"}</TableCell>
              <TableCell className="tabular-nums">{event?.bought ?? 0} / {event?.sold ?? 0}
                {event?.remaining ? <span className="block text-muted-foreground">未退出 {event.remaining} 股</span> : null}
              </TableCell><TableCell>{event ? statuses[event.status] ?? "待复核" : "—"}
                {event?.execution_reason && executionReasons[event.execution_reason] ? <span className="block text-muted-foreground">{executionReasons[event.execution_reason]}</span> : null}
              </TableCell>{core ? <TableCell>{event?.exit_rule ? protectionRules[event.exit_rule] ?? "待复核" : "—"}
                {event?.exit_trigger_on ? <span className="block text-muted-foreground">收盘触发 {event.exit_trigger_on}</span> : null}
                {event?.protection_line != null ? <span className="block text-muted-foreground">保护参考 {number.format(event.protection_line)}</span> : null}
              </TableCell> : null}</TableRow>;
          })}</TableBody>
        </Table>
      </details>
      <details><summary className="cursor-pointer">回放输入摘要</summary><p className="mt-1 break-all font-mono text-xs text-muted-foreground">{run.data.input_fingerprint}</p></details>
    </div> : null}
  </details>;
}

function Comparison({ rows, name }: { rows: LeadingReplayRead["comparison"]; name: string }) {
  return <Table aria-label={name}>
    <TableCaption>净收益以每个独立事件的初始资金为分母。均值含已完成事件及已确定的现金结果。</TableCaption>
    <TableHeader><TableRow>{["方案", "样本", "已退出", "现金", "未结", "净收益均值", "实际费用（元）"].map((label) => <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
    <TableBody>{rows.map((row) => <TableRow key={row.variant}><TableCell>{variants[row.variant] ?? groupNames[row.variant] ?? row.variant}</TableCell><TableCell>{row.observations}</TableCell>
      <TableCell>{row.closed}</TableCell><TableCell>{row.cash}</TableCell><TableCell>{row.unresolved}</TableCell>
      <TableCell className="tabular-nums">{pct(row.net_mean)}</TableCell><TableCell className="tabular-nums">{number.format(Number(row.fees))}</TableCell>
    </TableRow>)}</TableBody>
  </Table>;
}
