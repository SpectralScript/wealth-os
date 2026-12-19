import { useId, useState, type Dispatch, type SetStateAction } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { SelectField } from "@/components/ui/select-field";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import type { ResearchEvidence, RotationPlan } from "@/lib/api/research-judgments";

import { downloadResearchJson } from "./research-download";

export const rotationVersions = {
  "B-V0": "行业 ETF 等权基准", "B-V1": "纯相对动量", "B-V2": "加入绝对趋势", "B-V3": "加入行业景气",
  "B-V4": "加入日内及隔夜结构", "B-V5": "加入广度及持续性", "B-V6": "加入排名缓冲及动态退出",
  "B-V7": "加入双日市场过滤", "B-V8": "敞口去重与组合权重",
} satisfies Record<RotationPlan["primary_version"], string>;

type Version = keyof typeof rotationVersions;
type Policy = NonNullable<RotationPlan["policy"]>;
const maxPacketSize = 400_000;
export const rotationConfirmations = { none: "无额外形态", breakout: "突破此前 20 日最高收盘价", pullback: "回调再启动" };

export type RotationDraft = {
  version: Version | "none";
  source: string;
  entry: "3" | "5";
  exit: string;
  frequency: "5" | "10";
  packet: string;
  profile: NonNullable<Policy["profile"]>;
  confirmation: NonNullable<Policy["confirmation"]>;
  allocation: NonNullable<Policy["allocation"]>;
};

export function initialRotationDraft(
  version: RotationDraft["version"] = "none", plan?: RotationPlan, profile: RotationDraft["profile"] = "legacy",
): RotationDraft {
  return {
    version: plan?.primary_version ?? version, source: plan?.evidence_id ?? "",
    entry: plan?.policy?.entry_count === 5 ? "5" : "3", exit: String(plan?.policy?.exit_rank ?? 5),
    frequency: plan?.policy?.rebalance_sessions === 10 ? "10" : "5",
    profile: plan ? plan.policy?.profile ?? "legacy" : profile,
    confirmation: plan?.policy?.confirmation ?? "none", allocation: plan?.policy?.allocation ?? "equal",
    packet: plan ? JSON.stringify({ snapshot: plan.snapshot, policy: plan.policy }, null, 2) : "",
  };
}

function parse(value: string): { snapshot: RotationPlan["snapshot"]; policy?: RotationPlan["policy"] } | undefined {
  try {
    const decoded = JSON.parse(value);
    const packet = decoded?.plan ?? decoded;
    if (packet?.snapshot && Array.isArray(packet.snapshot.sectors) && packet.snapshot.sectors.length && Array.isArray(packet.snapshot.products)) return packet;
  } catch {
    return undefined;
  }
}

export function submittedRotationPlan(draft: RotationDraft): RotationPlan | undefined {
  if (draft.version === "none" || !draft.source) return;
  const packet = parse(draft.packet);
  const exit = Number(draft.exit);
  if (!packet || (draft.profile === "legacy" && (draft.version === "B-V7" || draft.version === "B-V8")) || !Number.isInteger(exit) || exit < Number(draft.entry) || exit > 20) return;
  return {
    evidence_id: draft.source, primary_version: draft.version, snapshot: packet.snapshot,
    policy: {
      ...packet.policy, profile: draft.profile, confirmation: draft.profile === "b_core" ? draft.confirmation : "none",
      allocation: draft.profile === "b_core" ? draft.allocation : "equal",
      entry_count: draft.entry === "5" ? 5 : 3, exit_rank: exit, rebalance_sessions: draft.frequency === "10" ? 10 : 5,
    },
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

function inputTemplate(profile: RotationDraft["profile"]) {
  if (profile === "legacy") return sample;
  return {
    snapshot: {
      ...sample.snapshot,
      benchmark: { ...sample.snapshot.benchmark, price_basis: "total_return", rank_stability: null, close: null },
      market_window: [{ session: 0, trade_date: "", known_at: "", close: null, ma60: null, return20: null, breadth20: null }],
      sectors: sample.snapshot.sectors.map((row) => ({
        ...row, close: null, ma20: null, atr20: null, prior_high20: null, prior_high3: null,
        pullback_distance_atr: null, breadth_change5: null, revision_breadth30: null, below_ma20_sessions: null, relative10: null,
      })),
      products: sample.snapshot.products.map((row) => ({
        ...row, listing_sessions: null, index_sessions: null, aum: null, volatility20: null, close: null, high: null, atr20: null,
        constituent_weights: null, constituents_known_at: null,
      })),
      exposure_pairs: [],
      index_sources: [],
    },
    policy: { anchor_session: 0, min_amount20: 30000000, max_tracking_error: 0.03, max_abs_premium: 0.005, exit_breadth: 0.4 },
  };
}

export function RotationPlanFields({ draft, onChange, evidence, disabled, onLoad, loading }: {
  draft: RotationDraft; onChange: Dispatch<SetStateAction<RotationDraft>>; evidence: ResearchEvidence[]; disabled: boolean;
  onLoad?: () => void; loading?: boolean;
}) {
  const id = useId();
  const [fileError, setFileError] = useState("");
  const patch = (next: Partial<RotationDraft>) => onChange((current) => ({ ...current, ...next }));
  const validPacket = Boolean(parse(draft.packet));
  const facts = evidence.filter((row) => row.category === "fact");
  const versions = Object.entries(rotationVersions).filter(([key]) => draft.profile === "b_core" || !["B-V7", "B-V8"].includes(key));
  return <FieldGroup className="gap-3">
    <SelectField id={`${id}-profile`} label="计算口径" value={draft.profile} disabled={disabled}
      options={{ b_core: "行业轮动核心口径", legacy: "历史轮动口径" }}
      onChange={(value) => patch({
        profile: value as RotationDraft["profile"],
        version: value === "legacy" && ["B-V7", "B-V8"].includes(draft.version) ? "B-V5" : draft.version,
      })} />
    <SelectField id={`${id}-version`} label="行业 ETF 轮动（可选）" value={draft.version} disabled={disabled}
      options={{ none: "不登记行业轮动", ...Object.fromEntries(versions.map(([key, label]) => [key, `${strategyDisplayCode(key)} · ${label}`])) }}
      onChange={(version) => patch({ version: version as RotationDraft["version"] })} />
    {draft.version !== "none" ? <>
      {draft.profile === "b_core" ? <FieldGroup layout="pair">
        <SelectField id={`${id}-confirmation`} label="右侧确认实验" value={draft.confirmation} disabled={disabled}
          options={rotationConfirmations} onChange={(confirmation) => patch({ confirmation: confirmation as RotationDraft["confirmation"] })} />
        <SelectField id={`${id}-allocation`} label={`${strategyDisplayCode("B-V8")} · 敞口去重与组合权重`} value={draft.allocation} disabled={disabled}
          options={{ equal: "等权", inverse_volatility: "逆波动率" }}
          onChange={(allocation) => patch({ allocation: allocation as RotationDraft["allocation"] })} />
      </FieldGroup> : null}
      <SelectField id={`${id}-source`} label="截面来源事实" value={draft.source} disabled={disabled}
        options={Object.fromEntries(facts.map((item) => [item.id, item.title]))}
        onChange={(source) => patch({ source })} placeholder="选择本页可用事实" />
      <FieldGroup layout="triple">
        <SelectField id={`${id}-entry`} label="进入名次" value={draft.entry} disabled={disabled} options={{ 3: "前 3", 5: "前 5" }}
          onChange={(entry) => patch({ entry: entry as RotationDraft["entry"] })} />
        <Field><FieldLabel htmlFor={`${id}-exit`}>排名缓冲末位（从 {strategyDisplayCode("B-V6")} 排名缓冲与动态退出开始）</FieldLabel>
          <Input id={`${id}-exit`} type="number" value={draft.exit} min={Number(draft.entry)} max={20} step={1} required disabled={disabled}
            onChange={(event) => patch({ exit: event.target.value })} /></Field>
        <SelectField id={`${id}-frequency`} label="调整频率" value={draft.frequency} disabled={disabled} options={{ 5: "每 5 个交易日", 10: "每 10 个交易日" }}
          onChange={(frequency) => patch({ frequency: frequency as RotationDraft["frequency"] })} />
      </FieldGroup>
      <Field data-invalid={Boolean(fileError)}>
        <FieldLabel htmlFor={`${id}-file`}>导入收盘截面（可选）</FieldLabel>
        <Input id={`${id}-file`} type="file" accept=".json,application/json" disabled={disabled}
          aria-describedby={fileError ? `${id}-file-error` : undefined} onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (!file) return;
            if (file.size > maxPacketSize) { setFileError("截面资料文件限 400 KB。"); return; }
            void file.text().then((contents) => {
              const packet = parse(contents);
              if (!packet) { setFileError("文件缺少可读取的行业与 ETF 截面。"); return; }
              setFileError("");
              patch({ packet: JSON.stringify(packet) });
            }, () => setFileError("无法读取截面资料。"));
          }} />
        {fileError ? <FieldError id={`${id}-file-error`}>{fileError}</FieldError> : null}
      </Field>
      <Field data-invalid={Boolean(draft.packet.trim()) && !validPacket}>
        <FieldLabel htmlFor={`${id}-packet`}>收盘截面资料（JSON）</FieldLabel>
        <Textarea id={`${id}-packet`} className="font-mono" rows={6} maxLength={maxPacketSize} required value={draft.packet} disabled={disabled}
          aria-describedby={`${id}-help`} onChange={(event) => patch({ packet: event.target.value })} />
        <FieldDescription id={`${id}-help`}>同一截面使用一级行业或专题。时间带时区，收益与折溢价用小数，成交额用元，Slope20 填对数价格日斜率。共用敞口的 ETF 填写相同分组。
          {draft.profile === "b_core" ? " 使用真实全收益基准、收盘后已知的市场广度和基金资料。规模填元，上市和指数历史填交易日数。可在 index_sources 提供带来源版本的指数日线，由 WealthQuant 计算价格因子。" : ""}
        </FieldDescription>
        {!validPacket && draft.packet.trim() ? <FieldError>请提供包含行业和产品数组的有效截面对象。</FieldError> : null}
        <InlineGroup align="stretch">
          <Button type="button" size="sm" variant="outline" disabled={disabled || Boolean(draft.packet)} onClick={() => patch({ packet: JSON.stringify(inputTemplate(draft.profile), null, 2) })}>填入字段模板</Button>
          <Button type="button" size="sm" variant="outline" disabled={disabled}
            onClick={() => downloadResearchJson(`sector-rotation-${draft.profile}.json`, inputTemplate(draft.profile))}>下载截面模板</Button>
          {onLoad ? <Button type="button" size="sm" variant="outline" disabled={loading || disabled || Boolean(draft.packet)} onClick={onLoad}>{loading ? "正在读取上一版" : "载入上一版资料"}</Button> : null}
        </InlineGroup>
      </Field>
    </> : null}
  </FieldGroup>;
}
