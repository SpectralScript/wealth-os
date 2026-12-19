"use client";

import { InputField } from "@/components/ui/input-field";
import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useId, useState, type FormEvent } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { previewProfit, type PreviewInput } from "@/lib/api/protection-research";

import type { JudgmentAccess } from "./research-evidence";

const Chart = dynamic(() => import("./protection-chart").then((module) => module.ProtectionChart));
const initial: PreviewInput = { entry: 100, peak: 150, price: 130, trail: { activation_r: 1, atr_multiple: 3 } };
const pct = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });

export function ProtectionPreview({ access }: { access: JudgmentAccess }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState(initial);
  const query = useQuery({ queryKey: ["protection-preview", access.owner, access.id, input], enabled: open, retry: false,
    queryFn: () => previewProfit(access.token, access.id, input) });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const number = (name: string) => Number(values.get(name));
    setInput({
      entry: number("entry"), peak: number("peak"), price: number("price"),
      trail: { activation_r: number("activation"), atr_multiple: number("multiple") },
    });
  }
  const outputs = query.data;
  const first = outputs?.simulation.find((point) => point.first_trigger);
  return <section className="flex min-w-0 flex-col gap-3" aria-label="动态保护和浮盈回吐演示">
    <Button type="button" variant="outline" size="sm" className="w-fit" aria-expanded={open}
      onClick={() => setOpen((value) => !value)}>{open ? "收起参数演示" : "打开保护参数与浮盈回吐演示"}</Button>
    {open ? <>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <FieldGroup layout="triple">
          <Field><FieldLabel htmlFor={`${id}-activation`}>利润保护激活</FieldLabel>
            <Select name="activation" defaultValue={String(input.trail.activation_r)}>
              <SelectTrigger id={`${id}-activation`} className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{["立即", "1R", "2R", "3R"].map((label, i) => <SelectItem key={label} value={String(i)}>{label}</SelectItem>)}</SelectGroup></SelectContent>
            </Select></Field>
          <InputField label="ATR 倍数" id={`${id}-multiple`} name="multiple" type="number" min={0.1} max={20} step={0.1} defaultValue={input.trail.atr_multiple} required />
          {([
            ["entry", "初始参与价（元）", input.entry], ["peak", "持有期间最高价（元）", input.peak], ["price", "当前价（元）", input.price],
          ] as const).map(([name, label, value]) => <Field key={name}><FieldLabel htmlFor={`${id}-${name}`}>{label}</FieldLabel>
            <Input id={`${id}-${name}`} name={name} type="number" min={0.01} max={1000000} step={0.01} defaultValue={value} required /></Field>)}
        </FieldGroup>
        <FieldDescription>保护曲线使用独立的虚构路径，固定参与价 100 元及风险距离 10 元。三个价格输入用于回吐计算。</FieldDescription>
        <Button type="submit" size="sm" className="w-fit" disabled={query.isFetching}>重算演示</Button>
      </form>
      {query.isPending ? <LoadingState>正在计算保护线</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {outputs ? <>
        <FactGrid columns={3} className="gap-2 text-sm">
          {([
            ["最大浮盈", outputs.profit.peak_gain], ["当前浮盈", outputs.profit.current_gain],
            ["从最高点回撤", outputs.profit.price_drawdown], ["浮盈回吐率（PGR）", outputs.profit.giveback], ["保留的峰值利润", outputs.profit.retained],
          ] as const).map(([label, value]) => <div key={label}><dt className="text-muted-foreground">{label}</dt>
            <dd className="tabular-nums">{value == null ? "尚无正峰值浮盈" : pct.format(value)}</dd></div>)}
        </FactGrid>
        <p className="text-sm text-muted-foreground">{first ? `虚构路径第 ${first.session} 期首次触发，当期收盘 ${first.close} 元。` : "虚构路径内暂无触发。"}触发仅标记规则时点，成交由后续回放确认。</p>
        <Chart points={outputs.simulation.map((row) => ({
          label: String(row.session), price: row.close, line: row.active_line, trigger: row.first_trigger,
        }))} />
      </> : null}
    </> : null}
  </section>;
}
