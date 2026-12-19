import { useStockLabel } from "@/features/market/stock-label";
import { PagedItems } from "@/components/ui/paged-items";
import { useMutation } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { InputField } from "@/components/ui/input-field";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import { replaySectorRotation, type RotationReplayInput, type RotationStudyDetail } from "@/lib/api/research-judgments";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import type { JudgmentAccess } from "./research-evidence";
import { downloadResearchJson } from "./research-download";
import { rotationHoldingReasons, rotationHoldingStates, rotationStates, rotationStudyReasons } from "./rotation-decision-labels";
import { rotationVersions } from "./rotation-plan-fields";

const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const amount = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const labels: Record<string, string> = {
  rejected: "未成交", partial: "部分成交", quote_or_rule_missing: "报价或规则缺失", exit_quote_unavailable: "卖出报价不可用",
  entry_quote_unavailable: "买入报价不可用", old_position_remaining: "旧头寸尚未退出",
  protection_data_missing: "持有保护资料待齐", entry_atr_missing: "参与前 ATR 待齐", initial_stop: "初始风险线触发",
  trailing_stop: "前一日保护线触发",
};
const maxSize = 12_000_000;
const pct = (value: number | null | undefined) => value == null ? "路径不完整" : percent.format(value);

function decode(value: string): RotationReplayInput | undefined {
  try {
    const input = JSON.parse(value);
    if (input && ["sessions", "snapshots", "quotes", "rules", "dividends", "conversions"].every((key) => Array.isArray(input[key]))) return input;
  } catch {
    return undefined;
  }
}

export function RotationReplay({ access, versionId, study }: { access: JudgmentAccess; versionId: string; study: RotationStudyDetail }) {
  const id = useId();
  const [packet, setPacket] = useState("");
  const [invalid, setInvalid] = useState("");
  const [auditVersion, setAuditVersion] = useState<string | null>(null);
  const run = useMutation({ mutationFn: (payload: RotationReplayInput) => replaySectorRotation(access.token, access.id, versionId, payload) });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input = decode(packet);
    if (!input) { setInvalid("请提供包含日历、截面、报价、规则和权益事件的有效 JSON。"); return; }
    setInvalid("");
    run.mutate(input);
  }
  const audit = run.data?.versions.find((row) => row.version === auditVersion);
  return <details className="border-t border-border pt-3">
    <summary className="cursor-pointer font-medium">{study.result.versions.length} 组成本后回放</summary>
    <form className="mt-3 flex flex-col gap-3" onSubmit={submit}>
      <FieldGroup className="gap-3">
        <InputField label="读取回放资料文件（可选）" id={`${id}-file`} type="file" accept=".json,application/json" disabled={run.isPending} onChange={(event) => {
          const file = event.target.files?.[0];
          if (!file) return;
          if (file.size > maxSize) { setInvalid("回放资料文件限 12 MB。"); return; }
          void file.text().then((value) => { setPacket(value); setInvalid(""); }, () => setInvalid("无法读取文件。"));
        }} />
        <Field data-invalid={Boolean(invalid)}>
          <FieldLabel htmlFor={`${id}-packet`}>回放资料（JSON）</FieldLabel>
          <Textarea id={`${id}-packet`} className="font-mono" rows={5} maxLength={maxSize} required disabled={run.isPending} value={packet}
            aria-describedby={`${id}-help`} onChange={(event) => { setPacket(event.target.value); setInvalid(""); }} />
          <FieldDescription id={`${id}-help`}>填写完整交易日历、逐日截面、开收盘原价、历史交易规则和权益事件。包括本版冻结截面，其他截面沿用同一基准。结果用于试验对照，正式验证需通过归档行情复核。</FieldDescription>
          {invalid ? <FieldError>{invalid}</FieldError> : null}
        </Field>
      </FieldGroup>
      <InlineGroup align="stretch">
        <Button type="button" size="sm" variant="outline" disabled={Boolean(packet) || run.isPending} onClick={() => setPacket(JSON.stringify({
          evidence_id: study.plan.evidence_id, sessions: [study.result.trade_date], snapshots: [{ ...study.plan.snapshot, held: [] }],
          quotes: [], rules: [], dividends: [], conversions: [],
        }, null, 2))}>使用本版截面填入模板</Button>
        <Button type="submit" size="sm" disabled={run.isPending || !packet.trim()}>{run.isPending ? "正在回放" : "运行对照"}</Button>
      </InlineGroup>
    </form>
    {run.isError ? <ApiErrorAlert error={run.error} /> : null}
    {run.data ? <div className="mt-4 flex min-w-0 flex-col gap-3" aria-live="polite">
      <p>{run.data.start} 至 {run.data.end} · {run.data.sessions} 个交易日 · 初始资金 {amount.format(run.data.initial_cash)} 元
        {run.data.benchmark_return != null ? ` · 宽基全收益 ${pct(run.data.benchmark_return)}` : ""}
        {run.data.slippage_bps != null ? ` · 单边滑点 ${amount.format(run.data.slippage_bps)} 基点` : ""}</p>
      <Button className="w-fit" type="button" size="sm" variant="outline" onClick={() =>
        downloadResearchJson(`sector-rotation-replay-${run.data.start}.json`, { study: study.plan, input: run.variables, result: run.data })
      }>下载回放结果</Button>
      <details><summary className="cursor-pointer">回放输入摘要</summary><p className="mt-1 break-all font-mono text-xs text-muted-foreground">{run.data.input_fingerprint}</p></details>
      <Table aria-label="成本后回放对照">
        <TableColumns columns={["实验版本", "期内净收益", "相对等权基准", "相对宽基", "最大回撤", "年化夏普（无风险利率 0）", "总佣金（元）", "成交额 / 初始资金", "成交笔数", "执行与持仓"]} />
        <TableBody>{run.data.versions.map((row) => <TableRow key={row.version}>
          <TableCell>{strategyDisplayCode(row.version)}<span className="block text-muted-foreground">{rotationVersions[row.version]}</span></TableCell>
          <TableCell className="tabular-nums">{pct(row.net_return)}</TableCell><TableCell className="tabular-nums">{pct(row.excess_vs_equal_weight)}</TableCell>
          <TableCell className="tabular-nums">{row.excess_vs_market == null ? "待补全收益序列" : pct(row.excess_vs_market)}</TableCell>
          <TableCell className="tabular-nums">{pct(row.maximum_drawdown)}</TableCell>
          <TableCell className="tabular-nums">{row.sharpe_zero_rate == null ? "—" : amount.format(row.sharpe_zero_rate)}</TableCell>
          <TableCell className="tabular-nums">{amount.format(row.fees)}</TableCell><TableCell className="tabular-nums">{amount.format(row.turnover)} 倍</TableCell>
          <TableCell className="tabular-nums">{row.fills}</TableCell><TableCell>
            <span>{Object.entries(row.execution_issues).map(([key, count]) => `${labels[key] ?? "执行待核对"} ${count}`).join("、") || "无执行缺口"}</span>
            <span className="block text-muted-foreground">期末持仓 {Object.keys(row.final_positions).length} 只</span>
          </TableCell>
        </TableRow>)}</TableBody>
      </Table>
      {run.data.versions.some((row) => row.equity.some((point) => point.decision)) ? <>
        <Button className="w-fit" type="button" variant="outline" size="sm" aria-expanded={Boolean(audit)}
          onClick={() => setAuditVersion(audit ? null : study.review.version)}>{audit ? "收起逐日轮动" : "查看逐日轮动"}</Button>
        {audit ? <>
          <Field>
            <FieldLabel htmlFor={`${id}-audit`}>逐日轮动实验</FieldLabel>
            <Select value={audit.version} onValueChange={setAuditVersion}>
              <SelectTrigger id={`${id}-audit`} className="w-full sm:max-w-sm"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{run.data.versions.map(({ version }) =>
                <SelectItem key={version} value={version}>{strategyDisplayCode(version)} · {rotationVersions[version]}</SelectItem>)}</SelectGroup></SelectContent>
            </Select>
          </Field>
          <RotationDailyAudit equity={audit.equity} sectors={study.plan.snapshot.sectors} />
        </> : null}
      </> : null}
    </div> : null}
  </details>;
}

type ReplayEquity = OpenApiSchemas["RotationDailyRead"][];
type SnapshotSectors = RotationStudyDetail["plan"]["snapshot"]["sectors"];

function RotationDailyAudit({ equity, sectors }: { equity: ReplayEquity; sectors: SnapshotSectors }) {
  const stockLabel = useStockLabel();
  const names = new Map(sectors.map((row) => [row.code, row.name]));
  return <PagedItems items={equity} label="逐日轮动记录">{(visible) => (
    <Table aria-label="逐日轮动记录">
      <TableColumns columns={["交易日", "收盘状态", "排名缓冲范围", "研究候选", "持有复核"]} />
      <TableBody>{visible.map(({ day, decision }) => decision ? <TableRow key={day}>
        <TableCell className="whitespace-nowrap">{day}</TableCell>
        <TableCell>{rotationStates[decision.state]}
          <span className="block text-muted-foreground">{decision.market_veto ? "市场风险否决" : decision.market_veto == null ? "市场风险待核" : decision.rebalance_due ? "调整日" : "日度监测"}</span>
          {decision.blockers.length ? <span className="block text-muted-foreground">{decision.blockers.filter((reason) => reason !== "B-E01")
            .map((reason) => rotationStudyReasons[reason] ?? reason).join("、")}</span> : null}
        </TableCell>
        <TableCell>{Object.entries(decision.ranks).sort(([, a], [, b]) => a-b).map(([code, rank]) =>
          `${rank} · ${names.get(code) ?? code}`).join("、") || "—"}</TableCell>
        <TableCell>{Object.entries(decision.targets).map(([symbol, weight]) => `${stockLabel(symbol)} ${pct(weight)}`).join("、") || "—"}</TableCell>
        <TableCell>{decision.holdings.length ? <ul className="flex flex-col gap-1">{decision.holdings.map(({ symbol, state, reasons }) =>
          <li key={symbol}>{stockLabel(symbol)} {rotationHoldingStates[state]}
            {reasons.length ? <span className="block text-muted-foreground">{reasons.map((reason) => rotationHoldingReasons[reason] ?? reason).join("、")}</span> : null}
          </li>)}</ul> : "—"}</TableCell>
      </TableRow> : null)}</TableBody>
    </Table>
  )}</PagedItems>;
}
