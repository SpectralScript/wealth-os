import { useId } from "react";

import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { SelectField } from "@/components/ui/select-field";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import type { HypothesisInput, ResearchEvidence, ResearchHypothesis } from "@/lib/api/research-judgments";
import { nowChinaIsoString } from "@/lib/time";

import { EvidenceChoice } from "./fundamental-evidence-fields";
import { IndustrialAssessmentFields, initialIndustrialDraft, regimes, submitIndustrialDraft, type IndustrialDraft } from "./industrial-assessment-fields";

type Plan = NonNullable<HypothesisInput["fundamental_plan"]>;
type A1 = Extract<Plan, { mode: "A1" }>;
type A2 = Extract<Plan, { mode: "A2" }>;
type Confirmation = NonNullable<A2["confirmations"]>[number];
type IndustryPhase = NonNullable<A2["industry_phase"]>;

export const chainLabels = {
  driver: "产业驱动", commercialization: "真实商业化", supply_demand: "供需结构", profit: "企业利润兑现",
  expectations: "市场预期修正", price_trend: "价格趋势",
};
export const dimensionLabels = {
  demand: "需求", supply: "供给", pricing: "价格", competition: "企业竞争力", realization: "盈利兑现", market_pricing: "市场定价",
};
export const exitLabels = {
  industry: "产业层", business: "企业经营层", expectations: "盈利预期层", valuation: "估值层", price: "中长期价格层",
};
export const confirmationLabels = {
  sector_rs60: "行业 60 日相对强度（RS60）", sector_slope60: "行业 60 日趋势斜率（Slope60）", weekly_breakout13: "周线 13 周突破",
  stock_slope60: "个股 60 日趋势斜率（Slope60）", earnings_revision: "盈利预测调整", sector_breadth60: "行业 60 日均线广度（Breadth60）",
} satisfies Record<Confirmation["metric"], string>;
export const a1Methods = {
  "A1-V0": "SUE 分组与未来收益", "A1-V1": "SUE 多头组合", "A1-V2": "加入公告后价格确认",
  "A1-V3": "加入异常隔夜收益", "A1-V4": "加入盈利质量过滤", "A1-V5": "加入市场环境及退出规则",
  "A1-EXP01": "盈利惊喜 ES", "A1-EXP02": "历史盈利惊喜 SUE", "A1-EXP03": "公告隔夜反应代理",
  "A1-EXP04": "盈利信号与盈利质量", "A1-EXP05": "盈利信号与预期修正", "A1-EXP06": "加入右侧确认", "A1-EXP07": "加入退出与利润保护",
} satisfies Record<A1["experiment"], string>;
export const a2Methods = {
  industry_hold: "行业指数长期持有", trend: "普通中期趋势策略", fundamental_only: "基本面筛选组",
  complete: "完整产业景气重估策略", fixed_dynamic_exit: "固定持有与动态退出",
  "A2-EXP01": "行业盈利增长与加速", "A2-EXP02": "盈利预期持续上修", "A2-EXP03": "景气与估值",
  "A2-EXP04": "景气、估值与趋势", "A2-EXP05": "人工产业证据增强", "A2-EXP06": "周线退出与动态保护",
} satisfies Record<A2["control"], string>;
export const industryPhases = {
  concept: "概念期", commercial_validation: "商业验证期", early_adoption: "早期应用期", scaling: "规模化期", mature: "成熟期",
} satisfies Record<IndustryPhase, string>;

type LinkDraft = { measurement: string; support_id?: string | null; oppose_id?: string | null };
export type FundamentalDraft = {
  mode: "none" | "A1" | "A2"; day: string; time: string;
  experiment: A1["experiment"]; control: A2["control"]; symbol: string; period: string; industry: string; packet: string;
  industryPhase: IndustryPhase | "";
  links: Record<string, LinkDraft>; dimensions: Record<string, string>; exits: Record<string, string>;
  confirmations: Record<string, string>;
  a1Confirmation: NonNullable<A1["confirmation_rule"]>;
  a1Regime: A1["market_regime"];
  a1Checks: Pick<A1, "market_regime_evidence_id" | "sustainability_evidence_id" | "valuation_evidence_id">;
  industrial?: IndustrialDraft;
};

export function initialFundamentalDraft(plan?: ResearchHypothesis["fundamental_plan"]): FundamentalDraft {
  const date = nowChinaIsoString(plan ? new Date(plan.as_of) : new Date());
  const draft: FundamentalDraft = {
    mode: plan?.mode ?? "none", day: date.slice(0, 10), time: date.slice(11, 19),
    experiment: "A1-EXP06", control: "A2-EXP04", symbol: "", period: "", industry: "", packet: "",
    links: {}, dimensions: {}, exits: {}, confirmations: {}, industryPhase: "",
    a1Confirmation: "post_earnings_v2", a1Regime: null, a1Checks: {},
    industrial: plan ? undefined : initialIndustrialDraft(),
  };
  if (plan?.mode === "A2") return { ...draft, control: plan.control, links: plan.links ?? {},
    dimensions: plan.dimensions ?? {}, exits: plan.exit_rules ?? {}, industryPhase: plan.industry_phase ?? "",
    confirmations: Object.fromEntries((plan.confirmations ?? []).map((item) => [item.metric, item.evidence_id])),
    industrial: plan.assessment ? initialIndustrialDraft(plan.assessment) : undefined };
  if (plan?.mode === "A1") {
    const { experiment, symbol, period, industry_benchmark, confirmation_rule, market_regime,
      market_regime_evidence_id, sustainability_evidence_id, valuation_evidence_id, ...fields } = plan;
    const sample: Partial<A1> = fields;
    delete sample.mode;
    delete sample.as_of;
    return { ...draft, experiment, symbol, period, industry: industry_benchmark, packet: JSON.stringify(sample, null, 2),
      a1Confirmation: confirmation_rule ?? "legacy_excess", a1Regime: market_regime,
      a1Checks: { market_regime_evidence_id, sustainability_evidence_id, valuation_evidence_id } };
  }
  return draft;
}

function parsePacket(value: string): Partial<A1> | undefined {
  try {
    const packet: Partial<A1> | null = JSON.parse(value);
    if (packet && typeof packet === "object" && !Array.isArray(packet) && Array.isArray(packet.disclosures) && packet.disclosures.length) return packet;
  } catch {
    return undefined;
  }
}

export function submittedFundamentalPlan(draft: FundamentalDraft): Plan | undefined {
  if (draft.mode === "none" || !draft.day || !draft.time) return;
  const time = draft.time.length === 5 ? `${draft.time}:00` : draft.time;
  const as_of = `${draft.day}T${time}+08:00`;
  if (draft.mode === "A1") {
    const packet = parsePacket(draft.packet);
    if (!packet?.disclosures || !/^\d{6}\.(SH|SZ|BJ)$/.test(draft.symbol.trim().toUpperCase()) || !draft.period || !draft.industry.trim()) return;
    return { ...packet, disclosures: packet.disclosures, mode: "A1", as_of, experiment: draft.experiment,
      symbol: draft.symbol.trim().toUpperCase(), period: draft.period, industry_benchmark: draft.industry.trim(),
      confirmation_rule: draft.a1Confirmation, ...(draft.a1Confirmation === "post_earnings_v2" ? { market_regime: draft.a1Regime, ...draft.a1Checks } : {}) };
  }
  const assessment = draft.industrial ? submitIndustrialDraft(draft.industrial) : undefined;
  if (draft.industrial && !assessment) return;
  const nonblank = (values: Record<string, string>) => Object.fromEntries(
    Object.entries(values).filter(([, value]) => value.trim()).map(([key, value]) => [key, value.trim()]),
  );
  return { mode: "A2", as_of, control: draft.control, industry_phase: draft.industryPhase || null, assessment,
    links: Object.fromEntries(Object.entries(draft.links).filter(([, row]) => row.measurement.trim() || row.support_id || row.oppose_id)
      .map(([key, row]) => [key, { ...row, measurement: row.measurement.trim() }])),
    dimensions: nonblank(draft.dimensions), exit_rules: nonblank(draft.exits),
    confirmations: Object.entries(draft.confirmations).filter(([, value]) => value).map(([metric, evidence_id]) => ({ metric: metric as Confirmation["metric"], evidence_id })),
  };
}

export function FundamentalPlanFields({ draft, onChange, evidence, disabled }: {
  draft: FundamentalDraft; onChange: (draft: FundamentalDraft) => void; evidence: ResearchEvidence[]; disabled: boolean;
}) {
  const id = useId();
  const patch = (changes: Partial<FundamentalDraft>) => onChange({ ...draft, ...changes });
  return <FieldGroup className="gap-3">
    <SelectField id={`${id}-kind`} label="基本面研究（可选）" value={draft.mode} disabled={disabled}
      options={{ none: "不登记基本面方案", A1: `${strategyDisplayCode("A1")} · 公告后漂移`, A2: `${strategyDisplayCode("A2")} · 产业景气重估` }}
      onChange={(mode) => patch({ mode: mode as FundamentalDraft["mode"] })} />
    {draft.mode !== "none" ? <>
      <FieldGroup className="grid gap-2 sm:grid-cols-2">
        <Field><FieldLabel htmlFor={`${id}-as-of`}>研究截止日</FieldLabel><DatePicker id={`${id}-as-of`} aria-label="研究截止日"
          value={draft.day} onChange={(day) => patch({ day })} disabled={disabled} /></Field>
        <Field><FieldLabel htmlFor={`${id}-time`}>截止时间（北京时间）</FieldLabel><Input id={`${id}-time`} type="time" step={1}
          value={draft.time} onChange={(event) => patch({ time: event.target.value })} required disabled={disabled} /></Field>
      </FieldGroup>
      {draft.mode === "A1" ? <>
        <SelectField id={`${id}-experiment`} label="实验版本" value={draft.experiment} disabled={disabled} options={Object.fromEntries(Object.entries(a1Methods).map(([key, label]) => [key, `${strategyDisplayCode(key)} · ${label}`]))}
          onChange={(experiment) => patch({ experiment: experiment as A1["experiment"] })} />
        <SelectField id={`${id}-confirmation-rule`} label="价格确认规则" value={draft.a1Confirmation} disabled={disabled}
          options={{ post_earnings_v2: "首日强势或后续五会话突破", legacy_excess: "原实验的首日行业超额" }}
          onChange={(value) => patch({ a1Confirmation: value as FundamentalDraft["a1Confirmation"] })} />
        <FieldGroup className="grid gap-3 sm:grid-cols-2">
          <Field><FieldLabel htmlFor={`${id}-symbol`}>证券代码</FieldLabel><Input id={`${id}-symbol`} value={draft.symbol} maxLength={9}
            placeholder="600000.SH" required disabled={disabled} onChange={(event) => patch({ symbol: event.target.value })} /></Field>
          <Field><FieldLabel htmlFor={`${id}-period`}>报告期末</FieldLabel><DatePicker id={`${id}-period`} aria-label="报告期末"
            value={draft.period} disabled={disabled} onChange={(period) => patch({ period })} /></Field>
        </FieldGroup>
        <Field><FieldLabel htmlFor={`${id}-industry`}>行业对照</FieldLabel><Input id={`${id}-industry`} value={draft.industry} required
          maxLength={120} disabled={disabled} onChange={(event) => patch({ industry: event.target.value })} /></Field>
        <Field data-invalid={Boolean(draft.packet.trim()) && !parsePacket(draft.packet)}>
          <FieldLabel htmlFor={`${id}-packet`}>固定公告、季度 EPS 与会话资料</FieldLabel>
          <Textarea id={`${id}-packet`} className="font-mono" rows={7} value={draft.packet} maxLength={350_000}
            required disabled={disabled} aria-describedby={`${id}-packet-help`} onChange={(event) => patch({ packet: event.target.value })} />
          <FieldDescription id={`${id}-packet-help`}>粘贴带时区的 JSON 资料，收益为小数比例。新版确认在会话的 reaction_bar 中读取收盘价、最高价、最低价和 MA20。已观测行情须关联本项目事实，日历保留无行情会话。</FieldDescription>
          {draft.packet.trim() && !parsePacket(draft.packet) ? <FieldError>需要有效的 JSON 对象和至少一个披露记录。</FieldError> : null}
          <Button type="button" variant="outline" size="sm" className="w-fit" disabled={disabled || Boolean(draft.packet)} onClick={() => patch({
            packet: JSON.stringify({ disclosures: [{ disclosure_id: "", kind: "statement", published_at: "", known_at: "",
              material: true, evidence_id: "", basis: "归母基本每股收益", form: "quarter", eps: null }], quarters: [], sessions: [],
              governance_evidence_id: null, liquidity_evidence_id: null, cohort: null }, null, 2),
          })}>填入字段模板</Button>
        </Field>
        {draft.a1Confirmation === "post_earnings_v2" ? <FieldGroup className="grid gap-3 sm:grid-cols-2">
          <SelectField id={`${id}-a1-regime`} label="研究时点市场环境" value={draft.a1Regime ?? "none"} disabled={disabled}
            options={{ none: "待核实", ...regimes }} onChange={(value) => patch({ a1Regime: value === "none" ? null : value as A1["market_regime"] })} />
          {([
            ["market_regime_evidence_id", "市场环境依据"], ["sustainability_evidence_id", "盈利持续性依据"], ["valuation_evidence_id", "估值与预期透支复核"],
          ] as const).map(([key, title]) => <EvidenceChoice key={key} id={`${id}-${key}`} label={title} value={draft.a1Checks[key] ?? ""}
            options={evidence.filter((row) => row.category === "fact")} disabled={disabled}
            onChange={(value) => patch({ a1Checks: { ...draft.a1Checks, [key]: value } })} />)}
        </FieldGroup> : null}
        {evidence.some((item) => item.category === "fact") ? <details>
          <summary className="cursor-pointer text-sm font-medium">本页事实编号</summary>
          <ul className="mt-2 flex flex-col gap-2 text-sm">{evidence.filter((item) => item.category === "fact").map((item) => <li key={item.id}>
            <p>{item.title}</p><p className="select-all break-all font-mono text-xs text-muted-foreground">{item.id}</p>
          </li>)}</ul>
        </details> : null}
      </> : <A2Fields id={id} draft={draft} patch={patch} evidence={evidence} disabled={disabled} />}
    </> : null}
  </FieldGroup>;
}

function A2Fields({ id, draft, patch, evidence, disabled }: {
  id: string; draft: FundamentalDraft; patch: (changes: Partial<FundamentalDraft>) => void;
  evidence: ResearchEvidence[]; disabled: boolean;
}) {
  const support = evidence.filter((item) => item.direction === "support" && item.category === "fact");
  const oppose = evidence.filter((item) => item.direction === "oppose");
  const quant = support.filter((item) => item.source.kind === "quant");
  return <>
    <FieldGroup className="grid gap-2 sm:grid-cols-2">
      <SelectField id={`${id}-control`} label="对照实验" value={draft.control} disabled={disabled} options={Object.fromEntries(Object.entries(a2Methods).map(([key, label]) => [key, `${strategyDisplayCode(key)} · ${label}`]))}
        onChange={(control) => patch({ control: control as A2["control"] })} />
      {!draft.industrial ? <SelectField id={`${id}-phase`} label="产业生命周期" value={draft.industryPhase || "pending"} disabled={disabled}
        options={{ pending: "待判断", ...industryPhases }} onChange={(phase) => patch({ industryPhase: phase === "pending" ? "" : phase as IndustryPhase })} />
        : null}
    </FieldGroup>
    <details open className="border-t border-border pt-2">
      <summary className="cursor-pointer text-sm font-medium">产业传导链</summary>
      <div className="mt-3 flex flex-col gap-4">{Object.entries(chainLabels).map(([stage, title]) => {
        const row = draft.links[stage] ?? { measurement: "" };
        const update = (change: Partial<LinkDraft>) => patch({ links: { ...draft.links, [stage]: { ...row, ...change } } });
        return <FieldGroup key={stage} className="gap-2">
          <Field><FieldLabel htmlFor={`${id}-${stage}-measure`}>{title}</FieldLabel>
            <Textarea id={`${id}-${stage}-measure`} placeholder="记录可核对的经营指标与时间口径" rows={2} maxLength={1000}
              value={row.measurement} disabled={disabled} onChange={(event) => update({ measurement: event.target.value })} /></Field>
          <FieldGroup className="grid gap-2 sm:grid-cols-2">
            <EvidenceChoice id={`${id}-${stage}-support`} label="支持事实" value={row.support_id ?? ""} options={support} disabled={disabled}
              onChange={(support_id) => update({ support_id })} />
            <EvidenceChoice id={`${id}-${stage}-oppose`} label="反方证据" value={row.oppose_id ?? ""} options={oppose} disabled={disabled}
              onChange={(oppose_id) => update({ oppose_id })} />
          </FieldGroup>
        </FieldGroup>;
      })}</div>
    </details>
    {draft.industrial ? <IndustrialAssessmentFields id={`${id}-industrial`} draft={draft.industrial} disabled={disabled} evidence={evidence}
      onChange={(industrial) => patch({ industrial })} /> : <>
      <TextGroup id={`${id}-dimensions`} title="六个研究维度" labels={dimensionLabels} values={draft.dimensions} disabled={disabled}
        onChange={(key, value) => patch({ dimensions: { ...draft.dimensions, [key]: value } })} />
      <Button type="button" variant="outline" className="w-fit" disabled={disabled} onClick={() => patch({ industrial: initialIndustrialDraft() })}>采用新版产业复核</Button>
    </>}
    <TextGroup id={`${id}-exits`} title="持有复核与退出条件" labels={exitLabels} values={draft.exits} disabled={disabled}
      onChange={(key, value) => patch({ exits: { ...draft.exits, [key]: value } })} />
    {!draft.industrial ? <details className="border-t border-border pt-2">
      <summary className="cursor-pointer text-sm font-medium">右侧确认记录</summary>
      <FieldGroup className="mt-3 grid gap-3 sm:grid-cols-2">{Object.entries(confirmationLabels).map(([metric, label]) => (
        <EvidenceChoice key={metric} id={`${id}-confirm-${metric}`} label={label} value={draft.confirmations[metric] ?? ""}
          options={quant} disabled={disabled} onChange={(value) => patch({ confirmations: { ...draft.confirmations, [metric]: value ?? "" } })} />
      ))}</FieldGroup>
    </details> : null}
  </>;
}

function TextGroup({ id, title, labels, values, onChange, disabled }: {
  id: string; title: string; labels: Record<string, string>; values: Record<string, string>;
  onChange: (key: string, value: string) => void; disabled: boolean;
}) {
  return <details className="border-t border-border pt-2">
    <summary className="cursor-pointer text-sm font-medium">{title}</summary>
    <FieldGroup className="mt-3 grid gap-3 sm:grid-cols-2">{Object.entries(labels).map(([key, label]) => (
      <Field key={key}><FieldLabel htmlFor={`${id}-${key}`}>{label}</FieldLabel>
        <Textarea id={`${id}-${key}`} rows={2} maxLength={1000} value={values[key] ?? ""} disabled={disabled}
          onChange={(event) => onChange(key, event.target.value)} />
      </Field>
    ))}</FieldGroup>
  </details>;
}
