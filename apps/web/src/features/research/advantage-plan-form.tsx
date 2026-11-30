import { useMutation, useQuery } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { marketV5Label } from "@/features/market/market-mechanisms";
import { strategyCodes, strategyLabel } from "@/features/strategies/strategy-board-config";
import { fetchFactorResearchCards, freezeAdvantageStudy, type AdvantageCreate, type AdvantageStudy } from "@/lib/api/advantage-research";
import { createRequestId } from "@/lib/api/core";

import type { JudgmentAccess } from "./research-evidence";

const regimes = ["M1", "M2", "M3", "M4", "M5", "M6"] as const;
type Plan = AdvantageCreate["plan"];
type FactorCondition = { id: string; code: string };

export function AdvantagePlanForm({ access, onCreated }: { access: JudgmentAccess; onCreated: (study: AdvantageStudy) => void }) {
  const uid = useId();
  const [kind, setKind] = useState<Plan["kind"]>("edge");
  const [design, setDesign] = useState<AdvantageCreate["design"]>("retrospective_holdout");
  const [factor, setFactor] = useState("");
  const [strategy, setStrategy] = useState<NonNullable<Plan["strategy"]>>("C1");
  const [regime, setRegime] = useState<NonNullable<Plan["regime"]>>("M2");
  const [direction, setDirection] = useState("1");
  const [start, setStart] = useState("");
  const [validation, setValidation] = useState("");
  const [end, setEnd] = useState("");
  const [error, setError] = useState("");
  const [filters, setFilters] = useState<FactorCondition[]>([]);
  const [requestKey] = useState(createRequestId);
  const cards = useQuery({ queryKey: ["factor-research-cards", access.owner],
    queryFn: ({ signal }) => fetchFactorResearchCards(access.token, signal), retry: false });
  const command = useMutation({
    mutationFn: (form: AdvantageCreate) => freezeAdvantageStudy(access.token, access.id, form, requestKey), onSuccess: onCreated,
  });
  const isFactor = kind === "factor";
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!start || !validation || !end || isFactor && !factor) return;
    const fields = new FormData(event.currentTarget);
    const conditions = isFactor ? [] : filters.map(({ id, code }) => {
      const lower = String(fields.get(`${id}-lower`) ?? "");
      const upper = String(fields.get(`${id}-upper`) ?? "");
      return { code, lower: lower ? Number(lower) : null, upper: upper ? Number(upper) : null };
    });
    if (conditions.some((row) => !row.code || (row.lower == null && row.upper == null) ||
        (row.lower != null && row.upper != null && row.lower > row.upper)) ||
        new Set(conditions.map((row) => row.code)).size !== conditions.length) {
      setError("请为每项匹配选择不同的变量，至少填写一侧边界，并检查上下界顺序。");
      return;
    }
    setError("");
    const alternatives = String(fields.get("parameters") ?? "").split(/[，,]/).map((item) => item.trim()).filter(Boolean);
    command.mutate({
      title: String(fields.get("title") ?? ""), design,
      plan: {
        kind, start, validation_start: validation, end,
        horizon: Number(fields.get("horizon")), benchmark: String(fields.get("benchmark") ?? ""),
        universe: String(fields.get("universe") ?? ""), execution: String(fields.get("execution") ?? ""),
        costs: String(fields.get("costs") ?? ""), parameters: String(fields.get("specification") ?? ""),
        ...(isFactor ? { factor, direction: Number(direction) as 1 | -1,
          parameter_variants: ["base", ...alternatives] } : {
          strategy, regime, conditions,
          minimum_clusters: Number(fields.get("minimum_clusters")), health_window: Number(fields.get("health_window")),
        }),
      },
    });
  }
  return <form className="flex flex-col gap-4" onSubmit={submit}>
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      <Field><FieldLabel htmlFor={`${uid}-title`}>研究名称</FieldLabel>
        <Input id={`${uid}-title`} name="title" required maxLength={160} disabled={command.isPending} /></Field>
      <Field><FieldLabel htmlFor={`${uid}-kind`}>检验类型</FieldLabel>
        <Select value={kind} onValueChange={(value) => { setKind(value as Plan["kind"]); setError(""); }} disabled={command.isPending}>
          <SelectTrigger id={`${uid}-kind`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup><SelectItem value="edge">条件净收益</SelectItem><SelectItem value="factor">因子有效性</SelectItem></SelectGroup></SelectContent>
        </Select>
      </Field>
      {isFactor ? <>
        <Field><FieldLabel htmlFor={`${uid}-factor`}>候选收益因子</FieldLabel>
          <Select value={factor} onValueChange={setFactor} disabled={command.isPending || cards.isPending}>
            <SelectTrigger id={`${uid}-factor`} className="w-full"><SelectValue placeholder="选择候选收益因子" /></SelectTrigger>
            <SelectContent><SelectGroup>{(cards.data ?? []).filter((row) => row.role === "alpha").map((row) =>
              <SelectItem key={row.code} value={row.code}>{row.name}</SelectItem>)}</SelectGroup></SelectContent>
          </Select>
          {cards.isError ? <ApiErrorAlert error={cards.error} onRetry={() => void cards.refetch()} /> : null}
        </Field>
        <Field><FieldLabel htmlFor={`${uid}-direction`}>排序方向</FieldLabel>
          <Select value={direction} onValueChange={setDirection} disabled={command.isPending}>
            <SelectTrigger id={`${uid}-direction`} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup><SelectItem value="1">高分优先</SelectItem><SelectItem value="-1">低分优先</SelectItem></SelectGroup></SelectContent>
          </Select>
        </Field>
      </> : <>
        <Field><FieldLabel htmlFor={`${uid}-strategy`}>子策略</FieldLabel>
          <Select value={strategy} onValueChange={(value) => setStrategy(value as typeof strategy)} disabled={command.isPending}>
            <SelectTrigger id={`${uid}-strategy`} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>{strategyCodes.map((key) => <SelectItem key={key} value={key}>{strategyLabel(key)}</SelectItem>)}</SelectGroup></SelectContent>
          </Select>
        </Field>
        <Field><FieldLabel htmlFor={`${uid}-regime`}>匹配市场环境</FieldLabel>
          <Select value={regime} onValueChange={(value) => setRegime(value as typeof regime)} disabled={command.isPending}>
            <SelectTrigger id={`${uid}-regime`} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>{regimes.map((key) => <SelectItem key={key} value={key}>{marketV5Label(key)}</SelectItem>)}</SelectGroup></SelectContent>
          </Select>
        </Field>
      </>}
      <Field><FieldLabel htmlFor={`${uid}-benchmark`}>同期基准</FieldLabel>
        <Input id={`${uid}-benchmark`} name="benchmark" required maxLength={160} disabled={command.isPending} /></Field>
      <Field><FieldLabel htmlFor={`${uid}-horizon`}>持有窗口（交易日）</FieldLabel>
        <Input id={`${uid}-horizon`} name="horizon" type="number" defaultValue={5} min={1} max={250} step={1} required disabled={command.isPending} /></Field>
      <Field><FieldLabel htmlFor={`${uid}-design`}>验证设计</FieldLabel>
        <Select value={design} onValueChange={(value) => setDesign(value as typeof design)} disabled={command.isPending}>
          <SelectTrigger id={`${uid}-design`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>
            <SelectItem value="retrospective_holdout">历史留出检验</SelectItem><SelectItem value="prospective">事前登记的前向检验</SelectItem>
          </SelectGroup></SelectContent>
        </Select>
      </Field>
      {([
        ["start", "参照期起始", start, setStart], ["validation", "验证期起始", validation, setValidation], ["end", "最晚形成日", end, setEnd],
      ] as const).map(([key, label, value, setter]) => <Field key={key}>
        <FieldLabel htmlFor={`${uid}-${key}`}>{label}</FieldLabel>
        <DatePicker id={`${uid}-${key}`} aria-label={label} value={value} onChange={setter} disabled={command.isPending} />
      </Field>)}
      {!isFactor ? <>
        <Field><FieldLabel htmlFor={`${uid}-clusters`}>最少有效区块</FieldLabel>
          <Input id={`${uid}-clusters`} name="minimum_clusters" type="number" min={4} max={50} step={1} defaultValue={8} disabled={command.isPending} required />
          <FieldDescription>置信区间和健康度复核所需的最低样本门槛。</FieldDescription>
        </Field>
        <Field><FieldLabel htmlFor={`${uid}-health`}>健康度窗口（交易日）</FieldLabel>
          <Input id={`${uid}-health`} name="health_window" type="number" min={5} max={60} step={1} defaultValue={5} disabled={command.isPending} required />
        </Field>
      </> : null}
    </FieldGroup>
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      {([
        ["universe", "历史可投母集", "证券类型、纳入条件和历史成分口径"],
        ["execution", "信号与执行口径", "形成时点、成交规则及未成交处理"],
        ["costs", "成本与约束", "佣金、滑点、税费和流动性口径"],
        ["specification", "冻结参数说明", "基础参数、对照值及使用的计算版本"],
      ] as const).map(([name, label, placeholder]) => <Field key={name}>
        <FieldLabel htmlFor={`${uid}-${name}`}>{label}</FieldLabel>
        <Textarea id={`${uid}-${name}`} name={name} rows={2} maxLength={1500} required placeholder={placeholder} disabled={command.isPending} />
      </Field>)}
    </FieldGroup>
    {isFactor ? <Field><FieldLabel htmlFor={`${uid}-params`}>补充参数版本（可选）</FieldLabel>
      <Input id={`${uid}-params`} name="parameters" maxLength={130} aria-describedby={`${uid}-params-help`} disabled={command.isPending} />
      <FieldDescription id={`${uid}-params-help`}>已有 base 组。可用逗号分隔其他参数组名，并用相同标签输入各组因子值。</FieldDescription>
    </Field> : <section className="flex flex-col gap-3" aria-label="因子匹配范围">
      {filters.map(({ id, code }, index) => <FieldGroup className="grid gap-3 sm:grid-cols-3" key={id}>
        <Field><FieldLabel htmlFor={`${id}-code`}>匹配变量 {index + 1}</FieldLabel>
          <Select value={code} onValueChange={(value) => {
            setError("");
            setFilters((previous) => previous.map((row) => row.id === id ? { id, code: value } : row));
          }} disabled={command.isPending}>
            <SelectTrigger id={`${id}-code`} className="w-full"><SelectValue placeholder="选择研究变量" /></SelectTrigger>
            <SelectContent><SelectGroup>{(cards.data ?? []).filter((row) => row.role !== "management").map((row) =>
              <SelectItem key={row.code} value={row.code}>{row.name}</SelectItem>)}</SelectGroup></SelectContent>
          </Select>
        </Field>
        <Field><FieldLabel htmlFor={`${id}-lower`}>下界</FieldLabel>
          <Input id={`${id}-lower`} name={`${id}-lower`} type="number" step="any" disabled={command.isPending} /></Field>
        <Field><FieldLabel htmlFor={`${id}-upper`}>上界</FieldLabel>
          <Input id={`${id}-upper`} name={`${id}-upper`} type="number" step="any" disabled={command.isPending} /></Field>
        <Button type="button" size="sm" variant="outline" className="w-fit" disabled={command.isPending}
          onClick={() => { setError(""); setFilters((previous) => previous.filter((row) => row.id !== id)); }}>移除条件 {index + 1}</Button>
      </FieldGroup>)}
      {error ? <FieldError>{error}</FieldError> : null}
      {cards.isError ? <ApiErrorAlert error={cards.error} onRetry={() => void cards.refetch()} /> : null}
      {filters.length < 4 ? <Button type="button" size="sm" variant="outline" className="w-fit" disabled={command.isPending || !cards.data}
        onClick={() => {
          const id = createRequestId();
          setFilters((previous) => [...previous, { id, code: "" }]);
        }}>添加匹配条件</Button> : null}
    </section>}
    {command.isError ? <ApiErrorAlert error={command.error} /> : null}
    <Button type="submit" className="w-fit" disabled={command.isPending || !start || !validation || !end || isFactor && !factor}>
      {command.isPending ? "正在冻结" : "冻结研究方案"}
    </Button>
  </form>;
}
