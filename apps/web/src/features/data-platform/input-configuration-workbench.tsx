"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { SelectField } from "@/components/ui/select-field";
import { Separator } from "@/components/ui/separator";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { maximumInputFactors } from "@/features/factors/factor-catalog-query";
import { FactorTransformFields, freezeFactorTransforms, transformNames, type TransformDraft } from "@/features/factors/factor-transform-fields";
import { FactorValuesPanel } from "@/features/factors/factor-values-panel";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import { FixedDatasetPanel } from "@/features/data-platform/fixed-dataset-panel";
import { InputInspectionPanel } from "@/features/data-platform/input-inspection-panel";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import { predictionLabelName } from "@/lib/api/prediction-research";
import type { FixedDataVersionRead, InputConfigurationCreate, InputConfigurationOptionsRead, InputConfigurationRead, InputDefinitionRead } from "@/types/data-platform";

type WindowTemplate = NonNullable<InputConfigurationOptionsRead["window_templates"]>[number];

const definitionLabels: Record<string, string> = {
  explicit: "明确候选集合", research: "历史研究股票池", deployable: "可部署股票池",
  total_return_1d: "单日总收益", close_to_moving_average_5d: "收盘价相对五日均线",
  book_to_price: "市净率倒数", adjusted_close_price: "后复权收盘价",
  sma_20d: "二十日均线（SMA20）",
  adx_14d: "平均趋向指数（ADX14）", plus_di_14d: "正向指标（+DI14）", minus_di_14d: "负向指标（−DI14）",
  kdj_k_9_3_3: "KDJ K 线", kdj_d_9_3_3: "KDJ D 线", kdj_j_9_3_3: "KDJ J 线",
  operating_cash_yield: "经营现金流收益率", industry_size_neutral_value: "行业和规模中性价值",
  industry_value_percentile: "行业内价值百分位", value_quality_signed_interaction: "价值与盈利排名乘积（模型变量 E13）", rsi_20d: "二十日相对强弱（RSI20）", return_on_equity: "净资产收益率",
  forward_adjusted_return_1d: "未来一交易日复权收益",
  forward_adjusted_return_5d: "未来五交易日复权收益", forward_volatility_5d: "未来五交易日波动率",
};

export function InputConfigurationWorkbench({ onPrepare, onBrowse, initialFactors }: { onPrepare: () => void; onBrowse: () => void; initialFactors?: string[] }) {
  const { client, cacheScope } = useDataPlatformClient();
  if (!client) return <LoadingState>正在检查登录状态</LoadingState>;
  return <Workbench key={cacheScope} client={client} cacheScope={cacheScope ?? "anonymous"} onPrepare={onPrepare} onBrowse={onBrowse} initialFactors={initialFactors} />;
}

function Workbench({ client, cacheScope, onPrepare, onBrowse, initialFactors }: { client: DataPlatformClient; cacheScope: string; onPrepare: () => void; onBrowse: () => void; initialFactors?: string[] }) {
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState("");
  const [busy, setBusy] = useState(false);
  const [configurationId, setConfigurationId] = useState("");
  const [versionCursors, setVersionCursors] = useState<(string | null)[]>([null]);
  const [savedCursors, setSavedCursors] = useState<(string | null)[]>([null]);
  const options = useQuery({ queryKey: ["input-options", cacheScope], queryFn: ({ signal }) => client.getInputConfigurationOptions(signal), staleTime: 0 });
  const versions = useQuery({ queryKey: ["input-versions", cacheScope, versionCursors.at(-1)], queryFn: ({ signal }) => client.listFixedDataVersions("cn_a_daily_bars", versionCursors.at(-1), signal), staleTime: 0 });
  const saved = useQuery({ queryKey: ["input-configurations", cacheScope, savedCursors.at(-1)], queryFn: ({ signal }) => client.listInputConfigurations(savedCursors.at(-1), signal), staleTime: 0 });
  const referenceId = selected || versions.data?.items[0]?.id;
  const version = useQuery({ queryKey: ["input-version", cacheScope, referenceId], queryFn: ({ signal }) => client.getFixedDataVersion(referenceId!, signal), enabled: Boolean(referenceId && options.data?.can_freeze), staleTime: 0 });
  const frozen = useQuery({ queryKey: ["frozen-input", cacheScope, configurationId], queryFn: ({ signal }) => client.getInputConfiguration(configurationId, signal), enabled: Boolean(configurationId), staleTime: 0, retry: false });
  if (options.isPending || versions.isPending) return <LoadingState>正在读取公共定义和授权版本</LoadingState>;
  if (options.isError || versions.isError) return <DataPlatformErrorState error={options.error ?? versions.error} onRetry={() => { void options.refetch(); void versions.refetch(); }} />;
  return <div className="flex min-w-0 flex-col gap-6">
    <Alert><AlertTitle>先锁定输入，再检查数据质量</AlertTitle><AlertDescription>保存所选来源、定义和范围后，可重新核对同一输入。依赖完整时可另行通过 Worker 构建锁定的数据集；保存配置不会启动计算，研究质量与因子用途分别准入。</AlertDescription></Alert>
    <section className="flex min-w-0 flex-col gap-3" aria-label="我的输入配置">
      <h3 className="font-semibold">我的输入配置</h3>
      {saved.isPending ? <LoadingState>正在读取已冻结配置</LoadingState> : saved.isError ? <DataPlatformErrorState error={saved.error} onRetry={() => void saved.refetch()} /> : saved.data.items.length ? <>
        <Field><FieldLabel htmlFor="input-saved">选择已有配置</FieldLabel><Select value={configurationId} disabled={busy} onValueChange={setConfigurationId}><SelectTrigger id="input-saved"><SelectValue placeholder="选择已冻结配置" /></SelectTrigger><SelectContent><SelectGroup>{saved.data.items.map((item) => <SelectItem value={item.id} key={item.id}>{item.name} · {item.configuration_hash.slice(0, 19)}</SelectItem>)}</SelectGroup></SelectContent></Select></Field>
        <div className="flex flex-wrap gap-2"><Button variant="outline" disabled={savedCursors.length === 1} onClick={() => setSavedCursors(savedCursors.slice(0, -1))}>上一组配置</Button><Button variant="outline" disabled={!saved.data.next_cursor} onClick={() => setSavedCursors([...savedCursors, saved.data.next_cursor])}>下一组配置</Button></div>
      </> : <EmptyState title="暂无已保存的输入配置">选择有权使用的数据版本、范围和字段定义后，即可保存仅自己可见的配置。</EmptyState>}
    </section>
    {configurationId ? <section className="flex min-w-0 flex-col gap-4" aria-label="查看已锁定的输入">
      {frozen.isFetching ? <LoadingState>正在核对冻结输入</LoadingState> : null}
      {frozen.isError ? <DataPlatformErrorState error={frozen.error} onRetry={() => void frozen.refetch()} /> : frozen.data ? <FrozenConfiguration canBuild={options.data.can_freeze} key={frozen.data.id} result={frozen.data} onBrowse={onBrowse} client={client} cacheScope={cacheScope} onPrepare={onPrepare} onFreeze={() => setConfigurationId("")} onSelect={setConfigurationId} /> : null}
      <div className="flex flex-wrap gap-2"><Button variant="outline" disabled={frozen.isFetching} onClick={() => void frozen.refetch()}>重新读取配置</Button>{options.data.can_freeze ? <Button onClick={() => setConfigurationId("")}>新建配置</Button> : null}</div>
    </section> : options.data.can_freeze ? <section className="flex min-w-0 flex-col gap-4" aria-label="新输入配置">
      <Separator />
      {!versions.data.items.length ? <EmptyState title="暂无可配置的授权版本" action={<Button onClick={onPrepare}>准备日行情</Button>}>请先准备数据或登记可信来源，再锁定所需版本。</EmptyState> : <>
        <Field>
          <FieldLabel htmlFor="input-reference">固定来源版本</FieldLabel>
          <Select value={referenceId} disabled={busy} onValueChange={setSelected}>
            <SelectTrigger id="input-reference"><SelectValue placeholder="选择授权版本" /></SelectTrigger>
            <SelectContent className="max-w-[var(--radix-select-content-available-width)]"><SelectGroup>{versions.data.items.map((ref) => (
              <SelectItem key={ref.id} value={ref.id} className="whitespace-normal">引用 {ref.id.slice(0, 8)} · {ref.label} · {ref.version_id.slice(0, 19)}</SelectItem>
            ))}</SelectGroup></SelectContent>
          </Select>
        </Field>
        <div className="flex flex-wrap gap-2"><Button variant="outline" disabled={busy || versionCursors.length === 1} onClick={() => { setSelected(""); setVersionCursors(versionCursors.slice(0, -1)); }}>上一组来源</Button><Button variant="outline" disabled={busy || !versions.data.next_cursor} onClick={() => { setSelected(""); setVersionCursors([...versionCursors, versions.data.next_cursor]); }}>下一组来源</Button><Button variant="ghost" disabled={busy} onClick={() => { void versions.refetch(); void version.refetch(); }}>刷新来源</Button></div>
        {version.isPending ? <LoadingState>正在核对固定来源</LoadingState> : version.isError ? <DataPlatformErrorState error={version.error} onRetry={() => void version.refetch()} /> : <ConfigurationForm key={referenceId} detail={version.data} options={options.data} client={client} cacheScope={cacheScope} initialFactors={initialFactors} onBusy={setBusy} onFrozen={(result) => { void queryClient.invalidateQueries({ queryKey: ["input-configurations", cacheScope] }); setConfigurationId(result.id); }} />}
      </>}
    </section> : <EmptyState title="当前账号只能查看自己的配置">冻结操作需要研究员、操作员或管理员角色。来源授权不会自动转为配置共享。</EmptyState>}
  </div>;
}

function ConfigurationForm({ detail, options: initialOptions, client, cacheScope, initialFactors, onFrozen, onBusy }: { detail: FixedDataVersionRead; options: InputConfigurationOptionsRead; client: DataPlatformClient; cacheScope: string; initialFactors?: string[]; onFrozen: (result: InputConfigurationRead) => void; onBusy: (busy: boolean) => void }) {
  const [name, setName] = useState("daily_input");
  const [symbols, setSymbols] = useState("");
  const [requestedProfile, setObservationProfile] = useState<"compact" | "history" | "cross_section">("compact");
  const scopedOptions = useQuery({
    queryKey: ["fixed-input-options", cacheScope, detail.reference.id, detail.source_identity],
    queryFn: ({ signal }) => client.getInputConfigurationOptions(signal, detail.reference.id),
    enabled: Boolean(detail.reference.prepared_assets),
    retry: false,
    gcTime: 0,
  });
  const options = scopedOptions.data ?? initialOptions;
  const observationProfile = options.observation_profile ?? requestedProfile;
  const maximumSymbols = observationProfile === "history" ? 1 : observationProfile === "cross_section" ? 20 : 2;
  const maximumDays = observationProfile === "history" ? 366 : observationProfile === "cross_section" ? 1 : 31;
  const [start, setStart] = useState(detail.business_time_start?.slice(0, 10) ?? "");
  const [end, setEnd] = useState(detail.business_time_end?.slice(0, 10) ?? "");
  const [universe, setUniverse] = useState<InputConfigurationCreate["universe"]>("explicit");
  const [chosenFeatures, setFeatures] = useState<string[] | null>(null);
  const [transformDrafts, setTransformDrafts] = useState<TransformDraft[]>([]);
  const [label, setLabel] = useState("none");
  const [history, setHistory] = useState<InputConfigurationCreate["required_history_mode"]>("current_restated");
  const [revision, setRevision] = useState<InputConfigurationCreate["revision_view"]>("latest_within_version");
  const [asOf, setAsOf] = useState("");
  const [readinessProfile, setReadinessProfile] = useState<"standard" | "complete_history">("standard");
  const [validation, setValidation] = useState<string | null>(null);
  const save = useMutation({ mutationFn: (body: InputConfigurationCreate) => client.freezeInputConfiguration(body), onSuccess: onFrozen, onMutate: () => onBusy(true), onSettled: () => onBusy(false), retry: false });
  const assets = detail.reference.prepared_assets;
  const featureOptions = options.items.filter((item) => item.kind === "features").map((item) => {
    const missing = assets ? item.input_assets.filter((asset) => !assets.includes(asset)) : [];
    return { item, reason: item.declaration_reason ?? (missing.length ? `所选版本缺少 ${missing.join("、")}` : null) };
  });
  const availableFields = new Set(featureOptions.filter(({ reason }) => !reason).map(({ item }) => item.name));
  const features = chosenFeatures ?? (initialFactors ?? []).filter((field) => availableFields.has(field));
  const unavailable = (initialFactors ?? []).filter((field) => !availableFields.has(field));
  const windowGroups = (options.window_templates ?? []).map((template) => ({
    ...template, variants: template.variants.filter((item) => availableFields.has(item.field)),
  })).filter(({ variants }) => variants.length > 1);
  const parameterizedFields = new Set(windowGroups.flatMap(({ variants }) => variants.map(({ field }) => field)));
  const regularFeatures = featureOptions.filter(({ item }) => !parameterizedFields.has(item.name));
  const isPinned = (name: string) => name in definitionLabels || Boolean(initialFactors?.includes(name));
  const highlightedGroup = (group: WindowTemplate) => group.variants.some(({ field }) =>
    field in definitionLabels || features.includes(field));
  function updateFeatures(next: string[]) {
    setFeatures(next);
    setTransformDrafts((drafts) => drafts.filter(({ factor }) => next.includes(factor))
      .map((draft) => ({ ...draft, exposures: draft.exposures.filter((item) => next.includes(item)) })));
  }
  if (scopedOptions.isError) return <DataPlatformErrorState error={scopedOptions.error} onRetry={() => void scopedOptions.refetch()} />;
  const definitions = options.items.filter((item) => item.kind === "universes" && item.name === universe || item.kind === "features" && features.includes(item.name) || item.kind === "labels" && item.name === label);
  return <>
    <p className="break-all text-sm text-muted-foreground">产品：{detail.reference.item_code}；公共规格：{detail.data_name}；历史模式：{detail.history_mode}。日期左闭右开，范围须与已授权的准备组一致。</p>
    {detail.source_names.includes("synthetic_local_fixture") ? <Alert><AlertTitle>合成契约样本</AlertTitle><AlertDescription>此来源用于开发验收，完整历史标签不会赋予真实研究或交易准入。</AlertDescription></Alert> : null}
    {unavailable.length ? <Alert><AlertTitle>当前准备组缺少拟选因子的依赖</AlertTitle><AlertDescription>
      <ul>{unavailable.map((name) => <li key={name}>{name} · {featureOptions.find(({ item }) => item.name === name)?.reason ?? "暂无可冻结的定义"}</li>)}</ul>
    </AlertDescription></Alert> : null}
    <form onSubmit={(event) => {
      event.preventDefault(); setValidation(null); save.reset();
      const entities = symbols.split(",").map((s) => s.trim()).filter(Boolean);
      if (!/^[a-z][a-z0-9_-]{0,63}$/.test(name) || !entities.length || entities.length > maximumSymbols || new Set(entities).size !== entities.length || entities.some((s) => !/^\d{6}\.(SH|SZ)$/.test(s))) { setValidation(`请填写有效配置名称和 1 至 ${maximumSymbols} 个不同的沪深证券代码。`); return; }
      const span = (Date.parse(end) - Date.parse(start)) / 86400000;
      if (!start || !end || !(span > 0 && span <= maximumDays) ||
        (observationProfile === "compact" && start.slice(0, 7) !== new Date(Date.parse(end) - 86400000).toISOString().slice(0, 7))) {
        setValidation(observationProfile === "compact" ? "请选择左闭右开的有效单月日期范围。" : `请选择左闭右开且不超过 ${maximumDays} 天的固定区间。`); return;
      }
      try {
        const factorTransforms = freezeFactorTransforms(transformDrafts);
        save.mutate({ name, reference_id: detail.reference.id, symbols: entities, start, end, universe, features, labels: label === "none" ? [] : [label], required_history_mode: history, revision_view: revision, as_of: revision === "point_in_time" ? asOf || null : null, readiness_profile: readinessProfile, ...(observationProfile === "compact" ? {} : { observation_profile: observationProfile }), ...(factorTransforms.length ? { factor_transforms: factorTransforms } : {}) });
      } catch (error) {
        setValidation(error instanceof Error ? error.message : "请检查因子变换参数。");
      }
    }}>
      <FieldGroup className="grid gap-4 sm:grid-cols-2">
        <Field><FieldLabel htmlFor="input-name">配置名称</FieldLabel><Input id="input-name" value={name} disabled={save.isPending} onChange={(event) => setName(event.target.value)} /><FieldDescription>小写字母开头，可含数字、下划线和短横线；最多 64 字符。</FieldDescription></Field>
        {assets ? <Field>
          <FieldLabel htmlFor="input-observation-profile">固定观测范围</FieldLabel>
          <Select value={observationProfile} disabled={save.isPending || Boolean(options.observation_profile)} onValueChange={(value) => {
            if (value === "compact" || value === "history" || value === "cross_section") setObservationProfile(value);
          }}><SelectTrigger id="input-observation-profile"><SelectValue /></SelectTrigger><SelectContent><SelectGroup>
            <SelectItem value="compact">单月双证券</SelectItem>
            <SelectItem value="history">单证券历史（最多一年）</SelectItem>
            <SelectItem value="cross_section">单日截面（最多 20 只）</SelectItem>
          </SelectGroup></SelectContent></Select>
        </Field> : null}
        <Field><FieldLabel htmlFor="input-symbols">输入证券代码</FieldLabel><Input id="input-symbols" value={symbols} disabled={save.isPending} placeholder="000001.SZ,600000.SH" onChange={(event) => setSymbols(event.target.value)} /></Field>
        <Field><FieldLabel htmlFor="input-start">输入开始日期（包含）</FieldLabel><DatePicker id="input-start" aria-label="输入开始日期（包含）" value={start} disabled={save.isPending} onChange={setStart} /></Field>
        <Field><FieldLabel htmlFor="input-end">输入结束日期（不含）</FieldLabel><DatePicker id="input-end" aria-label="输入结束日期（不含）" value={end} disabled={save.isPending} onChange={setEnd} /></Field>
        <Field><FieldLabel htmlFor="input-universe">股票池定义</FieldLabel><Select value={universe} disabled={save.isPending} onValueChange={(value) => setUniverse(value as typeof universe)}><SelectTrigger id="input-universe"><SelectValue /></SelectTrigger><SelectContent><SelectGroup>{options.items.filter((item) => item.kind === "universes").map((item) => <SelectItem value={item.name} key={item.name}>{definitionLabels[item.name] ?? item.name}</SelectItem>)}</SelectGroup></SelectContent></Select></Field>
        <Field><FieldLabel htmlFor="input-label">标签定义</FieldLabel><Select value={label} disabled={save.isPending} onValueChange={setLabel}><SelectTrigger id="input-label"><SelectValue /></SelectTrigger><SelectContent><SelectGroup><SelectItem value="none">无标签</SelectItem>{options.items.filter((item) => item.kind === "labels").map((item) => <SelectItem key={item.name} value={item.name}>{definitionLabels[item.name] ?? predictionLabelName(item.name)}</SelectItem>)}</SelectGroup></SelectContent></Select></Field>
        <FieldSet className="sm:col-span-2">
          <FieldLegend>特征定义（最多三项）</FieldLegend>
          <FieldGroup>
            {regularFeatures.filter(({ item, reason }) => !reason && isPinned(item.name)).map(({ item }) => (
              <FeatureChoice key={item.name} item={item} features={features} pending={save.isPending} onChange={updateFeatures} />
            ))}
            {windowGroups.filter(highlightedGroup).map((group) => <WindowFeatureChoice key={group.key}
              group={group} features={features} pending={save.isPending} onChange={updateFeatures} />)}
            <details className="text-sm">
              <summary className="cursor-pointer">全部公共特征与当前限制</summary>
              <div className="mt-3 flex max-h-72 flex-col gap-3 overflow-auto">
                {regularFeatures.filter(({ item, reason }) => reason || !isPinned(item.name)).map(({ item, reason }) => reason ? (
                  <div key={item.name}>
                    <p className="font-medium">{definitionLabels[item.name] ?? item.name}</p>
                    <p className="text-muted-foreground">{reason}</p>
                  </div>
                ) : <FeatureChoice key={item.name} item={item} features={features} pending={save.isPending} onChange={updateFeatures} />)}
                {windowGroups.filter((group) => !highlightedGroup(group)).map((group) => <WindowFeatureChoice key={group.key}
                  group={group} features={features} pending={save.isPending} onChange={updateFeatures} />)}
              </div>
            </details>
          </FieldGroup>
        </FieldSet>
        {assets ? <FactorTransformFields factors={features} labels={definitionLabels} drafts={transformDrafts}
          onChange={setTransformDrafts} disabled={save.isPending || scopedOptions.isPending} /> : null}
        <Field><FieldLabel htmlFor="input-history">历史要求</FieldLabel><Select value={history} disabled={save.isPending} onValueChange={(value) => setHistory(value as typeof history)}><SelectTrigger id="input-history"><SelectValue /></SelectTrigger><SelectContent><SelectGroup><SelectItem value="current_restated">接受当前重述</SelectItem><SelectItem value="complete">要求完整历史</SelectItem></SelectGroup></SelectContent></Select></Field>
        <Field><FieldLabel htmlFor="input-readiness-policy">质量检查规则</FieldLabel><Select value={readinessProfile} disabled={save.isPending} onValueChange={(value) => setReadinessProfile(value as typeof readinessProfile)}><SelectTrigger id="input-readiness-policy"><SelectValue /></SelectTrigger><SelectContent><SelectGroup><SelectItem value="standard">标准检查</SelectItem><SelectItem value="complete_history">标准检查，要求历史数据完整</SelectItem></SelectGroup></SelectContent></Select><FieldDescription>所需数据齐全后，可锁定检查规则并创建数据集。本项只检查股票池和特征。标签成熟度和历史时点适用性需另行验证。最低覆盖率：{options.readiness_policies?.[readinessProfile] ? `${Number(options.readiness_policies[readinessProfile].minimum_coverage) * 100}%` : "未提供"}；每年最低合格样本：{String(options.readiness_policies?.[readinessProfile]?.minimum_eligible_samples_per_year ?? "未提供")}。</FieldDescription></Field>
        <Field><FieldLabel htmlFor="input-revision">输入修订视图</FieldLabel><Select value={revision} disabled={save.isPending} onValueChange={(value) => setRevision(value as typeof revision)}><SelectTrigger id="input-revision"><SelectValue /></SelectTrigger><SelectContent><SelectGroup><SelectItem value="latest_within_version">版本内最新修订</SelectItem><SelectItem value="point_in_time">指定可知时点</SelectItem></SelectGroup></SelectContent></Select></Field>
        {revision === "point_in_time" ? <Field className="sm:col-span-2"><FieldLabel htmlFor="input-asof">输入可知时点（含时区）</FieldLabel><Input id="input-asof" value={asOf} disabled={save.isPending} placeholder="2026-10-20T08:00:00Z" onChange={(event) => setAsOf(event.target.value)} /><FieldDescription>须选择完整历史；当前重述版本将明确拒绝。</FieldDescription></Field> : null}
      </FieldGroup>
      <div className="mt-5 flex flex-col gap-3"><DefinitionDetails definitions={definitions} />
        {validation ? <Alert variant="destructive"><AlertTitle>请检查输入</AlertTitle><AlertDescription>{validation}</AlertDescription></Alert> : null}
        {save.isError ? <DataPlatformErrorState error={save.error} /> : null}
        <Button type="submit" className="w-fit" disabled={save.isPending || Boolean(assets && scopedOptions.isPending) || detail.source_identity !== options.source_identity}>{save.isPending ? "正在校验并冻结…" : "保存并锁定配置"}</Button>
        {save.isPending ? <LoadingState>正在校验精确来源与公共定义</LoadingState> : null}
      </div>
    </form>
  </>;
}

function FrozenConfiguration({ canBuild, result, onBrowse, client, cacheScope, onPrepare, onFreeze, onSelect }: { canBuild: boolean; result: InputConfigurationRead; onBrowse: () => void; client: DataPlatformClient; cacheScope: string; onPrepare: () => void; onFreeze: () => void; onSelect: (id: string) => void }) {
  const { snapshot } = result;
  const transforms = snapshot.selection.factor_transforms ?? [];
  const fields = [...(snapshot.selection.features ?? []), ...transforms.map(({ name }) => name)];
  const showObservations = Boolean(snapshot.selection.observation_profile || transforms.length);
  const transformLabels = Object.fromEntries(transforms.map(({ name, factor, method, lookback }) => [
    name, `${definitionLabels[factor] ?? factor} · ${transformNames[method]}${lookback ? `（${lookback} 日）` : ""}`,
  ]));
  const [inspect, setInspect] = useState(false);
  return <div className="flex min-w-0 flex-col gap-4" aria-live="polite">
    <div className="flex flex-wrap items-center gap-2"><h3 className="font-semibold">输入配置已锁定 · {result.name}</h3><Badge variant="secondary">仅本人可见</Badge><Badge variant="outline">{result.dataset_status === "saved" ? "数据集已保存" : result.dataset_status === "ready_to_build" ? "依赖已绑定" : "所需数据未齐全"}</Badge></div>
    <dl className="grid min-w-0 gap-3 text-sm sm:grid-cols-2"><div><dt className="text-muted-foreground">证券范围</dt><dd>{snapshot.selection.symbols.join("、")}</dd></div><div><dt className="text-muted-foreground">日期范围（左闭右开）</dt><dd>{snapshot.selection.start} 至 {snapshot.selection.end}</dd></div><div><dt className="text-muted-foreground">历史模式</dt><dd>{snapshot.history_mode}</dd></div><div><dt className="text-muted-foreground">公共数据规格</dt><dd>{snapshot.data_name}</dd></div></dl>
    <p className="break-all font-mono text-xs">配置身份：{result.configuration_hash}</p><p className="break-all font-mono text-xs">来源版本：{snapshot.version_id}</p>
    {result.blockers.length ? <Alert><AlertTitle>当前使用边界</AlertTitle><AlertDescription><ul className="flex list-disc flex-col gap-2 pl-4">{result.blockers.map((blocker) => <li key={blocker.code}>{blocker.message}（{blocker.owner} · {blocker.code}）</li>)}</ul></AlertDescription></Alert> : null}
    <DefinitionDetails definitions={snapshot.definitions} />
    {transforms.length ? <div>
      <h4 className="text-sm font-semibold">已锁定的变换</h4>
      <ul className="mt-2 grid gap-2 text-sm">{transforms.map((item) => <li key={item.name} className="break-words">
        {transformLabels[item.name]} <span className="font-mono text-xs text-muted-foreground">{item.name}</span>
        {item.exposures?.length ? <p className="text-muted-foreground">风险暴露 {item.exposures.join("、")}</p> : null}
        {item.taxonomy_version ? <p className="text-muted-foreground">申万分类版本 {item.taxonomy_version}</p> : null}
      </li>)}</ul>
    </div> : null}
    <details className="min-w-0 text-sm"><summary className="cursor-pointer">查看数据来源与版本信息</summary><dl className="mt-3 flex flex-col gap-2 break-all font-mono text-xs"><dt>数据项代码与规格校验值</dt><dd>{snapshot.item_code} · {snapshot.schema_hash}</dd><dt>数据来源与准备任务</dt><dd>{snapshot.source_names.join("、")} · {snapshot.source_binding?.preparation_run_id ?? "独立合成契约样本"}</dd><dt>查询校验值和运行环境</dt><dd>{snapshot.query_hash}<br />{snapshot.source_identity}</dd></dl></details>
    <FixedDatasetPanel result={result} client={client} cacheScope={cacheScope} canBuild={canBuild} />
    {result.dataset_status === "saved" && showObservations && fields.length > 0
      ? <ConfiguredFactorObservations configuration={result.id} fields={fields} labels={transformLabels} />
      : null}
    <Button variant="outline" className="w-fit" onClick={onBrowse}>浏览固定来源数据</Button>
    <Button variant="outline" className="w-fit" aria-expanded={inspect} aria-controls="input-inspection" onClick={() => setInspect(!inspect)}>{inspect ? "收起输入检查" : "检查数据质量与来源"}</Button>
    {inspect ? <InputInspectionPanel client={client} configurationId={result.id} cacheScope={cacheScope} onPrepare={onPrepare} onFreeze={onFreeze} onSelect={onSelect} /> : null}
  </div>;
}

function ConfiguredFactorObservations({ configuration, fields, labels }: {
  configuration: string; fields: string[]; labels: Record<string, string>;
}) {
  const { accessToken, user } = useSession();
  const [field, setField] = useState(fields[0]);
  if (!accessToken || !user) return null;
  return <section className="flex min-w-0 flex-col gap-4" aria-label="配置中的固定因子">
    <FieldGroup><Field>
      <FieldLabel htmlFor="configured-factor">查看已固定的因子</FieldLabel>
      <Select value={field} onValueChange={setField}>
        <SelectTrigger id="configured-factor"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>
          {fields.map((item) => <SelectItem key={item} value={item}>{labels[item] ?? definitionLabels[item] ?? item}</SelectItem>)}
        </SelectGroup></SelectContent>
      </Select>
    </Field></FieldGroup>
    <FactorValuesPanel key={field} token={accessToken} owner={user.id}
      configuration={configuration} factor={field} availableFactors={fields} />
  </section>;
}

function WindowFeatureChoice({ group, features, pending, onChange }: {
  group: WindowTemplate;
  features: string[];
  pending: boolean;
  onChange: (names: string[]) => void;
}) {
  const [requested, setRequested] = useState("");
  const preferred = group.variants.find(({ field }) => field === group.default_field) ?? group.variants[0];
  const active = group.variants.find(({ field }) => field === requested) ?? preferred;
  const chosen = group.variants.filter(({ field }) => features.includes(field));
  const title = group.key === "momentum" ? "多周期动量" : definitionLabels[group.default_field] ?? preferred.name;
  return <FieldSet>
    <FieldLegend>{title}</FieldLegend>
    <FieldGroup layout="toolbar" className="items-end">
      <SelectField id={`input-window-${group.key}`} label={`${title}的时间周期`} value={active.field}
        options={group.variants.map(({ field, label }) => ({ value: field, label }))}
        disabled={pending} onChange={setRequested} />
      <Button type="button" size="sm" variant="outline" disabled={pending || features.length >= maximumInputFactors || features.includes(active.field)}
        onClick={() => onChange([...features, active.field])}>添加此周期</Button>
    </FieldGroup>
    {chosen.length ? <div className="flex flex-wrap gap-1.5">{chosen.map(({ field, label }) => <Button
      key={field} type="button" variant="secondary" size="sm" disabled={pending}
      onClick={() => onChange(features.filter((name) => name !== field))}>移除 {label}</Button>)}</div> : null}
  </FieldSet>;
}

function FeatureChoice({ item, features, pending, onChange }: {
  item: InputDefinitionRead; features: string[]; pending: boolean; onChange: (names: string[]) => void;
}) {
  const checked = features.includes(item.name);
  const id = `input-feature-${item.name}`;
  return <Field orientation="horizontal">
    <Checkbox id={id} checked={checked} disabled={pending || (!checked && features.length >= maximumInputFactors)} onCheckedChange={(value) => onChange(value === true ? [...features, item.name] : features.filter((name) => name !== item.name))} />
    <div className="flex flex-col gap-1">
      <FieldLabel htmlFor={id}>{definitionLabels[item.name] ?? item.name}</FieldLabel>
      {item.evaluation_reason ? <FieldDescription>{item.evaluation_reason}</FieldDescription> : null}
    </div>
  </Field>;
}

function DefinitionDetails({ definitions }: { definitions: InputDefinitionRead[] }) {
  return <details className="min-w-0 text-sm"><summary className="cursor-pointer">所选公共定义与字段单位</summary><div className="mt-3 flex min-w-0 flex-col gap-4">{definitions.map((item) => <div key={`${item.kind}:${item.name}`} className="min-w-0"><p className="font-medium">{definitionLabels[item.name] ?? item.name}</p><p className="break-words text-muted-foreground">{item.description}</p><p className="break-all font-mono text-xs">{item.name} · {item.definition_hash}</p><p className="break-words text-xs">输入资产：{item.input_assets.join("、") || "未声明"}</p><p className="text-xs text-muted-foreground">来源声明：{item.declaration_reason ?? "默认来源声明支持；实际数据、授权与执行准入另验"}</p><div className="mt-2 overflow-x-auto"><Table><TableHeader><TableRow><TableHead>公共字段</TableHead><TableHead>类型</TableHead><TableHead>单位</TableHead></TableRow></TableHeader><TableBody>{item.fields.map((field) => <TableRow key={field.name}><TableCell className="font-mono text-xs">{field.name}</TableCell><TableCell>{field.type}</TableCell><TableCell>{field.unit ?? "未声明"}</TableCell></TableRow>)}</TableBody></Table></div></div>)}</div></details>;
}
