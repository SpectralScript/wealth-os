import { useId } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import type { ResearchEvidence, SentimentPlan } from "@/lib/api/research-judgments";

import { ResearchJsonFields } from "./research-json-fields";
import { downloadResearchJson } from "./research-download";

export const sentimentNames = { F1: "短线情绪修复", F2: "短线事件与题材扩散" } as const;
export const sentimentModules = {
  F1A: "恐慌后的情绪修复", F1B: "主线首次分歧后再转强",
  F2A: "新事件首次启动", F2B: "直接受益标的的滞后扩散",
} as const;
export const sentimentArms = { F1: ["F1A", "F1B"], F2: ["F2A", "F2B"] } as const;
export const boards = { main: "主板", star: "科创板", chinext: "创业板", beijing: "北交所" };

export type SentimentDraft = { scope: SentimentPlan["snapshot"]["scope"]; evidence: string; packet: string };

export function initialSentimentDraft(plan?: SentimentPlan, scope: SentimentDraft["scope"] = "F1"): SentimentDraft {
  return { scope: plan?.snapshot.scope ?? scope, evidence: plan?.evidence_id ?? "",
    packet: plan ? JSON.stringify({ snapshot: plan.snapshot, policy: plan.policy }, null, 2) : "" };
}

function readPacket(text: string): Pick<SentimentPlan, "snapshot" | "policy"> | undefined {
  try {
    const raw = JSON.parse(text);
    const packet = raw?.plan ?? raw;
    if (packet?.snapshot?.segment && Array.isArray(packet.snapshot.calendar) && Array.isArray(packet.snapshot.observations)) return packet;
  } catch {
    return undefined;
  }
}

export function submittedSentimentPlan(draft: SentimentDraft): SentimentPlan | undefined {
  const input = readPacket(draft.packet);
  if (draft.evidence && input) return {
    evidence_id: draft.evidence, snapshot: { ...input.snapshot, scope: draft.scope }, policy: input.policy,
  };
}

const template = {
  snapshot: {
    segment: { board: "main", band: "10", rule_period: "" },
    formed_on: "", as_of: "", calendar: [],
    observations: [
      { day: "", known_at: "", universe: 0, suspended: 0, systemic_veto: null, portfolio_veto: null, benchmark_return: null,
        bars: [{ symbol: "", previous: null, opening: null, high: null, low: null, close: null,
          upper: null, lower: null, turnover_yuan: null, board: "main", limit_reference: null, risk_veto: null }] },
    ],
    themes: [{ symbol: "", theme: "", known_at: "", effective_on: "", effective_until: null, role: null, evidence_id: null }],
    events: [],
  },
  policy: { profile: "f_core", history: 120, min_coverage: 0.8, confirmation_time: "10:00", submodule: null },
};

function templateFor(scope: SentimentDraft["scope"]) {
  return { ...template, snapshot: { ...template.snapshot, scope, events: scope === "F1" ? [] : [{
    event_id: "", cluster_id: "", theme: "", occurred_at: "", first_public_at: "", known_at: "",
    impact: "short_term", evidence_id: "", rationale: "",
    score: { reliability: 0, novelty: 0, significance: 0, transmission: 0, market_response: 0, remaining_space: 0 },
  }] } };
}

export function SentimentPlanFields({ draft, evidence, onChange, disabled, onLoad, loading }: {
  draft: SentimentDraft; evidence: ResearchEvidence[]; onChange: (value: SentimentDraft) => void;
  disabled: boolean; onLoad?: () => void; loading?: boolean;
}) {
  const id = useId();
  const patch = (patch: Partial<SentimentDraft>) => onChange({ ...draft, ...patch });
  const input = readPacket(draft.packet);
  const invalid = draft.packet.trim() && !input;
  const core = input?.policy?.profile === "f_core";
  function updatePolicy(policy: Partial<NonNullable<SentimentPlan["policy"]>>) {
    if (input) patch({ packet: JSON.stringify({ ...input, policy: { ...input.policy, ...policy } }, null, 2) });
  }
  const facts = evidence.filter((row) => row.category === "fact");
  return <FieldGroup className="gap-3">
    <Field><FieldLabel htmlFor={`${id}-scope`}>短线实验</FieldLabel>
      <Select value={draft.scope} onValueChange={(value) => {
        const scope = value as SentimentDraft["scope"];
        patch(input ? { scope, packet: JSON.stringify({ ...input, policy: { ...input.policy, submodule: null } }, null, 2) } : { scope });
      }} disabled={disabled}>
        <SelectTrigger id={`${id}-scope`} className="w-full"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>{Object.entries(sentimentNames).map(([key, label]) =>
          <SelectItem key={key} value={key}>{strategyDisplayCode(key)} · {label}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </Field>
    {core ? <FieldGroup layout="pair">
      <Field><FieldLabel htmlFor={`${id}-submodule`}>研究分支</FieldLabel>
        <Select value={input?.policy?.submodule ?? "both"} disabled={disabled}
          onValueChange={(submodule) => updatePolicy({ submodule: submodule === "both" ? null : submodule as keyof typeof sentimentModules })}>
          <SelectTrigger id={`${id}-submodule`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup><SelectItem value="both">两条分支独立比较</SelectItem>
            {sentimentArms[draft.scope].map((code) => <SelectItem key={code} value={code}>{strategyDisplayCode(code)} · {sentimentModules[code]}</SelectItem>)}
          </SelectGroup></SelectContent>
        </Select>
      </Field>
      <Field><FieldLabel htmlFor={`${id}-confirmation`}>次日盘中确认（北京时间）</FieldLabel>
        <Select value={input?.policy?.confirmation_time ?? "10:00"} disabled={disabled}
          onValueChange={(value) => updatePolicy({ confirmation_time: value as "09:45" | "10:00" | "10:30" })}>
          <SelectTrigger id={`${id}-confirmation`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{["09:45", "10:00", "10:30"].map((value) =>
            <SelectItem value={value} key={value}>{value}</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
      </Field>
    </FieldGroup> : null}
    <Field><FieldLabel htmlFor={`${id}-source`}>历史截面来源</FieldLabel>
      <Select value={draft.evidence} onValueChange={(evidence) => patch({ evidence })} disabled={disabled}>
        <SelectTrigger id={`${id}-source`} className="w-full"><SelectValue placeholder="选择本页来源可用的事实" /></SelectTrigger>
        <SelectContent><SelectGroup>{facts.map((item) => <SelectItem key={item.id} value={item.id}>{item.title}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </Field>
    <ResearchJsonFields maxMb={32} label="历史分组与事件资料（JSON）" disabled={disabled} value={draft.packet}
      onChange={(packet) => patch({ packet })} onError={(packet) => patch({ packet })}
      error={invalid ? draft.packet.endsWith("。") ? draft.packet : "请提供板块与制度分组、交易日历及观察数组。" : undefined}
      help="每个方案使用同一板块、限价档位及制度时期。逐日提供母集、原价、限价、市场基准及风险判断。核心和直接受益标的须关联当时可知的项目事实。" />
    <InlineGroup align="stretch">
      <Button type="button" size="sm" variant="outline" disabled={disabled || Boolean(draft.packet)} onClick={() => patch({
        packet: JSON.stringify(templateFor(draft.scope), null, 2),
      })}>填入字段模板</Button>
      <Button type="button" size="sm" variant="outline" onClick={() =>
        downloadResearchJson(`短线研究模板-${strategyDisplayCode(draft.scope)}.json`, templateFor(draft.scope))}>下载截面模板</Button>
      {onLoad ? <Button type="button" size="sm" variant="outline" disabled={disabled || loading || Boolean(draft.packet)} onClick={onLoad}>
        {loading ? "正在读取上一版" : "载入上一版资料"}
      </Button> : null}
    </InlineGroup>
    {facts.length ? <details>
      <summary className="cursor-pointer text-sm font-medium">本页事实编号</summary>
      <ul className="mt-2 flex flex-col gap-1 text-sm">{facts.map((item) => <li key={item.id}>
        {item.title} <code className="break-all text-muted-foreground">{item.id}</code>
      </li>)}</ul>
    </details> : null}
  </FieldGroup>;
}
