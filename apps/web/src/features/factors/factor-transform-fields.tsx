"use client";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldDescription, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { SelectField } from "@/components/ui/select-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Transform = OpenApiSchemas["FactorTransformCreate"];
type Method = Transform["method"];

export const transformNames = {
  RAW: "原始值", LOG: "对数变换", LAG: "滞后值", DELTA: "差分", CHANGE: "变化率",
  TS_MEAN: "滚动均值", TS_STD: "滚动标准差", TS_SLOPE: "滚动斜率", TS_RANK: "时序排名",
  TS_ZSCORE: "时序标准化", CS_RANK: "横截面排名", CS_ZSCORE: "横截面标准化",
  IND_RANK: "行业内排名", IND_NEUTRAL: "行业中性化", RESIDUALIZE: "风险残差化", MISSING_FLAG: "缺失标记",
} satisfies Record<Method, string>;

const descriptions: Record<Method, string> = {
  RAW: "保留原因子值。",
  LOG: "对正值取自然对数。零与负值留空。",
  LAG: "取指定交易日前的因子值。",
  DELTA: "当前值减去指定交易日前的值。",
  CHANGE: "差值除以历史值的绝对值。历史值为零时留空。",
  TS_MEAN: "计算含当日在内的完整窗口均值。",
  TS_STD: "计算完整窗口的总体标准差。",
  TS_SLOPE: "用因子值对窗口内的交易日序号作线性回归。",
  TS_RANK: "计算当前值在完整窗口内的百分位，并列取平均。",
  TS_ZSCORE: "以完整窗口的均值和总体标准差作标准化。",
  CS_RANK: "在当前日的固定股票池内排名，并列取平均。",
  CS_ZSCORE: "用当前日固定股票池的均值和总体标准差作标准化。",
  IND_RANK: "用固定行业成分计算同行业百分位，须绑定完整披露历史。",
  IND_NEUTRAL: "减去同行业当日平均值，须绑定完整披露历史。",
  RESIDUALIZE: "按日做含截距的截面回归。有效样本必须多于回归系数。",
  MISSING_FLAG: "可用值记 0，缺失或当时不可知记 1。",
};

const options = Object.entries(transformNames).map(([value, name]) => ({ value, label: `${name} · ${value}` }));
export type TransformDraft = { id: number; factor: string; method: Method; window: string; exposures: string[]; taxonomy: string };

function needsWindow(method: Method) {
  return method.startsWith("TS_") || method === "LAG" || method === "DELTA" || method === "CHANGE";
}

function minimumWindow(method: Method) {
  return method.startsWith("TS_") && method !== "TS_MEAN" ? 2 : 1;
}

function needsIndustry(method: Method) {
  return method === "IND_RANK" || method === "IND_NEUTRAL";
}

export function freezeFactorTransforms(drafts: TransformDraft[]): Transform[] {
  return drafts.filter(({ method }) => method !== "RAW").map(({ id, factor, method, window, exposures, taxonomy }) => {
    const lookback = needsWindow(method) ? Number(window) : null;
    if (lookback !== null && (!Number.isInteger(lookback) || lookback < minimumWindow(method) || lookback > 252)) {
      throw new Error(`${transformNames[method]}需要 ${minimumWindow(method)} 至 252 个交易日的窗口。`);
    }
    if (method === "RESIDUALIZE" && !exposures.length) throw new Error("请选择风险残差化的风险暴露。");
    if (needsIndustry(method) && !taxonomy.trim()) throw new Error("请填写固定申万分类的版本标识。");
    return {
      name: `${factor.slice(0, 72)}__${method.toLowerCase()}${lookback === null ? "" : `_${lookback}`}_${id}`,
      factor, method, lookback, exposures: method === "RESIDUALIZE" ? exposures : [],
      taxonomy_version: needsIndustry(method) ? taxonomy.trim() : null,
    };
  });
}

export function FactorTransformFields({ factors, labels, drafts, onChange, disabled }: {
  factors: string[];
  labels: Record<string, string>;
  drafts: TransformDraft[];
  onChange: (drafts: TransformDraft[]) => void;
  disabled: boolean;
}) {
  if (!factors.length) return null;
  function update(id: number, changes: Partial<Omit<TransformDraft, "id">>) {
    onChange(drafts.map((draft) => draft.id === id ? { ...draft, ...changes } : draft));
  }
  return <FieldSet className="sm:col-span-2">
    <FieldLegend>因子变换</FieldLegend>
    <FieldDescription>在所选原因子上添加模型特征。时序变换使用已准备的历史，截面变换使用所选证券范围。</FieldDescription>
    <FieldGroup>
      {drafts.map(({ id, factor, method, window, exposures, taxonomy }) => <FieldGroup key={id} layout="filters">
        <SelectField id={`transform-factor-${id}`} label="原因子" value={factor} disabled={disabled}
          options={factors.map((value) => ({ value, label: labels[value] ?? value }))}
          onChange={(factor) => update(id, { factor, exposures: exposures.filter((item) => item !== factor) })} />
        <SelectField id={`transform-method-${id}`} label="变换方式" value={method} options={options} disabled={disabled}
          description={descriptions[method]} onChange={(value) => {
            if (!Object.hasOwn(transformNames, value)) return;
            const method = value as Method;
            update(id, { method, window: method.startsWith("TS_") ? "20" : "1" });
          }} />
        {needsWindow(method) ? <Field>
          <FieldLabel htmlFor={`transform-window-${id}`}>交易日窗口</FieldLabel>
          <Input id={`transform-window-${id}`} type="number" min={minimumWindow(method)} max={252}
            value={window} disabled={disabled} required onChange={(event) => update(id, { window: event.target.value })} />
        </Field> : null}
        {needsIndustry(method) ? <Field>
          <FieldLabel htmlFor={`transform-taxonomy-${id}`}>申万分类版本</FieldLabel>
          <Input id={`transform-taxonomy-${id}`} value={taxonomy} maxLength={48} disabled={disabled} required
            onChange={(event) => update(id, { taxonomy: event.target.value })} />
        </Field> : null}
        {method === "RESIDUALIZE" ? <FieldSet>
          <FieldLegend>风险暴露</FieldLegend>
          {factors.filter((item) => item !== factor).map((item) => <Field key={item} orientation="horizontal">
            <Checkbox id={`transform-exposure-${id}-${item}`} disabled={disabled} checked={exposures.includes(item)}
              onCheckedChange={(checked) => update(id, { exposures: checked ? [...exposures, item] : exposures.filter((value) => value !== item) })} />
            <FieldLabel htmlFor={`transform-exposure-${id}-${item}`}>{labels[item] ?? item}</FieldLabel>
          </Field>)}
          {factors.length < 2 ? <FieldDescription>请在特征定义中另选一个因子作为风险暴露。</FieldDescription> : null}
        </FieldSet> : null}
        <Button type="button" variant="ghost" size="sm" className="w-fit" disabled={disabled}
          onClick={() => onChange(drafts.filter((draft) => draft.id !== id))}>移除此变换</Button>
      </FieldGroup>)}
      <Button type="button" variant="outline" size="sm" className="w-fit" disabled={disabled || drafts.length >= 6}
        onClick={() => onChange([...drafts, { id: Math.max(0, ...drafts.map(({ id }) => id)) + 1,
          factor: factors[0], method: "RAW", window: "1", exposures: [], taxonomy: "source_current" }])}>添加变换</Button>
    </FieldGroup>
  </FieldSet>;
}
