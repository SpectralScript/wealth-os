import { useMutation, useQuery } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Pager } from "@/components/ui/cursor-pager";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { familyShortLabels } from "@/features/strategies/strategy-evidence-labels";
import { strategyCodes, strategyLabel } from "@/features/strategies/strategy-board-config";
import { createRequestId } from "@/lib/api/core";
import { createFusionStudy, type FusionPlan, type FusionStudy } from "@/lib/api/research-fusion";
import { fetchResearchHypotheses } from "@/lib/api/research-judgments";

import type { JudgmentAccess } from "./research-evidence";

export const fusionModes = { blind: "历史盲测", forward: "前向纸面验证" };
const relianceRows = [
  ["财务分析", "高", "中", "低", "低", "高", "低"],
  ["产业研究", "高", "中", "中", "中", "中", "低"],
  ["事件分析", "高", "低", "中", "中", "高", "高"],
  ["量化排序", "高", "高", "高", "高", "高", "高"],
  ["价格确认", "高", "高", "高", "高", "高", "高"],
  ["微观结构", "低", "低", "中", "低", "中", "高"],
];
const protocols = [
  ["universe", "历史可投母集", "纳入条件、机会来源以及共同研究范围"],
  ["quant_rule", "量化基线", "固定信号、可知时点及量化基准版本"],
  ["human_protocol", "独立主观研究口径", "可见材料、纳入与反证标准、盲测遮蔽范围"],
  ["execution_costs", "一致的模拟资金、成交与成本", "三组等额独立账户、成交、未成交、费用和资金约束"],
] as const;

export function FusionPlanForm({ access, onCreated }: { access: JudgmentAccess; onCreated: (row: FusionStudy) => void }) {
  const id = useId();
  const [cursor, setCursor] = useState("");
  const [hypothesis, setHypothesis] = useState("");
  const [mode, setMode] = useState<FusionPlan["mode"]>("blind");
  const [strategy, setStrategy] = useState<FusionPlan["strategy"]>("A2");
  const [request] = useState(createRequestId);
  const [error, setError] = useState("");
  const hypotheses = useQuery({ queryKey: ["fusion-hypothesis-options", access.owner, access.id, cursor], retry: false,
    queryFn: ({ signal }) => fetchResearchHypotheses(access.token, access.id, cursor, signal) });
  const active = (hypotheses.data?.items ?? []).filter((item) => item.status === "active");
  const creation = useMutation({ mutationFn: (plan: FusionPlan) => createFusionStudy(access.token, access.id, plan, request), onSuccess: onCreated });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!active.some((item) => item.id === hypothesis)) return;
    const values = new FormData(event.currentTarget);
    const read = (name: string) => String(values.get(name) ?? "").trim();
    const calendar = read("calendar").split(/[\s,，]+/u).filter(Boolean);
    if (calendar.length < 2 || calendar.some((day, index) => !/^\d{4}-\d{2}-\d{2}$/u.test(day) ||
        (index > 0 && day <= calendar[index - 1]))) {
      setError("请按 YYYY-MM-DD 录入至少两个严格递增的交易日。");
      return;
    }
    setError("");
    creation.mutate({
      title: read("title"), hypothesis_id: hypothesis, mode, strategy, calendar, horizon: Number(read("horizon")),
      universe: read("universe"), quant_rule: read("quant_rule"), human_protocol: read("human_protocol"), execution_costs: read("execution_costs"),
    });
  }
  return <form onSubmit={submit} className="flex flex-col gap-4">
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      <Field><FieldLabel htmlFor={`${id}-title`}>研究名称</FieldLabel>
        <Input id={`${id}-title`} name="title" required maxLength={160} disabled={creation.isPending} /></Field>
      <Field><FieldLabel htmlFor={`${id}-hypothesis`}>有效假设版本</FieldLabel>
        <Select value={hypothesis} onValueChange={setHypothesis} disabled={creation.isPending || !active.length}>
          <SelectTrigger id={`${id}-hypothesis`} className="w-full"><SelectValue placeholder="选择有效假设" /></SelectTrigger>
          <SelectContent><SelectGroup>{active.map((item) => <SelectItem key={item.id} value={item.id}>{item.title} · 第 {item.version} 版</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
        {hypotheses.isError ? <ApiErrorAlert error={hypotheses.error} onRetry={() => void hypotheses.refetch()} /> : null}
        {hypotheses.data && !active.length ? <FieldDescription>本页暂无有效假设。<a href="#hypotheses" className="underline underline-offset-4">查看研究假设</a></FieldDescription> : null}
        {hypotheses.data && (cursor || hypotheses.data.next_cursor) ? <Pager cursor={cursor} next={hypotheses.data.next_cursor}
          onChange={(value) => { setHypothesis(""); setCursor(value); }} disabled={hypotheses.isFetching || creation.isPending} /> : null}
      </Field>
      <Field><FieldLabel htmlFor={`${id}-strategy`}>子策略</FieldLabel>
        <Select value={strategy} onValueChange={(value) => setStrategy(value as typeof strategy)} disabled={creation.isPending}>
          <SelectTrigger id={`${id}-strategy`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{strategyCodes.map((item) => <SelectItem key={item} value={item}>{strategyLabel(item)}</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
        {strategy === "A2" || strategy === "E2" ? <FieldDescription>重点复核产业传导或事件造成的真实价值变化。</FieldDescription>
          : strategy.startsWith("F") ? <FieldDescription>重点核对分钟盘口、限价队列与隔夜成交风险。</FieldDescription>
            : strategy === "B1" ? <FieldDescription>优先冻结可复算的行业排序及 ETF 映射。</FieldDescription> : null}
      </Field>
      <Field><FieldLabel htmlFor={`${id}-mode`}>验证方式</FieldLabel>
        <Select value={mode} onValueChange={(value) => setMode(value === "forward" ? "forward" : "blind")} disabled={creation.isPending}>
          <SelectTrigger id={`${id}-mode`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{Object.entries(fusionModes).map(([value, label]) => <SelectItem key={value} value={value}>{label}</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
      </Field>
      <Field><FieldLabel htmlFor={`${id}-calendar`}>固定交易日历</FieldLabel>
        <Textarea id={`${id}-calendar`} name="calendar" rows={3} maxLength={10000} required disabled={creation.isPending} aria-describedby={`${id}-calendar-help`} />
        <FieldDescription id={`${id}-calendar-help`}>按 YYYY-MM-DD 每行一日，录入完整交易日与最后一笔结算日。前向方案从未来交易日开始。</FieldDescription>
        {error ? <FieldError>{error}</FieldError> : null}
      </Field>
      <Field><FieldLabel htmlFor={`${id}-horizon`}>形成至结算（交易日）</FieldLabel>
        <Input id={`${id}-horizon`} name="horizon" type="number" min={1} max={250} step={1} defaultValue={5} required disabled={creation.isPending} /></Field>
    </FieldGroup>
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">策略研究依赖</summary>
      <Table aria-label="六大策略研究依赖"><TableHeader><TableRow>
        {["任务", ...Object.values(familyShortLabels)].map((cell) => <TableHead key={cell} scope="col">{cell}</TableHead>)}
      </TableRow></TableHeader><TableBody>{relianceRows.map(([label, ...values]) => <TableRow key={label}>
        <TableCell>{label}</TableCell>{values.map((value, i) => <TableCell key={i}>{value}</TableCell>)}
      </TableRow>)}</TableBody></Table>
    </details>
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      {protocols.map(([name, label, help]) => <Field key={name}>
        <FieldLabel htmlFor={`${id}-${name}`}>{label}</FieldLabel>
        <Textarea id={`${id}-${name}`} name={name} rows={2} maxLength={1000} required disabled={creation.isPending} aria-describedby={`${id}-${name}-help`} />
        <FieldDescription id={`${id}-${name}-help`}>{help}</FieldDescription>
      </Field>)}
    </FieldGroup>
    {creation.isError ? <ApiErrorAlert error={creation.error} /> : null}
    <Button type="submit" className="w-fit" disabled={creation.isPending || !hypothesis}>
      {creation.isPending ? "正在冻结" : "冻结融合方案"}
    </Button>
  </form>;
}
