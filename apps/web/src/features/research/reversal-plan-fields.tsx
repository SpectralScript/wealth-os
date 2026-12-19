import { useId } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import type { ResearchEvidence, ReversalPlan } from "@/lib/api/research-judgments";

import { ResearchJsonFields } from "./research-json-fields";

export const reversalNames = { E1: "个股残差反转", E2: "事件冲击修复（历史专题）" } as const;
export const eventKinds: Record<string, string> = {
  temporary_operation: "短期经营扰动", one_off_loss: "一次性损失", clarified_information: "已澄清的信息冲击",
  non_information_selloff: "非信息性集中抛售", rumor: "未经核实的传闻", governance: "重大治理问题", structural_deterioration: "持续性价值恶化",
};

export type ReversalDraft = { scope: ReversalPlan["scope"]; evidence: string; packet: string };

export function initialReversalDraft(plan?: ReversalPlan, scope: ReversalPlan["scope"] = "E1"): ReversalDraft {
  return { scope: plan?.scope ?? scope, evidence: plan?.evidence_id ?? "", packet: plan ?
    JSON.stringify({ snapshot: plan.snapshot, policy: plan.policy, events: plan.events }, null, 2) : "" };
}

function readPlan(text: string): Pick<ReversalPlan, "snapshot" | "events" | "policy"> | undefined {
  try {
    const contents = JSON.parse(text);
    const parsed = contents?.plan ?? contents;
    if (parsed?.snapshot && ["calendar", "market", "sectors", "stocks"].every((key) => Array.isArray(parsed.snapshot[key]))
      && (parsed.events == null || Array.isArray(parsed.events))) {
      return { snapshot: parsed.snapshot, events: parsed.events, policy: parsed.policy };
    }
  } catch {
    return undefined;
  }
}

export function submittedReversalPlan(draft: ReversalDraft): ReversalPlan | undefined {
  const value = readPlan(draft.packet);
  if (draft.evidence && value) return {
    ...value, scope: draft.scope, evidence_id: draft.evidence,
    policy: { ...value.policy, profile: draft.scope === "E2" ? "legacy" : value.policy?.profile ?? "e_core" },
  };
}

const template = {
  snapshot: {
    formed_on: "", as_of: "", calendar: [], benchmark: "",
    market: [{ day: "", known_at: "", close: null, regime: "M0", risk_veto: null }],
    sectors: [{ code: "", name: "", index: "", known_at: "", effective_on: "", bars: [{ day: "", known_at: "", close: null }] }],
    stocks: [{ symbol: "", name: "", sector: "", known_at: "", effective_on: "", listed_on: "", bars: [
      { day: "", known_at: "", high: null, low: null, close: null, raw_close: null, eligible: null, negative_event: null, amount_yuan: null,
        float_market_value: null, sell_pressure_locked: null },
    ] }],
  },
  policy: { estimation: 120, minimum_universe: 10, tail_fraction: 0.1 },
  events: [],
};

export function ReversalPlanFields({ draft, evidence, onChange, disabled, onLoad, loading }: {
  draft: ReversalDraft; evidence: ResearchEvidence[]; onChange: (value: ReversalDraft) => void; disabled: boolean;
  onLoad?: () => void; loading?: boolean;
}) {
  const id = useId();
  const patch = (change: Partial<ReversalDraft>) => onChange({ ...draft, ...change });
  const invalid = Boolean(draft.packet.trim() && !readPlan(draft.packet));
  const facts = evidence.filter((item) => item.category === "fact");
  return <FieldGroup className="gap-3">
    <Field><FieldLabel htmlFor={`${id}-scope`}>反转研究范围</FieldLabel>
      <Select value={draft.scope} onValueChange={(scope) => patch({ scope: scope as ReversalDraft["scope"] })} disabled={disabled}>
        <SelectTrigger id={`${id}-scope`} className="w-full"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>{Object.entries(reversalNames).map(([scope, label]) =>
          <SelectItem key={scope} value={scope}>{strategyDisplayCode(scope)} · {label}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </Field>
    <Field><FieldLabel htmlFor={`${id}-fact`}>冻结量价来源</FieldLabel>
      <Select value={draft.evidence} onValueChange={(evidence) => patch({ evidence })} disabled={disabled}>
        <SelectTrigger id={`${id}-fact`} className="w-full"><SelectValue placeholder="选择本页来源可用的事实" /></SelectTrigger>
        <SelectContent><SelectGroup>{facts.map((item) => <SelectItem key={item.id} value={item.id}>{item.title}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </Field>
    <ResearchJsonFields value={draft.packet} disabled={disabled}
      error={invalid ? draft.packet.endsWith("。") ? draft.packet : "请提供含交易日历、市场、行业与股票序列的 JSON。" : undefined}
      label="冻结量价与事前事件（JSON）"
      help="使用当时可知的复权高低价和收盘价。个股残差反转研究在个股观察中登记经营风险审核。事件冲击修复研究在事件中关联原始证据及其可知时间，每次修订沿用原事件编号和发生时间。"
      onChange={(packet) => patch({ packet })} onError={(packet) => patch({ packet })} />
    <InlineGroup align="stretch">
      <Button type="button" variant="outline" size="sm" disabled={disabled || Boolean(draft.packet)} onClick={() => patch({
        packet: JSON.stringify({ ...template, events: draft.scope === "E1" ? [] : [{
          event_id: "", symbol: "", occurred_at: "", known_at: "", kind: "clarified_information",
          verified: true, impact_sessions: null, evidence_id: "", rationale: "",
        }] }, null, 2),
      })}>填入字段模板</Button>
      {onLoad ? <Button type="button" variant="outline" size="sm" disabled={disabled || loading || Boolean(draft.packet)} onClick={onLoad}>
        {loading ? "正在读取上一版" : "载入上一版资料"}
      </Button> : null}
    </InlineGroup>
    {draft.scope === "E2" && facts.length ? <details>
      <summary className="cursor-pointer text-sm font-medium">本页事实编号与事件类型</summary>
      <ul className="mt-2 flex flex-col gap-1 text-sm">{facts.map((item) => <li key={item.id}>
        {item.title} <code className="break-all text-muted-foreground">{item.id}</code></li>)}</ul>
      <ul className="mt-2 flex flex-col gap-1 text-sm">{Object.entries(eventKinds).map(([kind, label]) =>
        <li key={kind}>{label} <code className="text-muted-foreground">{kind}</code></li>)}</ul>
    </details> : null}
  </FieldGroup>;
}
