"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type { RefObject } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import { Dialog } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { DataPlatformEmptyState, DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import { StandardDataDialogFrame, StandardDataFact } from "@/features/data-platform/standard-data-dialog-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { DataPreparationForm } from "@/features/data-platform/data-preparation-form";
import { InputConfigurationWorkbench } from "@/features/data-platform/input-configuration-workbench";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import type { FixedDataPreviewCreate, FixedDataVersionRead, StandardDataItemRead } from "@/types/data-platform";

export type StandardDataManagementFeature = "access" | "storage" | "prepare" | "inputs";

export function StandardDataItemManagement({ activeFeature, item, onFeatureChange, returnFocusRef, initialFactors }: {
  activeFeature: StandardDataManagementFeature | null;
  item: StandardDataItemRead;
  onFeatureChange: (feature: StandardDataManagementFeature | null) => void;
  returnFocusRef: RefObject<HTMLElement | null>;
  initialFactors?: string[];
}) {
  return (
    <Dialog open={Boolean(activeFeature)} onOpenChange={(open) => { if (!open) onFeatureChange(null); }}>
      <StandardDataDialogFrame
        title={`${activeFeature === "inputs" ? "输入配置与版本锁定" : activeFeature === "prepare" ? "数据准备" : activeFeature === "access" ? "查询预览" : "固定数据版本"} · ${item.name}`}
        description={activeFeature === "inputs" ? "选择股票池、特征、标签和数据来源，保存可复用的输入配置。" : activeFeature === "prepare" ? "选择来源、标的和日期范围，由后台生成并保存标准数据版本。" : "选择有权使用的数据版本，查看字段、修订和来源，再按日期及证券查询。"}
        returnFocusRef={returnFocusRef}
        size="wide"
      >
        {activeFeature === "inputs" ? item.code === "cn_a_daily_bars" ? <InputConfigurationWorkbench initialFactors={initialFactors} onPrepare={() => onFeatureChange("prepare")} onBrowse={() => onFeatureChange("storage")} /> : <EmptyState title="该产品尚未接入输入冻结" action={<Button variant="outline" onClick={() => onFeatureChange("storage")}>查看已有固定版本</Button>}>本轮输入配置只接入已授权的 A 股日行情。</EmptyState> : activeFeature === "prepare" ? item.code === "cn_a_daily_bars" ? <DataPreparationForm onBrowse={() => onFeatureChange("storage")} /> : <EmptyState title="该产品尚未接入数据准备" action={<Button variant="outline" onClick={() => onFeatureChange("storage")}>查看已有固定版本</Button>}>本轮只支持 A 股日行情的有限归档准备。其他类型需先验收对应公共契约。</EmptyState> : <FixedDataBrowser itemCode={item.code} />}
      </StandardDataDialogFrame>
    </Dialog>
  );
}

function FixedDataBrowser({ itemCode }: { itemCode: string }) {
  const { client, cacheScope } = useDataPlatformClient();
  const [cursors, setCursors] = useState<(string | null)[]>([null]);
  const [selected, setSelected] = useState("");
  const cursor = cursors.at(-1);
  const versions = useQuery({
    queryKey: ["data-platform", "fixed-versions", cacheScope, itemCode, cursor],
    queryFn: ({ signal }) => client!.listFixedDataVersions(itemCode, cursor, signal),
    enabled: Boolean(client), staleTime: 0,
  });
  const referenceId = selected || versions.data?.items[0]?.id;
  const detail = useQuery({
    queryKey: ["data-platform", "fixed-version", cacheScope, referenceId],
    queryFn: ({ signal }) => client!.getFixedDataVersion(referenceId!, signal),
    enabled: Boolean(client && referenceId), staleTime: 0,
  });
  if (versions.isPending) return <LoadingState>正在读取固定版本</LoadingState>;
  if (versions.isError) return <DataPlatformErrorState error={versions.error} onRetry={() => void versions.refetch()} />;
  return (
    <div className="flex min-w-0 flex-col gap-6">
      <section className="flex flex-col gap-3" aria-label="固定版本列表">
        <div className="overflow-x-auto">
          <Table className="min-w-[640px]">
            <TableHeader><TableRow><TableHead>已授权版本</TableHead><TableHead>精确身份</TableHead><TableHead>可见范围</TableHead></TableRow></TableHeader>
            <TableBody>{versions.data.items.map((ref) => (
              <TableRow key={ref.id} data-state={referenceId === ref.id ? "selected" : undefined}>
                <TableCell><Button variant="link" onClick={() => setSelected(ref.id)}>{ref.label}</Button></TableCell>
                <TableCell className="max-w-64 break-all font-mono text-xs">{ref.version_id}</TableCell>
                <TableCell><Badge variant="outline">{ref.shared ? "共享只读" : "仅本人"}</Badge></TableCell>
              </TableRow>
            ))}</TableBody>
          </Table>
        </div>
        {!versions.data.items.length && <DataPlatformEmptyState title="暂无可见固定版本">由管理员登记现有固定版本后可在此浏览；本页不会触发来源采集。</DataPlatformEmptyState>}
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" disabled={cursors.length === 1} onClick={() => { setSelected(""); setCursors(cursors.slice(0, -1)); }}>上一组版本</Button>
          <Button variant="outline" disabled={!versions.data.next_cursor} onClick={() => { setSelected(""); setCursors([...cursors, versions.data.next_cursor]); }}>下一组版本</Button>
          <Button variant="ghost" onClick={() => { setSelected(""); setCursors([null]); void versions.refetch(); }}>刷新版本</Button>
        </div>
      </section>
      {referenceId && detail.isPending && <LoadingState>正在读取版本详情</LoadingState>}
      {referenceId && detail.isError && <DataPlatformErrorState error={detail.error} onRetry={() => void detail.refetch()} />}
      {referenceId && !detail.isError && detail.data && client && <VersionDetail client={client} detail={detail.data} key={`${cacheScope}:${referenceId}`} cacheScope={cacheScope} />}
    </div>
  );
}

function VersionDetail({ client, detail, cacheScope }: { client: DataPlatformClient; detail: FixedDataVersionRead; cacheScope?: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-6">
      <section className="flex flex-col gap-3" aria-label="版本详情">
        <h3 className="text-base font-semibold">版本详情 · {detail.reference.label}</h3>
        <div className="grid gap-3 sm:grid-cols-3">
          <StandardDataFact label="物理记录">{detail.physical_rows} 行（含修订）</StandardDataFact>
          <StandardDataFact label="历史保真度">{detail.history_mode === "complete" ? "完整历史" : "当前重述"}</StandardDataFact>
          <StandardDataFact label="已存分区">{detail.partition_count} 个 · {detail.encoded_bytes.toLocaleString()} 字节</StandardDataFact>
        </div>
        <p className="break-all text-sm text-muted-foreground">业务时间覆盖（左闭右开）：{detail.business_time_start ?? "未声明"} 至 {detail.business_time_end ?? "未声明"}。可知时间字段：{detail.known_at_field || "未声明"}。</p>
        <p className="break-all text-sm">来源：{detail.source_names.join("、") || "未提供采集记录"}。{detail.source_names.includes("synthetic_local_fixture") && "合成样本仅用于契约验收。"}</p>
        <div className="overflow-x-auto">
          <Table className="min-w-[480px]"><TableHeader><TableRow><TableHead>字段</TableHead><TableHead>类型</TableHead><TableHead>单位</TableHead><TableHead>可缺失</TableHead></TableRow></TableHeader>
            <TableBody>{detail.fields.map((field) => <TableRow key={field.name}>
              <TableCell className="font-mono text-xs">{field.name}</TableCell><TableCell>{field.type}</TableCell>
              <TableCell>{field.unit ?? "未声明"}</TableCell><TableCell>{field.nullable ? "是" : "否"}</TableCell>
            </TableRow>)}</TableBody>
          </Table>
        </div>
        <details className="text-sm"><summary className="cursor-pointer">查看谱系与运行环境身份</summary>
          <dl className="mt-3 flex flex-col gap-2 break-all font-mono text-xs">
            <dt>规格身份</dt><dd>{detail.schema_hash}</dd><dt>配方身份</dt><dd>{detail.recipe_hash}</dd>
            <dt>上游版本</dt><dd>{detail.upstream_versions.join("、") || "无上游"}</dd>
            <dt>源码环境</dt><dd>{detail.source_identity}</dd>
          </dl>
        </details>
      </section>
      <VersionPreview client={client} detail={detail} cacheScope={cacheScope} />
    </div>
  );
}

function VersionPreview({ client, detail, cacheScope }: { client: DataPlatformClient; detail: FixedDataVersionRead; cacheScope?: string }) {
  const [start, setStart] = useState(detail.business_time_start?.slice(0, 10) ?? "");
  const [end, setEnd] = useState(detail.business_time_end?.slice(0, 10) ?? "");
  const [symbols, setSymbols] = useState("");
  const [columns, setColumns] = useState(detail.fields.slice(0, 16).map((f) => f.name).join(","));
  const [revision, setRevision] = useState<FixedDataPreviewCreate["revision_view"]>("latest_within_version");
  const [asOf, setAsOf] = useState("");
  const [rangeField, setRangeField] = useState(detail.business_time_fields[0] ?? "");
  const [submitted, setSubmitted] = useState<FixedDataPreviewCreate | null>(null);
  const [cursors, setCursors] = useState<(string | null)[]>([null]);
  const [sequence, setSequence] = useState(0);
  const cursor = cursors.at(-1);
  const query = useQuery({
    queryKey: ["data-platform", "fixed-preview", cacheScope, detail.reference.id, submitted, cursor, sequence],
    queryFn: ({ signal }) => client.previewFixedDataVersion(detail.reference.id, { ...submitted!, cursor }, signal),
    enabled: Boolean(submitted), retry: false, staleTime: 0,
  });
  const prefix = `fixed-${detail.reference.id}`;
  const reset = () => setSubmitted(null);
  const symbolField = detail.fields.find((f) => detail.primary_key.includes(f.name) && f.type === "string")?.name;
  return (
    <section className="flex min-w-0 flex-col gap-4" aria-label="有界查询预览">
      <h3 className="text-base font-semibold">有界查询预览</h3>
      <Alert><AlertTitle>每次读取绑定当前精确版本</AlertTitle><AlertDescription>日期范围左闭右开，最多一年；最多 20 只证券、16 个字段、2,000 行，每页 20 行。缺失显示为“缺失”，未知单位不推断。超限请缩小查询范围。</AlertDescription></Alert>
      <form onSubmit={(event) => {
        event.preventDefault(); setCursors([null]); setSequence((value) => value + 1);
        const selectedSymbols = symbols.split(",").map((s) => s.trim()).filter(Boolean);
        setSubmitted({ range_field: rangeField, range_start: start, range_end: end,
          columns: columns.split(",").map((s) => s.trim()).filter(Boolean), revision_view: revision,
          symbols: selectedSymbols, symbol_field: selectedSymbols.length ? symbolField : null,
          as_of: revision === "point_in_time" ? asOf || null : null, limit: 20 });
      }}>
        <FieldGroup className="grid gap-4 sm:grid-cols-2">
          <Field><FieldLabel htmlFor={`${prefix}-range`}>业务时间字段</FieldLabel>
            <Select value={rangeField} onValueChange={(value) => { reset(); setRangeField(value); }}>
              <SelectTrigger id={`${prefix}-range`}><SelectValue placeholder="选择时间字段" /></SelectTrigger>
              <SelectContent><SelectGroup>{detail.business_time_fields.map((f) => <SelectItem key={f} value={f}>{f}</SelectItem>)}</SelectGroup></SelectContent>
            </Select>
          </Field>
          <Field><FieldLabel htmlFor={`${prefix}-revision`}>修订视图</FieldLabel>
            <Select value={revision} onValueChange={(value) => { reset(); setRevision(value as typeof revision); }}>
              <SelectTrigger id={`${prefix}-revision`}><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup><SelectItem value="latest_within_version">版本内最新修订</SelectItem><SelectItem value="physical_history">全部物理修订</SelectItem><SelectItem value="point_in_time">指定可知时点</SelectItem></SelectGroup></SelectContent>
            </Select>
          </Field>
          <Field><FieldLabel htmlFor={`${prefix}-start`}>开始日期（包含）</FieldLabel><DatePicker id={`${prefix}-start`} aria-label="开始日期（包含）" value={start} onChange={(value) => { reset(); setStart(value); }} /></Field>
          <Field><FieldLabel htmlFor={`${prefix}-end`}>结束日期（不含）</FieldLabel><DatePicker id={`${prefix}-end`} aria-label="结束日期（不含）" value={end} onChange={(value) => { reset(); setEnd(value); }} /></Field>
          <Field><FieldLabel htmlFor={`${prefix}-symbols`}>证券筛选</FieldLabel><Input id={`${prefix}-symbols`} value={symbols} disabled={!symbolField} placeholder="代码之间用英文逗号分隔，留空读取全部" onChange={(event) => { reset(); setSymbols(event.target.value); }} /><FieldDescription>{symbolField ? `使用字段 ${symbolField}` : "版本未提供可用的证券主键字段"}</FieldDescription></Field>
          <Field><FieldLabel htmlFor={`${prefix}-columns`}>预览字段</FieldLabel><Input id={`${prefix}-columns`} value={columns} onChange={(event) => { reset(); setColumns(event.target.value); }} /><FieldDescription>使用版本中的字段名，以英文逗号分隔。</FieldDescription></Field>
          {revision === "point_in_time" && <Field className="sm:col-span-2"><FieldLabel htmlFor={`${prefix}-asof`}>可知时点（含时区）</FieldLabel><Input id={`${prefix}-asof`} value={asOf} placeholder="2026-10-20T08:00:00Z" onChange={(event) => { reset(); setAsOf(event.target.value); }} /><FieldDescription>当前重述版本无法满足完整历史的时点读取，将明确拒绝。</FieldDescription></Field>}
        </FieldGroup>
        <Button className="mt-4" type="submit" disabled={!start || !end || !rangeField || query.isFetching}>查询固定版本</Button>
      </form>
      {submitted && query.isFetching && <LoadingState>正在读取有界查询</LoadingState>}
      {submitted && query.isError && <DataPlatformErrorState error={query.error} onRetry={() => { setCursors([null]); setSequence((v) => v + 1); }} />}
      {submitted && !query.isError && !query.isFetching && query.data && <div className="flex min-w-0 flex-col gap-3" aria-live="polite">
        <p className="text-sm">共 {query.data.total_rows} 行 · 当前 {query.data.total_rows ? query.data.offset + 1 : 0}–{query.data.offset + query.data.rows.length} 行</p>
        {!query.data.rows.length ? <DataPlatformEmptyState title="该范围没有记录">可调整业务日期、证券或可知时点后重新查询。</DataPlatformEmptyState> : <div className="overflow-x-auto"><Table>
          <TableHeader><TableRow>{query.data.columns.map((c) => <TableHead key={c}>{c}</TableHead>)}</TableRow></TableHeader>
          <TableBody>{query.data.rows.map((row, index) => <TableRow key={query.data.offset + index}>{query.data.columns.map((c) => <TableCell className="whitespace-nowrap" key={c}>{row[c] === null ? <span className="text-muted-foreground">缺失</span> : String(row[c])}</TableCell>)}</TableRow>)}</TableBody>
        </Table></div>}
        <div className="flex flex-wrap items-center gap-2"><Button variant="outline" disabled={cursors.length === 1 || query.isFetching} onClick={() => setCursors(cursors.slice(0, -1))}>上一页数据</Button><Button variant="outline" disabled={!query.data.next_cursor || query.isFetching} onClick={() => setCursors([...cursors, query.data.next_cursor])}>下一页数据</Button></div>
        <p className="break-all font-mono text-xs text-muted-foreground">查询身份：{query.data.query_hash}</p>
      </div>}
    </section>
  );
}
