import { useMutation, useQuery } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Pager } from "@/components/ui/cursor-pager";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { fetchResearchEvidencePage, replayRecoveryStudy, type RecoveryReplayInput, type RecoveryReplayRead, type RecoveryStudyDetail } from "@/lib/api/research-judgments";

import { RecoveryEpisodes } from "./recovery-episodes";
import { evidenceKey, type JudgmentAccess } from "./research-evidence";

const variants: Record<string, string> = { drawdown_only: "仅用回撤筛选", full_confirmation: "完整 PH2 确认",
  without_exhaustion: "去掉抛压衰竭", without_breadth: "去掉广度改善", without_breakout: "去掉价格突破",
  without_price_participation: "去掉价格与参与度", without_review: "去掉软性复核",
  without_drawdown: "无深回撤的修复对照", protective_exit: "PH2 确认加保护退出" };
const statuses: Record<string, string> = { pending: "等待会话", no_trade: "未触发，持有现金", insufficient: "资料不足", unmapped: "无映射 ETF",
  entry_blocked: "入场受阻", missing_entry_data: "报价或制度待齐", exit_blocked: "退出受阻", closed: "已完成模拟",
  missing_signal_data: "缺少信号资料", missing_path: "持有价格路径待齐", holding: "持有中" };
const issues: Record<string, string> = { entry_suspended: "入场停牌", entry_quote_or_rule_missing: "入场报价或制度待齐",
  exit_quote_unavailable: "退出报价待齐", limit_up: "涨停", limit_down: "跌停", sellable_shortfall: "可卖份额不足",
  capacity: "成交容量不足" };
const pct = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero" });
const amount = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const net = (value: number | null | undefined) => value == null ? "—" : pct.format(value);
const maxSize = 10_000_000;

export function RecoveryReplay({ access, versionId, study }: { access: JudgmentAccess; versionId: string; study: RecoveryStudyDetail }) {
  const id = useId();
  const [cursor, setCursor] = useState("");
  const [opened, setOpened] = useState(false);
  const [sourceId, setSourceId] = useState(study.review.evidence_id);
  const source = useQuery({ queryKey: [...evidenceKey(access), "page", cursor],
    queryFn: ({ signal }) => fetchResearchEvidencePage(access.token, access.id, cursor, signal), enabled: opened, retry: false });
  const facts = source.data?.items.filter((item) => item.category === "fact" && item.source.state === "available") ?? [];
  const knownSelection = sourceId === study.review.evidence_id || facts.some((fact) => fact.id === sourceId);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [window, setWindow] = useState("10");
  const result = useMutation({ mutationFn: (packet: RecoveryReplayInput) => replayRecoveryStudy(access.token, access.id, versionId, packet) });
  const patch = (value: string) => { setText(value); setError(""); };
  function run(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    let packet: RecoveryReplayInput;
    try {
      packet = JSON.parse(text);
      if (!packet?.as_of || !["quotes", "rules", "dividends", "conversions"].every((key) =>
        Array.isArray(packet[key as "quotes" | "rules" | "dividends" | "conversions"]))) {
        setError("请提供回放截止时间、ETF 原价、交易制度及权益事件。无权益事件时保留空数组。");
        return;
      }
    } catch {
      setError("请检查回放 JSON 的格式。");
      return;
    }
    setError("");
    if (knownSelection) result.mutate({ ...packet, evidence_id: sourceId });
  }
  return <details className="border-t border-border pt-3" onToggle={(event) => setOpened(event.currentTarget.open)}>
    <summary className="cursor-pointer font-medium">ETF 成本后回放</summary>
    <form className="mt-3 flex flex-col gap-3" onSubmit={run}>
      <Field>
        <FieldLabel htmlFor={`${id}-source`}>回放资料来源</FieldLabel>
        <Select value={sourceId} onValueChange={setSourceId} disabled={result.isPending}>
          <SelectTrigger id={`${id}-source`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>
            <SelectItem value={study.review.evidence_id}>沿用冻结资料来源</SelectItem>
            {facts.filter((item) => item.id !== study.review.evidence_id).map((item) =>
              <SelectItem key={item.id} value={item.id}>{item.title}</SelectItem>)}
          </SelectGroup></SelectContent>
        </Select>
        {source.data && (cursor || source.data.next_cursor) ? <Pager cursor={cursor} next={source.data.next_cursor}
          onChange={(value) => { setSourceId(study.review.evidence_id); setCursor(value); }} disabled={result.isPending || source.isFetching} /> : null}
        {source.isError ? <ApiErrorAlert error={source.error} onRetry={() => void source.refetch()} /> : null}
      </Field>
      <Field>
        <FieldLabel htmlFor={`${id}-file`}>读取回放文件（可选）</FieldLabel>
        <Input id={`${id}-file`} type="file" accept=".json,application/json" disabled={result.isPending} onChange={(event) => {
          const file = event.target.files?.[0];
          if (!file) return;
          if (file.size > maxSize) { setError("文件上限为 10 MB。"); return; }
          void file.text().then(patch, () => setError("无法读取所选文件。"));
        }} />
      </Field>
      <Field data-invalid={Boolean(error)}>
        <FieldLabel htmlFor={`${id}-packet`}>后续观察与 ETF 执行资料（JSON）</FieldLabel>
        <Textarea id={`${id}-packet`} required maxLength={maxSize} rows={6} className="font-mono" value={text} disabled={result.isPending}
          aria-describedby={`${id}-help`} onChange={(event) => patch(event.target.value)} />
        <FieldDescription id={`${id}-help`}>按时间顺序提供后续会话和观察。开盘与收盘报价须使用 ETF 原价，并附当时适用的交易制度、报价来源和此前已知的成交额。</FieldDescription>
        {error ? <FieldError>{error}</FieldError> : null}
        <Button type="button" size="sm" variant="outline" className="w-fit" disabled={Boolean(text) || result.isPending} onClick={() => patch(JSON.stringify({
          as_of: study.result.as_of, followup_sessions: [], bars: [], constituents: [],
          quotes: [{ symbol: "", at: "", available_at: "", price: null, upper: null, lower: null,
            adv_yuan: null, adv_as_of: "", source_version: "", paused: null }],
          rules: [{ symbol: "", subtype: "", effective_from: "", effective_to: "", available_on: "",
            sell_sessions: 1, cash_sessions: 1, source_version: "" }], dividends: [], conversions: [],
        }, null, 2))}>填入字段模板</Button>
      </Field>
      <Button type="submit" className="w-fit" disabled={result.isPending || !knownSelection}>{result.isPending ? "正在回放" : "运行成本后回放"}</Button>
      {result.isError ? <ApiErrorAlert error={result.error} /> : null}
    </form>
    {result.data ? <div className="mt-4 flex min-w-0 flex-col gap-3">
      <Field><FieldLabel htmlFor={`${id}-window`}>持有对照窗口</FieldLabel>
        <Select value={window} onValueChange={setWindow}><SelectTrigger id={`${id}-window`} className="sm:max-w-xs"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{study.result.holding_windows.map((days) =>
            <SelectItem key={days} value={String(days)}>{days} 个交易日</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
      </Field>
      <RecoveryReplayResults result={result.data} horizon={Number(window)} />
    </div> : null}
  </details>;
}

function RecoveryReplayResults({ result, horizon }: { result: RecoveryReplayRead; horizon: number }) {
  return <>
    <Table aria-label="修复成本后对照">
      <TableCaption>各事件以 {amount.format(result.initial_cash)} 元独立回放。平均净收益包含现金事件，未结算或资料不足的事件单列。净收益差只比较同一事件、同一持有窗口且双方均有净收益的记录。</TableCaption>
      <TableHeader><TableRow>{["研究规则", "事件数", "已退出", "现金", "待结算或待补齐", "净收益为正", "平均净收益", "配对净收益差", "费用合计"].map((name) =>
        <TableHead key={name}>{name}</TableHead>)}</TableRow></TableHeader>
      <TableBody>{result.comparisons.filter((item) => item.horizon === horizon).map((row) => <TableRow key={row.variant}>
        <TableCell>{variants[row.variant] ?? row.variant}</TableCell><TableCell>{row.episodes}</TableCell><TableCell>{row.exited}</TableCell>
        <TableCell>{row.cash}</TableCell><TableCell>{row.unresolved}</TableCell><TableCell>{row.positive}</TableCell>
        <TableCell className="tabular-nums">{net(row.average_net_return)}</TableCell>
        <TableCell className="tabular-nums">{net(row.average_net_difference)}
          {row.reference_variant ? <span className="block text-muted-foreground">对比{variants[row.reference_variant]} · {row.paired_episodes} 对</span> : null}
        </TableCell><TableCell>{amount.format(row.fees)} 元</TableCell>
      </TableRow>)}</TableBody>
    </Table>
    <details><summary className="cursor-pointer font-medium">逐事件成交结果</summary>
      <Table aria-label="逐事件模拟成交"><TableHeader><TableRow>{["事件 / 规则", "状态", "买入 / 卖出", "剩余份额", "净收益"].map((label) =>
        <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{result.outcomes.map((row) => {
          const fill = row.outcomes.find((item) => item.horizon === horizon);
          if (!fill) return null;
          return <TableRow key={`${row.origin}-${row.variant}`}><TableCell>{row.origin} · {variants[row.variant] ?? row.variant}</TableCell>
            <TableCell>{statuses[fill.status] ?? "待核对"}
              {Object.entries(fill.issue_counts).map(([code, count]) => <span key={code} className="block text-muted-foreground">{issues[code] ?? code} · {count}</span>)}
            </TableCell>
            <TableCell>{fill.buy_on ?? "—"} / {fill.sold_on ?? "—"}</TableCell><TableCell>{fill.remaining}</TableCell><TableCell>{net(fill.net_return)}</TableCell>
          </TableRow>;
        })}</TableBody>
      </Table>
    </details>
    <details><summary className="cursor-pointer font-medium">后续反馈与失效记录</summary><RecoveryEpisodes result={result.updated} /></details>
    <p className="break-all text-muted-foreground">回放指纹 {result.input_fingerprint}</p>
  </>;
}
