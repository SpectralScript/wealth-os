import { useId } from "react";

import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { LeadingPlan, ResearchEvidence } from "@/lib/api/research-judgments";

export const leadingNames = { C1: "趋势突破", C2: "强势回踩修复", C3: "主线趋势加速" } satisfies Record<LeadingPlan["primary_shape"], string>;
type Shape = keyof typeof leadingNames;
export type LeadingDraft = { shape: Shape | "none"; evidence: string; confirmation: "0" | "2" | "3"; packet: string };

export function initialLeadingDraft(shape: LeadingDraft["shape"] = "none", plan?: LeadingPlan): LeadingDraft {
  const delay = plan?.policy?.confirmation_sessions;
  return { shape: plan?.primary_shape ?? shape, evidence: plan?.evidence_id ?? "", confirmation: delay === 3 ? "3" : delay === 2 ? "2" : "0",
    packet: plan ? JSON.stringify({ snapshot: plan.snapshot, policy: plan.policy }, null, 2) : "" };
}

function readPacket(data: string): { snapshot: LeadingPlan["snapshot"]; policy?: LeadingPlan["policy"] } | undefined {
  try {
    const value = JSON.parse(data);
    if (value?.snapshot && ["calendar", "market", "sectors", "stocks"].every((key) => Array.isArray(value.snapshot[key]))) return value;
  } catch {
    return undefined;
  }
}

export function submittedLeadingPlan(draft: LeadingDraft): LeadingPlan | undefined {
  const packet = readPacket(draft.packet);
  if (draft.shape === "none" || !draft.evidence || !packet) return;
  const confirmation_sessions = draft.confirmation === "3" ? 3 : draft.confirmation === "2" ? 2 : 0;
  return { evidence_id: draft.evidence, primary_shape: draft.shape, snapshot: packet.snapshot,
    policy: { ...packet.policy, confirmation_sessions } };
}

const template = {
  snapshot: { formed_on: "", as_of: "", calendar: [], benchmark: "", market: [{ day: "", known_at: "", close: null, regime: "M0", risk_veto: null }],
    sectors: [{ code: "", name: "", index: "", known_at: "", effective_on: "", bars: [{ day: "", known_at: "", close: null, breadth20: null }] }],
    stocks: [{ symbol: "", name: "", sector: "", known_at: "", effective_on: "", bars: [{ day: "", known_at: "", high: null, low: null, close: null, eligible: null }] }],
  },
  policy: { estimation: 120, formation: 20, breadth_floor: 0.6, extension_limit: 4, pullback_sessions: 8, leave_one_out: false, style_count: 0 },
};

export function LeadingPlanFields({ draft, onChange, evidence, disabled, onLoad, loading }: {
  draft: LeadingDraft; onChange: (draft: LeadingDraft) => void; evidence: ResearchEvidence[]; disabled: boolean; onLoad?: () => void; loading?: boolean;
}) {
  const id = useId();
  const patch = (changes: Partial<LeadingDraft>) => onChange({ ...draft, ...changes });
  const invalid = Boolean(draft.packet.trim() && !readPacket(draft.packet));
  return <FieldGroup className="gap-3">
    <Choice id={`${id}-shape`} label="主线龙头（可选）" value={draft.shape} disabled={disabled} options={{ none: "不登记主线龙头",
      ...Object.fromEntries(Object.entries(leadingNames).map(([key, label]) => [key, `${key} · ${label}`])) }} onChange={(shape) => patch({ shape: shape as LeadingDraft["shape"] })} />
    {draft.shape !== "none" ? <>
      <Choice id={`${id}-source`} label="冻结截面来源" value={draft.evidence} disabled={disabled} placeholder="选择本页可用事实"
        options={Object.fromEntries(evidence.filter((item) => item.category === "fact").map((item) => [item.id, item.title]))} onChange={(evidence) => patch({ evidence })} />
      <Choice id={`${id}-confirmation`} label="C1 突破后的确认窗" value={draft.confirmation} disabled={disabled}
        options={{ 0: "突破日记录", 2: "随后 2 日确认", 3: "随后 3 日确认" }} onChange={(confirmation) => patch({ confirmation: confirmation as LeadingDraft["confirmation"] })} />
      <Field data-invalid={invalid}>
        <FieldLabel htmlFor={`${id}-file`}>读取冻结截面文件（可选）</FieldLabel>
        <Input id={`${id}-file`} type="file" accept=".json,application/json" disabled={disabled} onChange={(event) => {
          const file = event.target.files?.[0];
          if (file && file.size <= 10_000_000) void file.text().then((packet) => patch({ packet }), () => patch({ packet: "无法读取所选文件" }));
          if (file && file.size > 10_000_000) patch({ packet: "冻结截面文件限 10 MB" });
        }} />
      </Field>
      <Field data-invalid={invalid}>
        <FieldLabel htmlFor={`${id}-packet`}>时点量价资料（JSON）</FieldLabel>
        <Textarea id={`${id}-packet`} className="font-mono" rows={7} maxLength={10_000_000} required value={draft.packet} disabled={disabled}
          aria-describedby={`${id}-help`} onChange={(event) => patch({ packet: event.target.value })} />
        <FieldDescription id={`${id}-help`}>使用同口径的复权收盘、高低价及完整交易日历。默认先估计 120 日，再计算 20 日残差动量，至少需要连续 141 个收盘观察。后续日历可提前列出，形成日之后的行情请在回放中导入。</FieldDescription>
        {invalid ? <FieldError>{draft.packet.startsWith("冻结截面文件") || draft.packet.startsWith("无法读取") ? draft.packet : "请提供包含交易日历、市场、行业和个股序列的 JSON。"}</FieldError> : null}
        <div className="flex flex-wrap gap-2">
          <Button type="button" size="sm" variant="outline" disabled={disabled || Boolean(draft.packet)} onClick={() => patch({ packet: JSON.stringify(template, null, 2) })}>填入字段模板</Button>
          {onLoad ? <Button type="button" size="sm" variant="outline" disabled={disabled || loading || Boolean(draft.packet)} onClick={onLoad}>{loading ? "正在读取上一版" : "载入上一版资料"}</Button> : null}
        </div>
      </Field>
    </> : null}
  </FieldGroup>;
}

function Choice({ id, label, value, disabled, options, onChange, placeholder }: {
  id: string; label: string; value: string; disabled: boolean; options: Record<string, string>; onChange: (value: string) => void; placeholder?: string;
}) {
  return <Field>
    <FieldLabel htmlFor={id}>{label}</FieldLabel>
    <Select value={value} onValueChange={onChange} disabled={disabled}>
      <SelectTrigger id={id} className="w-full"><SelectValue placeholder={placeholder} /></SelectTrigger>
      <SelectContent><SelectGroup>{Object.entries(options).map(([key, text]) => <SelectItem key={key} value={key}>{text}</SelectItem>)}</SelectGroup></SelectContent>
    </Select>
  </Field>;
}
