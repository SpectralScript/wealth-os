import { useId } from "react";

import { Button } from "@/components/ui/button";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { ResearchEvidence, SentimentPlan } from "@/lib/api/research-judgments";

import { ResearchJsonFields } from "./research-json-fields";

export const sentimentNames = { F1: "短线情绪修复", F2: "短线事件与题材扩散" } as const;
export const boards = { main: "主板", star: "科创板", chinext: "创业板", beijing: "北交所" };

export type SentimentDraft = { scope: SentimentPlan["snapshot"]["scope"]; evidence: string; packet: string };

export function initialSentimentDraft(plan?: SentimentPlan, scope: SentimentDraft["scope"] = "F1"): SentimentDraft {
  return { scope: plan?.snapshot.scope ?? scope, evidence: plan?.evidence_id ?? "",
    packet: plan ? JSON.stringify({ snapshot: plan.snapshot, policy: plan.policy }, null, 2) : "" };
}

function readPacket(text: string): Pick<SentimentPlan, "snapshot" | "policy"> | undefined {
  try {
    const packet = JSON.parse(text);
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
      { day: "", known_at: "", universe: 0, suspended: 0, systemic_veto: null,
        bars: [{ symbol: "", previous: null, opening: null, high: null, low: null, close: null,
          upper: null, lower: null, turnover_yuan: null, board: "main", limit_reference: null }] },
    ],
    themes: [{ symbol: "", theme: "", known_at: "", effective_on: "", effective_until: null }],
    events: [],
  },
  policy: { history: 20, min_coverage: 0.8, ice_window: 3, event_window: 5 },
};

export function SentimentPlanFields({ draft, evidence, onChange, disabled, onLoad, loading }: {
  draft: SentimentDraft; evidence: ResearchEvidence[]; onChange: (value: SentimentDraft) => void;
  disabled: boolean; onLoad?: () => void; loading?: boolean;
}) {
  const id = useId();
  const patch = (patch: Partial<SentimentDraft>) => onChange({ ...draft, ...patch });
  const invalid = draft.packet.trim() && !readPacket(draft.packet);
  const facts = evidence.filter((row) => row.category === "fact");
  return <FieldGroup className="gap-3">
    <Field><FieldLabel htmlFor={`${id}-scope`}>短线实验</FieldLabel>
      <Select value={draft.scope} onValueChange={(scope) => patch({ scope: scope as SentimentDraft["scope"] })} disabled={disabled}>
        <SelectTrigger id={`${id}-scope`} className="w-full"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>{Object.entries(sentimentNames).map(([key, label]) =>
          <SelectItem key={key} value={key}>{key} · {label}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </Field>
    <Field><FieldLabel htmlFor={`${id}-source`}>历史截面来源</FieldLabel>
      <Select value={draft.evidence} onValueChange={(evidence) => patch({ evidence })} disabled={disabled}>
        <SelectTrigger id={`${id}-source`} className="w-full"><SelectValue placeholder="选择本页来源可用的事实" /></SelectTrigger>
        <SelectContent><SelectGroup>{facts.map((item) => <SelectItem key={item.id} value={item.id}>{item.title}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </Field>
    <ResearchJsonFields maxMb={32} label="历史分组与事件资料（JSON）" disabled={disabled} value={draft.packet}
      onChange={(packet) => patch({ packet })} onError={(packet) => patch({ packet })}
      error={invalid ? draft.packet.endsWith("。") ? draft.packet : "请提供板块与制度分组、交易日历及观察数组。" : undefined}
      help="每个方案使用同一板块、限价档位及历史制度时期。逐日提供母集规模、停牌家数、原价与限价。题材映射和事件判断均须注明何时可知。" />
    <div className="flex flex-wrap gap-2">
      <Button type="button" size="sm" variant="outline" disabled={disabled || Boolean(draft.packet)} onClick={() => patch({
        packet: JSON.stringify({ ...template, snapshot: { ...template.snapshot, events: draft.scope === "F1" ? [] : [{
          event_id: "", theme: "", occurred_at: "", first_public_at: "", known_at: "", impact: "short_term", evidence_id: "", rationale: "",
        }] } }, null, 2),
      })}>填入字段模板</Button>
      {onLoad ? <Button type="button" size="sm" variant="outline" disabled={disabled || loading || Boolean(draft.packet)} onClick={onLoad}>
        {loading ? "正在读取上一版" : "载入上一版资料"}
      </Button> : null}
    </div>
    {draft.scope === "F2" && facts.length ? <details>
      <summary className="cursor-pointer text-sm font-medium">本页事实编号</summary>
      <ul className="mt-2 flex flex-col gap-1 text-sm">{facts.map((item) => <li key={item.id}>
        {item.title} <code className="break-all text-muted-foreground">{item.id}</code>
      </li>)}</ul>
    </details> : null}
  </FieldGroup>;
}
