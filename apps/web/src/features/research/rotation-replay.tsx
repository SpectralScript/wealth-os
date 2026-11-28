import { useMutation } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { replaySectorRotation, type RotationReplayInput, type RotationStudyDetail } from "@/lib/api/research-judgments";

import type { JudgmentAccess } from "./research-evidence";
import { rotationVersions } from "./rotation-plan-fields";

const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const amount = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const labels: Record<string, string> = {
  rejected: "未成交", partial: "部分成交", quote_or_rule_missing: "报价或规则缺失", exit_quote_unavailable: "卖出报价不可用",
  entry_quote_unavailable: "买入报价不可用", old_position_remaining: "旧头寸尚未退出",
};
const maxSize = 12_000_000;
const pct = (value: number | null) => value == null ? "路径不完整" : percent.format(value);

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
  const run = useMutation({ mutationFn: (payload: RotationReplayInput) => replaySectorRotation(access.token, access.id, versionId, payload) });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input = decode(packet);
    if (!input) { setInvalid("请提供包含日历、截面、报价、规则和权益事件的有效 JSON。"); return; }
    setInvalid("");
    run.mutate(input);
  }
  return <details className="border-t border-border pt-3">
    <summary className="cursor-pointer font-medium">七级成本后回放</summary>
    <form className="mt-3 flex flex-col gap-3" onSubmit={submit}>
      <FieldGroup className="gap-3">
        <Field>
          <FieldLabel htmlFor={`${id}-file`}>读取回放资料文件（可选）</FieldLabel>
          <Input id={`${id}-file`} type="file" accept=".json,application/json" disabled={run.isPending} onChange={(event) => {
            const file = event.target.files?.[0];
            if (!file) return;
            if (file.size > maxSize) { setInvalid("回放资料文件限 12 MB。"); return; }
            void file.text().then((value) => { setPacket(value); setInvalid(""); }, () => setInvalid("无法读取文件。"));
          }} />
        </Field>
        <Field data-invalid={Boolean(invalid)}>
          <FieldLabel htmlFor={`${id}-packet`}>回放资料（JSON）</FieldLabel>
          <Textarea id={`${id}-packet`} className="font-mono" rows={5} maxLength={maxSize} required disabled={run.isPending} value={packet}
            aria-describedby={`${id}-help`} onChange={(event) => { setPacket(event.target.value); setInvalid(""); }} />
          <FieldDescription id={`${id}-help`}>填写完整交易日历、逐日截面、开收盘原价、历史交易规则和权益事件。包括本版冻结截面，其他截面沿用同一基准。结果用于试验对照，正式验证需通过归档行情复核。</FieldDescription>
          {invalid ? <FieldError>{invalid}</FieldError> : null}
        </Field>
      </FieldGroup>
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" variant="outline" disabled={Boolean(packet) || run.isPending} onClick={() => setPacket(JSON.stringify({
          evidence_id: study.plan.evidence_id, sessions: [study.result.trade_date], snapshots: [{ ...study.plan.snapshot, held: [] }],
          quotes: [], rules: [], dividends: [], conversions: [],
        }, null, 2))}>使用本版截面填入模板</Button>
        <Button type="submit" size="sm" disabled={run.isPending || !packet.trim()}>{run.isPending ? "正在回放" : "运行对照"}</Button>
      </div>
    </form>
    {run.isError ? <ApiErrorAlert error={run.error} /> : null}
    {run.data ? <div className="mt-4 flex min-w-0 flex-col gap-3" aria-live="polite">
      <p>{run.data.start} 至 {run.data.end} · {run.data.sessions} 个交易日 · 初始资金 {amount.format(run.data.initial_cash)} 元</p>
      <details><summary className="cursor-pointer">回放输入摘要</summary><p className="mt-1 break-all font-mono text-xs text-muted-foreground">{run.data.input_fingerprint}</p></details>
      <Table aria-label="成本后回放对照">
        <TableHeader><TableRow>{["实验版本", "期内净收益", "相对等权基准", "总佣金（元）", "成交额 / 初始资金", "成交笔数", "执行与持仓"].map((label) => <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{run.data.versions.map((row) => <TableRow key={row.version}>
          <TableCell>{row.version}<span className="block text-muted-foreground">{rotationVersions[row.version]}</span></TableCell>
          <TableCell className="tabular-nums">{pct(row.net_return)}</TableCell><TableCell className="tabular-nums">{pct(row.excess_vs_equal_weight)}</TableCell>
          <TableCell className="tabular-nums">{amount.format(row.fees)}</TableCell><TableCell className="tabular-nums">{amount.format(row.turnover)} 倍</TableCell>
          <TableCell className="tabular-nums">{row.fills}</TableCell><TableCell>
            <span>{Object.entries(row.execution_issues).map(([key, count]) => `${labels[key] ?? "执行待核对"} ${count}`).join("、") || "无执行缺口"}</span>
            <span className="block text-muted-foreground">期末持仓 {Object.keys(row.final_positions).length} 只</span>
          </TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </div> : null}
  </details>;
}
