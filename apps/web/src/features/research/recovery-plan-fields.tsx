import { useId } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { InputField } from "@/components/ui/input-field";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import type { RecoveryPlan, ResearchEvidence } from "@/lib/api/research-judgments";

export const recoveryNames = { D1: "宽基超跌修复", D2: "行业超跌修复" } as const;
export type RecoveryDraft = { scope: keyof typeof recoveryNames; evidence: string; packet: string };

export function initialRecoveryDraft(plan?: RecoveryPlan, scope: RecoveryDraft["scope"] = "D1"): RecoveryDraft {
  return {
    scope: plan?.snapshot.scope ?? scope,
    evidence: plan?.evidence_id ?? "",
    packet: plan ? JSON.stringify({ snapshot: plan.snapshot, policy: plan.policy }, null, 2) : "",
  };
}

function readPacket(data: string): Pick<RecoveryPlan, "snapshot" | "policy"> | undefined {
  try {
    const value = JSON.parse(data);
    const plan = value?.plan ?? value;
    if (plan?.snapshot && ["calendar", "bars", "products"].every((key) => Array.isArray(plan.snapshot[key]))) {
      return { snapshot: plan.snapshot, policy: plan.policy };
    }
  } catch {
    return undefined;
  }
}

export function submittedRecoveryPlan(draft: RecoveryDraft): RecoveryPlan | undefined {
  const packet = readPacket(draft.packet);
  if (draft.evidence && packet) return {
    evidence_id: draft.evidence, snapshot: { ...packet.snapshot, scope: draft.scope }, policy: { profile: "d_state", ...packet.policy },
  };
}

const sizeLimit = 10_000_000;
const template = {
  snapshot: {
    index: "", name: "", observed_on: "", as_of: "", calendar: [],
    bars: [{ day: "", known_at: "", open: null, high: null, low: null, close: null, systemic_veto: null,
      local_veto: null, review_passed: null, limit_down_ratio: null,
      market: { close: null, breadth20: null, coverage: null },
      etfs: [{ symbol: "", close: null, tradable: null, quality_passed: null, amount20: null }],
      counts: { members: 0, breadth_eligible: 0, above_ma20: 0, low_eligible: 0, new_low20: 0, advance_eligible: 0, advancing: 0 } }],
    constituents: [],
    products: [{ symbol: "", name: "", index: "", kind: "broad_equity", known_at: "", listed_on: "", tracking_from: "", priority: 0 }],
  },
  policy: { profile: "d_state", minimum_etf_amount20: null },
};

export function RecoveryPlanFields({ draft, evidence, disabled, onChange, onLoad, loading }: {
  draft: RecoveryDraft; evidence: ResearchEvidence[]; disabled: boolean; onChange: (draft: RecoveryDraft) => void;
  onLoad?: () => void; loading?: boolean;
}) {
  const id = useId();
  const patch = (changes: Partial<RecoveryDraft>) => onChange({ ...draft, ...changes });
  const invalid = Boolean(draft.packet.trim() && !readPacket(draft.packet));
  return <FieldGroup className="gap-3">
    <Field><FieldLabel htmlFor={`${id}-scope`}>修复范围</FieldLabel>
      <Select value={draft.scope} onValueChange={(scope) => patch({ scope: scope as RecoveryDraft["scope"] })} disabled={disabled}>
        <SelectTrigger id={`${id}-scope`} className="w-full"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>{Object.entries(recoveryNames).map(([scope, name]) =>
          <SelectItem key={scope} value={scope}>{strategyDisplayCode(scope)} · {name}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </Field>
    <Field><FieldLabel htmlFor={`${id}-evidence`}>冻结时点资料的来源</FieldLabel>
      <Select value={draft.evidence} onValueChange={(evidence) => patch({ evidence })} disabled={disabled}>
        <SelectTrigger id={`${id}-evidence`} className="w-full"><SelectValue placeholder="选择本页来源可用的事实" /></SelectTrigger>
        <SelectContent><SelectGroup>{evidence.filter((item) => item.category === "fact").map((item) =>
          <SelectItem key={item.id} value={item.id}>{item.title}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </Field>
    <InputField label="读取时点资料文件（可选）" id={`${id}-file`} type="file" accept=".json,application/json" disabled={disabled} onChange={(event) => {
      const file = event.target.files?.[0];
      if (!file) return;
      if (file.size > sizeLimit) { patch({ packet: "文件上限为 10 MB。" }); return; }
      void file.text().then((packet) => patch({ packet }), () => patch({ packet: "无法读取所选文件。" }));
    }} />
    <Field data-invalid={invalid}>
      <FieldLabel htmlFor={`${id}-packet`}>时点资料（JSON）</FieldLabel>
      <Textarea id={`${id}-packet`} className="font-mono" rows={7} maxLength={sizeLimit} required value={draft.packet} disabled={disabled}
        aria-describedby={`${id}-help`} onChange={(event) => patch({ packet: event.target.value })} />
      <FieldDescription id={`${id}-help`}>使用{draft.scope === "D1" ? "宽基指数、历史成分和独立的全市场广度" : "行业指数、历史行业成分和固定口径的市场基准"}。提供当时可知的全市场基准收盘价，供成本后回放分组。新版分位默认使用此前 756 个交易日，预汇总须附有效分母。ETF 按当日原价、交易状态、成交额和跟踪质量复核。
        {draft.scope === "D2" ? "若已核实行业基本面发生永久恶化，记录对应事实并标记行业风险否决（local_veto）。" : ""}
      </FieldDescription>
      {invalid ? <FieldError>{draft.packet.endsWith("。") ? draft.packet : "请提供包含交易日历、指数观察与 ETF 映射的 JSON。"}</FieldError> : null}
      <InlineGroup align="stretch">
        <Button type="button" size="sm" variant="outline" disabled={disabled || Boolean(draft.packet)} onClick={() => patch({
          packet: JSON.stringify({ ...template, snapshot: { ...template.snapshot,
            products: template.snapshot.products.map((item) => ({ ...item, kind: draft.scope === "D1" ? "broad_equity" : "sector_equity" })),
          } }, null, 2),
        })}>填入字段模板</Button>
        {onLoad ? <Button type="button" size="sm" variant="outline" onClick={onLoad} disabled={disabled || loading || Boolean(draft.packet)}>
          {loading ? "正在读取上一版" : "载入上一版资料"}</Button> : null}
      </InlineGroup>
    </Field>
  </FieldGroup>;
}
