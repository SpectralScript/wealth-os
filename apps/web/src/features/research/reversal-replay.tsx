import { useMutation, useQuery } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Pager } from "@/components/ui/cursor-pager";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fetchResearchEvidencePage, replayReversalStudy, type ReversalReplayInput, type ReversalReplayRead, type ReversalStudyDetail } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { evidenceKey, type JudgmentAccess } from "./research-evidence";
import { ResearchJsonFields } from "./research-json-fields";
import { ReversalCoreResult, reversalExitReasons } from "./reversal-core-result";
import { downloadResearchJson } from "./research-download";
import { ReversalCandidates, reversalPct, ReversalTimeline } from "./reversal-result";

const variants: Record<string, string> = {
  matched: "同期同业市值匹配", raw: "普通跌幅反转", residual: "残差反转", right_side: "残差反转加右侧确认", event_filter: "残差反转加事件过滤",
  market_filter: "加入市场与行业过滤", atr_exit: "保护退出加 ATR 移动保护",
  full: "完整策略", day_1: "完整策略，1 日形成", day_5: "完整策略，5 日形成",
  skip_1: "完整策略，跳过最近一日", protective_exit: "完整策略加保护退出",
};
const states: Record<string, string> = {
  closed: "已完成模拟", cash: "现金观察", pending: "等待完整会话", unresolved: "资料待齐",
  not_selected: "规则未触发", insufficient: "信号资料待齐", missing_rules: "历史制度待齐",
  missing_path: "原价路径待齐", missing_quotes: "报价时点或限价待核对", corporate_action: "权益事件待复核",
  no_trade: "取消入场，保留现金", entry_blocked: "入场受阻", exit_blocked: "退出受阻",
};
const entryReasons: Record<string, string> = {
  repair_space_exhausted: "模拟成交价超过剩余空间上限",
  repair_unconfirmed: "开盘价格未守住修复区间",
  breaks_invalidation: "开盘触及价格失效线",
  risk_warning: "历史风险警示证券",
  value_invalidated: "开盘前价值假设已证伪",
};
const currency = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });

function readReplay(text: string): ReversalReplayInput | undefined {
  try {
    const packet = JSON.parse(text);
    if (packet?.as_of && ["sessions", "market", "instruments", "execution"].every((key) => Array.isArray(packet[key]))
      && packet.sectors && packet.stocks && (packet.events == null || Array.isArray(packet.events))) return packet;
  } catch {
    return undefined;
  }
}

export function ReversalReplay({ access, versionId, study }: { access: JudgmentAccess; versionId: string; study: ReversalStudyDetail }) {
  const id = useId();
  const [value, setValue] = useState("");
  const [invalid, setInvalid] = useState("");
  const [opened, setOpened] = useState(false);
  const [cursor, setCursor] = useState("");
  const [evidence, setEvidence] = useState(study.plan.evidence_id);
  const [horizon, setHorizon] = useState("5");
  const patch = (value: string) => { setValue(value); setInvalid(""); };
  const sources = useQuery({
    queryKey: [...evidenceKey(access), "page", cursor],
    queryFn: ({ signal }) => fetchResearchEvidencePage(access.token, access.id, cursor, signal), enabled: opened, retry: false,
  });
  const eligible = sources.data?.items.filter((item) => item.category === "fact" && item.source.state === "available"
    && item.id !== study.plan.evidence_id) ?? [];
  const hasEvidence = evidence === study.plan.evidence_id || eligible.some((item) => item.id === evidence);
  const command = useMutation({ mutationFn: (packet: ReversalReplayInput) => replayReversalStudy(access.token, access.id, versionId, packet) });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const packet = readReplay(value);
    if (!packet) {
      setInvalid("请提供回放截止时间、后续会话、量价、证券制度及原价的 JSON。");
      return;
    }
    if (hasEvidence) command.mutate({ ...packet, evidence_id: evidence });
  }
  return <details className="border-t border-border pt-3" onToggle={(event) => setOpened(event.currentTarget.open)}>
    <summary className="cursor-pointer font-medium">多头成本后回放</summary>
    <form className="mt-3 flex flex-col gap-3" onSubmit={submit}>
      <FieldGroup className="gap-3">
        <Field><FieldLabel htmlFor={`${id}-source`}>回放资料来源</FieldLabel>
          <Select value={evidence} onValueChange={setEvidence} disabled={command.isPending}>
            <SelectTrigger id={`${id}-source`} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              <SelectItem value={study.plan.evidence_id}>沿用冻结资料来源</SelectItem>
              {eligible.map((item) => <SelectItem key={item.id} value={item.id}>{item.title}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
          {sources.data && (cursor || sources.data.next_cursor) ? <Pager cursor={cursor} next={sources.data.next_cursor}
            onChange={(page) => { setCursor(page); setEvidence(study.plan.evidence_id); }} disabled={command.isPending || sources.isFetching} /> : null}
          {sources.isError ? <ApiErrorAlert error={sources.error} onRetry={() => void sources.refetch()} /> : null}
        </Field>
        <ResearchJsonFields label="后续观察、事件和执行资料（JSON）" value={value} disabled={command.isPending}
          error={invalid} onChange={patch} onError={setInvalid}
          help="后续复权量价用于确认和退出判断。成交使用未复权原价、历史涨跌停价、开盘前已知的容量资料与适用交易制度。事件修订须提供新的证据编号。" />
      </FieldGroup>
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" variant="outline" disabled={Boolean(value) || command.isPending} onClick={() => patch(JSON.stringify({
          as_of: "", sessions: study.plan.snapshot.calendar.filter((day) => day > study.result.formed_on),
          market: [], sectors: {}, stocks: {}, events: [],
          instruments: [{ symbol: "", exchange: "SSE", board: "main", risk_warning: false, known_at: "" }],
          execution: [{ symbol: "", day: "", open_known_at: "", close_known_at: "", opening: "", close: "",
            upper: "", lower: "", volume_basis: null, volume_known_at: "", source_version: "", suspended: false, corporate_action: false }],
        }, null, 2))}>填入字段模板</Button>
        <Button type="submit" size="sm" disabled={command.isPending || !value.trim() || !hasEvidence}>
          {command.isPending ? "正在回放" : "运行回放"}
        </Button>
      </div>
    </form>
    {command.isError ? <ApiErrorAlert error={command.error} /> : null}
    {command.data ? <div className="mt-4 flex min-w-0 flex-col gap-3" aria-live="polite">
      <p className="text-muted-foreground">观察截止 {formatChinaDateTime(command.data.as_of)}（北京时间）
        {command.data.confirmation_complete ? "" : " · 确认窗尚未结束"}</p>
      <Field><FieldLabel htmlFor={`${id}-window`}>持有对照窗口</FieldLabel>
        <Select value={horizon} onValueChange={setHorizon}><SelectTrigger id={`${id}-window`} className="sm:max-w-xs"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{study.result.holding_windows.map((day) =>
            <SelectItem key={day} value={String(day)}>{day} 个交易日</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
      </Field>
      <ReversalReplayResults result={command.data} horizon={Number(horizon)} projectId={access.id} />
      <Button type="button" size="sm" className="w-fit" variant="outline" onClick={() =>
        downloadResearchJson(`残差反转回放-${study.result.formed_on}.json`, command.data)
      }>下载回放结果</Button>
    </div> : null}
  </details>;
}

function ReversalReplayResults({ result, horizon, projectId }: { result: ReversalReplayRead; horizon: number; projectId: string }) {
  const core = result.updated.engine_version === "residual-reversal-v2";
  const portfolio = result.portfolio.find((item) => item.horizon === horizon);
  return <>
    <Table aria-label="共享资金多头组合" className="min-w-[42rem]">
      <TableCaption>同一形成批次共用一份初始资金，按残差名次尝试开仓，保护条件在收盘后评估。</TableCaption>
      <TableHeader><TableRow>{["状态", "尝试入场", "已入场 / 已退出", "组合净收益", "实际费用（元）", "未结份额"].map((label) =>
        <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
      <TableBody>{portfolio ? <TableRow>
        <TableCell>{states[portfolio.state] ?? "待核对"}</TableCell><TableCell>{portfolio.attempted}</TableCell>
        <TableCell>{portfolio.filled_entries} / {portfolio.exited}</TableCell><TableCell>{reversalPct(portfolio.net_return)}</TableCell>
        <TableCell>{currency.format(Number(portfolio.fees))}</TableCell>
        <TableCell>{Object.entries(portfolio.remaining).map(([key, count]) => <span className="block" key={key}>{key} · {Number(count)}</span>)}</TableCell>
      </TableRow> : null}</TableBody>
    </Table>
    <Table aria-label="个股成本后对照" className={core ? "min-w-[58rem]" : "min-w-[45rem]"}>
      <TableCaption>均值计入已确定的现金结果。配对净收益差使用相同证券及持有窗口。</TableCaption>
      <TableHeader><TableRow>{["方案", "样本", "已退出", "现金", "未结或待补齐", "净收益均值", ...(core ? ["净收益中位数", "盈利退出数"] : []), "配对差"].map((label) =>
        <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
      <TableBody>{result.comparison.filter((row) => row.horizon === horizon).map((row) => <TableRow key={row.variant}>
        <TableCell className="whitespace-nowrap">{variants[row.variant] ?? row.variant}</TableCell><TableCell>{row.observations}</TableCell><TableCell>{row.closed}</TableCell>
        <TableCell>{row.cash}</TableCell><TableCell>{row.unresolved}</TableCell><TableCell>{reversalPct(row.net_mean)}</TableCell>
        {core ? <><TableCell>{reversalPct(row.median_net_return)}</TableCell><TableCell>{row.positive_closed ?? "—"}</TableCell></> : null}
        <TableCell>{reversalPct(row.paired_net_difference)}
          {row.reference_variant ? <span className="block text-muted-foreground">对比{variants[row.reference_variant]} · {row.paired} 对</span> : null}
        </TableCell>
      </TableRow>)}</TableBody>
    </Table>
    <details><summary className="cursor-pointer font-medium">回放后的反转阶段</summary>
      {core ? <div className="mt-2 flex flex-col gap-2">
        <p className="text-muted-foreground">阶段路径使用 5 个交易日的保护退出方案。</p>
        <ReversalCoreResult result={result.updated} />
      </div> : <ReversalCandidates result={result.updated} confirmationComplete={result.confirmation_complete} />}</details>
    {result.events.length ? <details><summary className="cursor-pointer font-medium">回放事件时间线</summary>
      <ReversalTimeline events={result.events} projectId={projectId} /></details> : null}
    <details><summary className="cursor-pointer font-medium">模拟成交与退出明细</summary>
      <Table aria-label="反转模拟成交与退出" className="min-w-[48rem]">
        <TableHeader><TableRow>{["证券与方案", "信号形成", "计划入场 / 退出", "入场 / 卖出股数", "状态与退出原因"].map((label) =>
          <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{result.outcomes.filter((row) => row.signal).map((row) => {
          const event = row.executions.find((item) => item.horizon === horizon);
          return <TableRow key={`${row.symbol}-${row.variant}`}>
            <TableCell>{row.symbol} · {variants[row.variant]}
              {row.matched_symbol ? <span className="block text-muted-foreground">对照 {row.matched_symbol}</span> : null}
            </TableCell><TableCell>{formatChinaDateTime(row.signal?.at)}</TableCell>
            <TableCell>{event?.buy_on ?? "—"} / {event?.sell_on ?? "—"}</TableCell>
            <TableCell>{event?.bought ?? 0} / {event?.sold ?? 0}</TableCell>
            <TableCell>{event ? states[event.status] ?? "待核对" : "—"}
              {event?.execution_reason && entryReasons[event.execution_reason] ? <span className="block text-muted-foreground">{entryReasons[event.execution_reason]}</span> : null}
              {event?.entry_price != null ? <span className="block text-muted-foreground">模拟买入价 {currency.format(Number(event.entry_price))}</span> : null}
              {event?.exit_rule || row.exit_reason ? <span className="block text-muted-foreground">{event?.exit_trigger_on ?? row.exit_observed_on} · {reversalExitReasons[event?.exit_rule ?? row.exit_reason ?? ""]}</span> : null}
            </TableCell>
          </TableRow>;
        })}</TableBody>
      </Table>
    </details>
    <p className="break-all text-muted-foreground">回放指纹 {result.input_fingerprint}</p>
  </>;
}
