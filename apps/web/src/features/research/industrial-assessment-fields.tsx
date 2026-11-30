import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { SelectField } from "@/components/ui/select-field";
import { businessNumberLabel } from "@/lib/business-number";
import { marketV5Label } from "@/features/market/market-mechanisms";

import type { ResearchEvidence } from "@/lib/api/research-judgments";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { EvidenceChoice } from "./fundamental-evidence-fields";

type Assessment = NonNullable<OpenApiSchemas["A2ResearchPlan-Input"]["assessment"]>;
type ModeledValuation = NonNullable<Assessment["valuation"]>;
type Rating = OpenApiSchemas["A2Rating"];
export const industrialStages = {
  S1: businessNumberLabel("IND-STG", 1, "萌芽"), S2: businessNumberLabel("IND-STG", 2, "验证"), S3: businessNumberLabel("IND-STG", 3, "重估"), S4: businessNumberLabel("IND-STG", 4, "兑现"), S5: businessNumberLabel("IND-STG", 5, "过热"), S6: businessNumberLabel("IND-STG", 6, "退潮"),
} as const;
const drivers = { structural: "结构性产业成长", cyclical: "周期性景气反转" } as const;
export const regimes = {
  M1: marketV5Label("M1"), M2: marketV5Label("M2"), M3: marketV5Label("M3"),
  M4: marketV5Label("M4"), M5: marketV5Label("M5"), M6: marketV5Label("M6"),
} as const;
export const industryDimensions = { demand: "需求", supply: "供给", pricing: "价格与单位盈利", competition: "企业受益", realization: "盈利兑现", market_pricing: "市场确认" } as const;
export const companyDimensions = { business_exposure: "业务纯度", competitive_position: "竞争地位", earnings_elasticity: "盈利增长弹性", earnings_quality: "盈利质量", forecast_revision: "盈利预测修正", valuation: "估值空间" } as const;
export const trendMetrics = { sector_slope60: "行业 60 日对数回归斜率", sector_rs20: "行业 20 日对市场超额", sector_breadth60: "成分股站上 MA60 比例", weekly_close_vs_ma10: "周收盘相对 MA10 周", weekly_ma10_change4: "MA10 周近 4 周变化", stock_sector_rs60: "个股 60 日对行业超额" } as const;
export const scenarioNames = { bear: "悲观", base: "基准", bull: "乐观" } as const;

type ValuationDraft = { price: string; eps: string; evidence: string; scenarios: Record<keyof typeof scenarioNames, { eps: string; pe: string }> };
export type IndustrialDraft = Omit<Assessment, "valuation"> & { valuationDraft: ValuationDraft };

export function initialIndustrialDraft(assessment?: Assessment | null): IndustrialDraft {
  const value = assessment?.valuation;
  const entries = Object.keys(scenarioNames) as Array<keyof typeof scenarioNames>;
  const scenarios = Object.fromEntries(entries.map((key) => [key, {
    eps: String(value?.scenarios[key]?.eps ?? ""), pe: String(value?.scenarios[key]?.pe ?? ""),
  }])) as ValuationDraft["scenarios"];
  return { ...assessment, valuationDraft: { price: String(value?.reference_price ?? ""), eps: String(value?.current_eps ?? ""), evidence: value?.evidence_id ?? "", scenarios } };
}

export function submitIndustrialDraft(draft: IndustrialDraft): Assessment | undefined {
  const { valuationDraft: value, ...assessment } = draft;
  const numbers = [value.price, value.eps, ...Object.values(value.scenarios).flatMap(({ eps, pe }) => [eps, pe])];
  let valuation: ModeledValuation | undefined;
  if (numbers.some(Boolean) || value.evidence) {
    if (!value.evidence || numbers.some((number) => !Number.isFinite(Number(number)) || Number(number) <= 0)) return;
    valuation = { reference_price: value.price, current_eps: value.eps, evidence_id: value.evidence, scenarios: value.scenarios };
  }
  const populated = (row: Rating) => row.level > 0 || row.measurement.trim() || row.evidence_id;
  const industry = Object.fromEntries(Object.entries(assessment.industry ?? {}).filter(([, row]) => populated(row)));
  const company = Object.fromEntries(Object.entries(assessment.company ?? {}).filter(([, row]) => populated(row)));
  const trend = Object.fromEntries(Object.entries(assessment.trend ?? {}).filter(([, row]) => row.evidence_id || String(row.value).trim()));
  for (const group of [industry, company]) {
    if (Object.values(group ?? {}).some((rating) => !rating.measurement.trim() || (rating.level > 0 && !rating.evidence_id))) return;
  }
  if (Object.values(trend).some((row) => !row.evidence_id || !String(row.value).trim())) return;
  return { ...assessment, valuation, industry, company, trend };
}

export function IndustrialAssessmentFields({ id, draft, onChange, evidence, disabled }: {
  id: string; draft: IndustrialDraft; onChange: (draft: IndustrialDraft) => void; evidence: ResearchEvidence[]; disabled: boolean;
}) {
  const support = evidence.filter((item) => item.direction === "support" && item.category === "fact");
  const oppose = evidence.filter((item) => item.direction === "oppose");
  const quant = support.filter((item) => item.source.kind === "quant");
  const patch = (changes: Partial<IndustrialDraft>) => onChange({ ...draft, ...changes });
  const value = draft.valuationDraft;
  const patchValuation = (changes: Partial<ValuationDraft>) => patch({ valuationDraft: { ...value, ...changes } });
  return <>
    {!submitIndustrialDraft(draft) ? <FieldError>请补齐已选研究项的资料。评分应附理由和事实依据，趋势应附指标值及结果引用，估值应提供三种情景的假设和来源。</FieldError> : null}
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      <SelectField id={`${id}-stage`} label="产业阶段" value={draft.stage ?? "none"} options={{ none: "待判断", ...industrialStages }} disabled={disabled}
        onChange={(stage) => patch({ stage: stage === "none" ? null : stage as Assessment["stage"] })} />
      <SelectField id={`${id}-driver`} label="产业驱动" value={draft.driver ?? "none"} options={{ none: "待判断", ...drivers }} disabled={disabled}
        onChange={(driver) => patch({ driver: driver === "none" ? null : driver as Assessment["driver"] })} />
      <SelectField id={`${id}-regime`} label="研究时点市场环境" value={draft.market_regime ?? "none"} options={{ none: "待核实", ...regimes }} disabled={disabled}
        onChange={(value) => patch({ market_regime: value === "none" ? null : value as Assessment["market_regime"] })} />
      <EvidenceChoice id={`${id}-regime-source`} label="市场环境依据" value={draft.market_regime_evidence_id ?? ""} options={support} disabled={disabled} onChange={(market_regime_evidence_id) => patch({ market_regime_evidence_id })} />
      <EvidenceChoice id={`${id}-risk`} label="风险预算及失效距离依据" value={draft.risk_evidence_id ?? ""} options={support} disabled={disabled} onChange={(risk_evidence_id) => patch({ risk_evidence_id })} />
      <EvidenceChoice id={`${id}-veto`} label="重大反方证据" value={draft.veto_evidence_id ?? ""} options={oppose} disabled={disabled} onChange={(veto_evidence_id) => patch({ veto_evidence_id })} />
    </FieldGroup>
    <RatingFields id={`${id}-industry`} title="产业六维评分" dimensions={industryDimensions} ratings={draft.industry ?? {}} evidence={support} disabled={disabled}
      onChange={(name, row) => patch({ industry: { ...draft.industry, [name]: row } })} />
    <RatingFields id={`${id}-company`} title="公司六维评分" dimensions={companyDimensions} ratings={draft.company ?? {}} evidence={support} disabled={disabled}
      onChange={(name, row) => patch({ company: { ...draft.company, [name]: row } })} />
    <details className="border-t border-border pt-2">
      <summary className="cursor-pointer text-sm font-medium">三情景与反向估值</summary>
      <FieldGroup className="mt-3 gap-3">
        <EvidenceChoice id={`${id}-valuation-source`} label="盈利与定价依据" value={value.evidence} options={support} disabled={disabled} onChange={(evidence) => patchValuation({ evidence: evidence ?? "" })} />
        <FieldGroup className="grid gap-3 sm:grid-cols-2">
          <NumberField id={`${id}-price`} label="参考股价（元）" value={value.price} disabled={disabled} onChange={(price) => patchValuation({ price })} />
          <NumberField id={`${id}-eps`} label="当前每股收益（元）" value={value.eps} disabled={disabled} onChange={(eps) => patchValuation({ eps })} />
        </FieldGroup>
        {(Object.keys(scenarioNames) as Array<keyof typeof scenarioNames>).map((key) => <FieldGroup key={key} className="grid gap-3 sm:grid-cols-2">
          <NumberField id={`${id}-${key}-eps`} label={`${scenarioNames[key]}情景 EPS（元）`} value={value.scenarios[key].eps} disabled={disabled}
            onChange={(eps) => patchValuation({ scenarios: { ...value.scenarios, [key]: { ...value.scenarios[key], eps } } })} />
          <NumberField id={`${id}-${key}-pe`} label={`${scenarioNames[key]}情景市盈率（倍）`} value={value.scenarios[key].pe} disabled={disabled}
            onChange={(pe) => patchValuation({ scenarios: { ...value.scenarios, [key]: { ...value.scenarios[key], pe } } })} />
        </FieldGroup>)}
      </FieldGroup>
    </details>
    <details className="border-t border-border pt-2">
      <summary className="cursor-pointer text-sm font-medium">量化右侧确认</summary>
      <FieldGroup className="mt-3 gap-3">
        {Object.entries(trendMetrics).map(([key, title]) => {
          const metric = key as keyof typeof trendMetrics;
          const row = draft.trend?.[metric];
          return <FieldGroup key={key} className="grid gap-3 sm:grid-cols-2">
            <NumberField id={`${id}-${key}`} label={title} hint="以小数填写，0.60 对应 60%。" value={String(row?.value ?? "")} disabled={disabled}
              onChange={(value) => patch({ trend: { ...draft.trend, [metric]: { evidence_id: row?.evidence_id ?? "", value } } })} />
            <EvidenceChoice id={`${id}-${key}-fact`} label={`${title}的固定结果`} value={row?.evidence_id ?? ""} options={quant} disabled={disabled}
              onChange={(evidence_id) => patch({ trend: { ...draft.trend, [metric]: { value: row?.value ?? "", evidence_id: evidence_id ?? "" } } })} />
          </FieldGroup>;
        })}
      </FieldGroup>
    </details>
  </>;
}

function RatingFields({ id, title, dimensions, ratings, evidence, disabled, onChange }: {
  id: string; title: string; dimensions: Record<string, string>; ratings: Record<string, Rating>;
  evidence: ResearchEvidence[]; disabled: boolean; onChange: (name: string, row: Rating) => void;
}) {
  return <details className="border-t border-border pt-2"><summary className="cursor-pointer text-sm font-medium">{title}</summary>
    <FieldGroup className="mt-3 gap-4">
      {Object.entries(dimensions).map(([key, label]) => {
        const row = ratings[key] ?? { level: 0, measurement: "", evidence_id: null };
        return <FieldGroup key={key} className="grid gap-3 sm:grid-cols-2">
          <SelectField id={`${id}-${key}-level`} label={label} value={String(row.level)} options={{ 0: "证据不足", 1: "初步改善", 2: "改善已验证" }} disabled={disabled}
            onChange={(level) => onChange(key, { ...row, level: Number(level) as Rating["level"] })} />
          <EvidenceChoice id={`${id}-${key}-fact`} label={`${label}的支持事实`} value={row.evidence_id ?? ""} options={evidence} disabled={disabled}
            onChange={(evidence_id) => onChange(key, { ...row, evidence_id })} />
          <Field className="sm:col-span-2"><FieldLabel htmlFor={`${id}-${key}-measure`}>{label}的指标与原预期</FieldLabel>
            <Input id={`${id}-${key}-measure`} value={row.measurement} maxLength={1000} disabled={disabled}
              onChange={(event) => onChange(key, { ...row, measurement: event.target.value })} /></Field>
        </FieldGroup>;
      })}
    </FieldGroup>
  </details>;
}

function NumberField({ id, label, value, disabled, onChange, hint }: {
  id: string; label: string; value: string; disabled: boolean; onChange: (value: string) => void; hint?: string;
}) {
  return <Field><FieldLabel htmlFor={id}>{label}</FieldLabel><Input id={id} type="number" step="any" value={value} disabled={disabled}
    aria-describedby={hint ? `${id}-hint` : undefined} onChange={(event) => onChange(event.target.value)} />
    {hint ? <FieldDescription id={`${id}-hint`}>{hint}</FieldDescription> : null}</Field>;
}
