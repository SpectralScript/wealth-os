import { useId } from "react";

import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { ResearchEvidence, RotationPlan } from "@/lib/api/research-judgments";

export const rotationVersions = {
  "B-V0": "行业 ETF 等权基准", "B-V1": "纯相对动量", "B-V2": "加入绝对趋势", "B-V3": "加入行业景气",
  "B-V4": "加入日内及隔夜结构", "B-V5": "加入广度及持续性", "B-V6": "加入排名缓冲及动态退出",
} satisfies Record<RotationPlan["primary_version"], string>;

type Version = keyof typeof rotationVersions;
export type RotationDraft = {
  version: Version | "none";
  source: string;
  entry: "3" | "5";
  exit: string;
  frequency: "5" | "10";
  packet: string;
};

export function initialRotationDraft(version: RotationDraft["version"] = "none", plan?: RotationPlan): RotationDraft {
  return {
    version: plan?.primary_version ?? version, source: plan?.evidence_id ?? "",
    entry: plan?.policy?.entry_count === 5 ? "5" : "3", exit: String(plan?.policy?.exit_rank ?? 5),
    frequency: plan?.policy?.rebalance_sessions === 10 ? "10" : "5",
    packet: plan ? JSON.stringify({ snapshot: plan.snapshot, policy: plan.policy }, null, 2) : "",
  };
}

function parse(value: string): { snapshot: RotationPlan["snapshot"]; policy?: RotationPlan["policy"] } | undefined {
  try {
    const packet = JSON.parse(value);
    if (packet?.snapshot && Array.isArray(packet.snapshot.sectors) && packet.snapshot.sectors.length && Array.isArray(packet.snapshot.products)) return packet;
  } catch {
    return undefined;
  }
}

export function submittedRotationPlan(draft: RotationDraft): RotationPlan | undefined {
  if (draft.version === "none" || !draft.source) return;
  const packet = parse(draft.packet);
  const exit = Number(draft.exit);
  if (!packet || !Number.isInteger(exit) || exit < Number(draft.entry) || exit > 20) return;
  return {
    evidence_id: draft.source, primary_version: draft.version, snapshot: packet.snapshot,
    policy: { ...packet.policy, entry_count: draft.entry === "5" ? 5 : 3, exit_rank: exit, rebalance_sessions: draft.frequency === "10" ? 10 : 5 },
  };
}

const sample = {
  snapshot: {
    session: 0, trade_date: "", as_of: "", scope: "industry", market_veto: null,
    benchmark: { code: "", known_at: "", return20: null, return60: null },
    sectors: [{ code: "", name: "", primary_index: "", indexes: [""], effective_on: "", known_at: "", risk_veto: null,
      return20: null, return60: null, slope20: null, earnings_growth: null, forecast_revision: null,
      intraday20: null, overnight20: null, breadth20: null, persistence: null }],
    products: [{ symbol: "", name: "", index: "", exposure_group: "", kind: "domestic_equity_sector", listed_on: "",
      mapping_from: "", known_at: "", tradable: null, amount20: null, tracking_error: null, premium: null }],
    held: [],
  },
  policy: { anchor_session: 0, min_amount20: 20000000, max_tracking_error: 0.04, max_abs_premium: 0.02, exit_breadth: 0.4 },
};

export function RotationPlanFields({ draft, onChange, evidence, disabled, onLoad, loading }: {
  draft: RotationDraft; onChange: (draft: RotationDraft) => void; evidence: ResearchEvidence[]; disabled: boolean;
  onLoad?: () => void; loading?: boolean;
}) {
  const id = useId();
  const patch = (next: Partial<RotationDraft>) => onChange({ ...draft, ...next });
  const validPacket = Boolean(parse(draft.packet));
  const facts = evidence.filter((row) => row.category === "fact");
  return <FieldGroup className="gap-3">
    <Dropdown id={`${id}-version`} label="行业 ETF 轮动（可选）" value={draft.version} disabled={disabled}
      options={{ none: "不登记行业轮动", ...Object.fromEntries(Object.entries(rotationVersions).map(([key, label]) => [key, `${key} · ${label}`])) }}
      onChange={(version) => patch({ version: version as RotationDraft["version"] })} />
    {draft.version !== "none" ? <>
      <Dropdown id={`${id}-source`} label="截面来源事实" value={draft.source} disabled={disabled}
        options={Object.fromEntries(facts.map((item) => [item.id, item.title]))}
        onChange={(source) => patch({ source })} placeholder="选择本页可用事实" />
      <FieldGroup className="grid gap-3 sm:grid-cols-3">
        <Dropdown id={`${id}-entry`} label="进入名次" value={draft.entry} disabled={disabled} options={{ 3: "前 3", 5: "前 5" }}
          onChange={(entry) => patch({ entry: entry as RotationDraft["entry"] })} />
        <Field><FieldLabel htmlFor={`${id}-exit`}>缓冲末位（B-V6）</FieldLabel>
          <Input id={`${id}-exit`} type="number" value={draft.exit} min={Number(draft.entry)} max={20} step={1} required disabled={disabled}
            onChange={(event) => patch({ exit: event.target.value })} /></Field>
        <Dropdown id={`${id}-frequency`} label="调整频率" value={draft.frequency} disabled={disabled} options={{ 5: "每 5 个交易日", 10: "每 10 个交易日" }}
          onChange={(frequency) => patch({ frequency: frequency as RotationDraft["frequency"] })} />
      </FieldGroup>
      <Field data-invalid={Boolean(draft.packet.trim()) && !validPacket}>
        <FieldLabel htmlFor={`${id}-packet`}>收盘截面资料（JSON）</FieldLabel>
        <Textarea id={`${id}-packet`} className="font-mono" rows={6} maxLength={400_000} required value={draft.packet} disabled={disabled}
          aria-describedby={`${id}-help`} onChange={(event) => patch({ packet: event.target.value })} />
        <FieldDescription id={`${id}-help`}>同一截面使用一级行业或专题。时间带时区，收益与折溢价用小数，成交额用元，Slope20 填对数价格日斜率。共用敞口的 ETF 填写相同分组。</FieldDescription>
        {!validPacket && draft.packet.trim() ? <FieldError>请提供包含行业和产品数组的有效截面对象。</FieldError> : null}
        <div className="flex flex-wrap gap-2">
          <Button type="button" size="sm" variant="outline" disabled={disabled || Boolean(draft.packet)} onClick={() => patch({ packet: JSON.stringify(sample, null, 2) })}>填入字段模板</Button>
          {onLoad ? <Button type="button" size="sm" variant="outline" disabled={loading || disabled || Boolean(draft.packet)} onClick={onLoad}>{loading ? "正在读取上一版" : "载入上一版资料"}</Button> : null}
        </div>
      </Field>
    </> : null}
  </FieldGroup>;
}

function Dropdown({ id, label, value, options, onChange, disabled, placeholder }: {
  id: string; label: string; value: string; options: Record<string, string>; onChange: (value: string) => void; disabled: boolean; placeholder?: string;
}) {
  return <Field>
    <FieldLabel htmlFor={id}>{label}</FieldLabel>
    <Select value={value} onValueChange={onChange} disabled={disabled}>
      <SelectTrigger id={id} className="w-full"><SelectValue placeholder={placeholder} /></SelectTrigger>
      <SelectContent><SelectGroup>{Object.entries(options).map(([key, text]) => <SelectItem key={key} value={key}>{text}</SelectItem>)}</SelectGroup></SelectContent>
    </Select>
  </Field>;
}
