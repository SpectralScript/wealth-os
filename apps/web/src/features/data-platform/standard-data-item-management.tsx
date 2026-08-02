"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { FormEvent, useMemo, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { DatePicker } from "@/components/ui/date-picker";
import { Dialog, DialogFooter } from "@/components/ui/dialog";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
  formatDataPlatformDateTime,
  formatStandardDataPreviewValue,
} from "@/features/data-platform/data-platform-presenters";
import {
  StandardDataCodeExample,
  StandardDataDialogFrame,
  StandardDataFact,
} from "@/features/data-platform/standard-data-dialog-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type {
  CachedStandardDataQueryCreate,
  CachedStandardDataRead,
  StandardDataCacheEntryRead,
  StandardDataFieldRead,
  StandardDataFilterCreate,
  StandardDataItemRead,
  StandardDataUpdatePolicyRead,
} from "@/types/data-platform";

type FieldFilterState = {
  booleanValue?: "false" | "true";
  end?: string;
  lower?: string;
  start?: string;
  text?: string;
  upper?: string;
  values?: string[];
};

type CacheReadForm = {
  end: string;
  fieldFilters: Record<string, FieldFilterState>;
  limit: number;
  objectIds: string;
  refresh: "cache_only" | "force" | "if_stale";
  start: string;
};

export type StandardDataManagementFeature = "access" | "cache";

export function StandardDataItemManagement({
  activeFeature,
  item,
  onFeatureChange,
}: {
  activeFeature: StandardDataManagementFeature | null;
  item: StandardDataItemRead;
  onFeatureChange: (feature: StandardDataManagementFeature | null) => void;
}) {
  const copy =
    activeFeature === "cache"
      ? {
          description: "查看每个缓存对象的覆盖范围和有效期，并按需重新获取或清理。",
          title: "缓存管理",
        }
      : {
          description: "按对象和时间范围读取标准数据，并查看内部、FastAPI 与 Python 策略调用方式。",
          title: "查询与接入",
        };
  return (
    <Dialog
      onOpenChange={(open) => {
        if (!open) onFeatureChange(null);
      }}
      open={Boolean(activeFeature)}
    >
      <StandardDataDialogFrame
        description={copy.description}
        size="wide"
        title={`${copy.title} · ${item.name}`}
      >
        {activeFeature === "cache" ? (
          <CacheManagement
            itemCode={item.code}
            itemName={item.name}
            updatePolicy={item.update_policy}
          />
        ) : (
          <AssetAccess item={item} />
        )}
      </StandardDataDialogFrame>
    </Dialog>
  );
}

function CacheManagement({
  itemCode,
  itemName,
  updatePolicy,
}: {
  itemCode: string;
  itemName: string;
  updatePolicy: StandardDataUpdatePolicyRead;
}) {
  const { client } = useDataPlatformClient();
  const { notify } = useNotifications();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<"all" | "expired" | "fresh">("all");
  const [refreshOpen, setRefreshOpen] = useState(false);
  const [deleteEntry, setDeleteEntry] = useState<StandardDataCacheEntryRead | null>(null);
  const cacheQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listStandardDataCache(itemCode, status, signal),
    queryKey: dataPlatformQueryKeys.standardData.cache(itemCode, status),
  });
  const invalidateCache = () =>
    queryClient.invalidateQueries({
      queryKey: dataPlatformQueryKeys.standardData.detail(itemCode),
    });
  const refresh = useMutation({
    mutationFn: (cacheId: string) => client!.refreshStandardDataCache(itemCode, cacheId),
    onSuccess: (result) => {
      void invalidateCache();
      notify({
        message: `已重新获取 ${result.row_count} 行，缓存有效至 ${formatDataPlatformDateTime(result.fresh_until)}。`,
        variant: "success",
      });
    },
  });
  const remove = useMutation({
    mutationFn: (cacheId: string) => client!.deleteStandardDataCache(itemCode, cacheId),
    onSuccess: () => {
      void invalidateCache();
      setDeleteEntry(null);
      notify({ message: "缓存已删除；下次查询需要时会重新获取。", variant: "success" });
    },
  });
  const clearExpired = useMutation({
    mutationFn: () => client!.deleteExpiredStandardDataCache(itemCode),
    onSuccess: (result) => {
      void invalidateCache();
      notify({
        message: result.deleted_count
          ? `已清理 ${result.deleted_count} 条过期缓存。`
          : "当前没有需要清理的过期缓存。",
        variant: "success",
      });
    },
  });
  const data = cacheQuery.data;

  return (
    <div className="flex flex-col gap-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StandardDataFact label="缓存记录">{data ? `${data.total} 条` : "加载中"}</StandardDataFact>
        <StandardDataFact label="有效缓存">{data ? `${data.fresh_count} 条` : "加载中"}</StandardDataFact>
        <StandardDataFact label="已过期">{data ? `${data.expired_count} 条` : "加载中"}</StandardDataFact>
        <StandardDataFact label="缓存数据量">
          {data ? `${data.row_count.toLocaleString()} 行` : "加载中"}
        </StandardDataFact>
      </div>

      <Alert>
        <AlertTitle>
          {cacheScopeLabel(updatePolicy.cache_scope)}级缓存 · {updatePolicy.cadence}
        </AlertTitle>
        <AlertDescription className="flex flex-col items-start gap-2">
          <span>{updatePolicy.description}</span>
          <UpdateModeHelp />
        </AlertDescription>
      </Alert>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <Select onValueChange={(value) => setStatus(value as typeof status)} value={status}>
          <SelectTrigger aria-label="筛选缓存状态" className="w-full sm:w-40">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">全部缓存</SelectItem>
            <SelectItem value="fresh">有效缓存</SelectItem>
            <SelectItem value="expired">已过期</SelectItem>
          </SelectContent>
        </Select>
        <div className="flex flex-wrap gap-2">
          <Button
            disabled={clearExpired.isPending || !data?.expired_count}
            onClick={() => clearExpired.mutate()}
            type="button"
            variant="outline"
          >
            {clearExpired.isPending ? "正在清理" : "清理过期缓存"}
          </Button>
          <Button onClick={() => setRefreshOpen(true)} type="button">
            获取指定数据
          </Button>
        </div>
      </div>

      {cacheQuery.isPending ? <LoadingState>正在读取缓存情况…</LoadingState> : null}
      {cacheQuery.isError ? (
        <DataPlatformErrorState
          error={cacheQuery.error}
          onRetry={() => void cacheQuery.refetch()}
        />
      ) : null}
      {refresh.isError ? <DataPlatformErrorState error={refresh.error} /> : null}
      {remove.isError ? <DataPlatformErrorState error={remove.error} /> : null}
      {clearExpired.isError ? <DataPlatformErrorState error={clearExpired.error} /> : null}

      {data && data.entries.length === 0 ? (
        <DataPlatformEmptyState
          action={
            <Button onClick={() => setRefreshOpen(true)} size="sm" type="button">
              获取指定数据
            </Button>
          }
          title={data.total ? "没有符合筛选条件的缓存" : "尚无缓存"}
        >
          {data.total
            ? "请选择其他缓存状态。"
            : "标准数据不会预先全量拉取；首次按对象查询后，缓存会显示在这里。"}
        </DataPlatformEmptyState>
      ) : null}

      {data?.entries.length ? (
        <div className="overflow-x-auto rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>缓存对象</TableHead>
                <TableHead>覆盖范围</TableHead>
                <TableHead>状态与有效期</TableHead>
                <TableHead>来源</TableHead>
                <TableHead>数据量</TableHead>
                <TableHead className="text-right">操作</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.entries.map((entry) => (
                <TableRow key={entry.cache_id}>
                  <TableCell>
                    <p className="font-medium">
                      {entry.scope_identity === "__global__" ? "整项数据" : entry.scope_identity}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {cacheScopeLabel(entry.scope_kind as StandardDataUpdatePolicyRead["cache_scope"])}
                    </p>
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-xs">
                    <p>{formatDataPlatformDateTime(entry.range_start)}</p>
                    <p className="text-muted-foreground">至 {formatDataPlatformDateTime(entry.range_end)}</p>
                  </TableCell>
                  <TableCell>
                    <Badge variant={entry.is_fresh ? "secondary" : "outline"}>
                      {entry.is_fresh ? "有效" : "已过期"}
                    </Badge>
                    <p className="mt-1 whitespace-nowrap text-xs text-muted-foreground">
                      {entry.is_fresh ? "有效至" : "过期于"} {formatDataPlatformDateTime(entry.fresh_until)}
                    </p>
                  </TableCell>
                  <TableCell>
                    <p>{entry.connector_code}</p>
                    <p className="max-w-48 truncate font-mono text-xs text-muted-foreground">
                      {entry.api_names.join(", ")}
                    </p>
                  </TableCell>
                  <TableCell>{entry.row_count.toLocaleString()} 行</TableCell>
                  <TableCell>
                    <div className="flex justify-end gap-2">
                      <Button
                        disabled={refresh.isPending}
                        onClick={() => refresh.mutate(entry.cache_id)}
                        size="sm"
                        type="button"
                        variant="outline"
                      >
                        重新获取
                      </Button>
                      <Button
                        disabled={remove.isPending}
                        onClick={() => setDeleteEntry(entry)}
                        size="sm"
                        type="button"
                        variant="ghost"
                      >
                        删除
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : null}

      <CacheRefreshDialog
        itemCode={itemCode}
        itemName={itemName}
        onCompleted={() => void invalidateCache()}
        onOpenChange={setRefreshOpen}
        open={refreshOpen}
        updatePolicy={updatePolicy}
      />
      <DeleteCacheDialog
        entry={deleteEntry}
        isPending={remove.isPending}
        onConfirm={(cacheId) => remove.mutate(cacheId)}
        onOpenChange={(open) => {
          if (!open) setDeleteEntry(null);
        }}
      />
    </div>
  );
}

function CacheRefreshDialog({
  itemCode,
  itemName,
  onCompleted,
  onOpenChange,
  open,
  updatePolicy,
}: DialogProps & {
  itemCode: string;
  itemName: string;
  onCompleted: () => void;
  updatePolicy: StandardDataUpdatePolicyRead;
}) {
  const { client } = useDataPlatformClient();
  const { notify } = useNotifications();
  const defaults = useMemo(() => defaultTimeRange(), []);
  const [start, setStart] = useState(defaults.start);
  const [end, setEnd] = useState(defaults.end);
  const [objectIds, setObjectIds] = useState("");
  const mutation = useMutation({
    mutationFn: (payload: CachedStandardDataQueryCreate) => client!.readStandardData(itemCode, payload),
    onSuccess: (result) => {
      onCompleted();
      onOpenChange(false);
      notify({
        message: `已获取 ${result.row_count} 行，有效至 ${formatDataPlatformDateTime(result.fresh_until)}。`,
        variant: "success",
      });
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    mutation.mutate({
      end: new Date(end).toISOString(),
      limit: 20_000,
      object_ids: splitObjectIds(objectIds),
      refresh: "force",
      start: new Date(start).toISOString(),
    });
  }
  return (
    <Dialog onOpenChange={onOpenChange} open={open}>
      <StandardDataDialogFrame
        description="只获取指定对象和时间范围，不会默认扫描或拉取全市场。"
        size="compact"
        title={`获取指定数据 · ${itemName}`}
      >
        <form className="flex flex-col gap-5" onSubmit={submit}>
          <div className="grid gap-4 sm:grid-cols-2">
            <DateTimeField id="cache-refresh-start" label="范围开始" onChange={setStart} value={start} />
            <DateTimeField id="cache-refresh-end" label="范围结束（不含）" onChange={setEnd} value={end} />
          </div>
          {updatePolicy.requires_object_ids ? (
            <TextField
              description={`多个${objectCodeLabel(updatePolicy)}用逗号分隔，例如 ${objectExample(updatePolicy.object_id_parameter)}。`}
              id="cache-refresh-objects"
              label={objectCodeLabel(updatePolicy)}
              onChange={setObjectIds}
              value={objectIds}
            />
          ) : null}
          {mutation.isError ? <DataPlatformErrorState error={mutation.error} /> : null}
          <DialogFooter className="border-t pt-4">
            <Button onClick={() => onOpenChange(false)} type="button" variant="outline">
              取消
            </Button>
            <Button
              disabled={mutation.isPending || (updatePolicy.requires_object_ids && !splitObjectIds(objectIds).length)}
              type="submit"
            >
              {mutation.isPending ? "正在获取" : "获取并写入缓存"}
            </Button>
          </DialogFooter>
        </form>
      </StandardDataDialogFrame>
    </Dialog>
  );
}

function DeleteCacheDialog({
  entry,
  isPending,
  onConfirm,
  onOpenChange,
}: {
  entry: StandardDataCacheEntryRead | null;
  isPending: boolean;
  onConfirm: (cacheId: string) => void;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Dialog onOpenChange={onOpenChange} open={Boolean(entry)}>
      <StandardDataDialogFrame
        description="删除后不会影响标准数据定义；后续查询需要时会重新从外部数据源获取。"
        size="compact"
        title="确认删除缓存"
      >
        {entry ? (
          <div className="flex flex-col gap-5">
            <div className="grid gap-3 sm:grid-cols-2">
              <StandardDataFact label="缓存对象">
                {entry.scope_identity === "__global__" ? "整项数据" : entry.scope_identity}
              </StandardDataFact>
              <StandardDataFact label="数据量">{entry.row_count.toLocaleString()} 行</StandardDataFact>
            </div>
            <DialogFooter className="border-t pt-4">
              <Button onClick={() => onOpenChange(false)} type="button" variant="outline">
                取消
              </Button>
              <Button disabled={isPending} onClick={() => onConfirm(entry.cache_id)} type="button">
                {isPending ? "正在删除" : "确认删除"}
              </Button>
            </DialogFooter>
          </div>
        ) : null}
      </StandardDataDialogFrame>
    </Dialog>
  );
}

function AssetAccess({ item }: { item: StandardDataItemRead }) {
  const itemCode = item.code;
  const updatePolicy = item.update_policy;
  const { client } = useDataPlatformClient();
  const { notify } = useNotifications();
  const queryClient = useQueryClient();
  const [form, setForm] = useState<CacheReadForm>(() => ({
    ...createCacheReadForm(),
    objectIds: updatePolicy.requires_object_ids
      ? objectExample(updatePolicy.object_id_parameter)
      : "",
  }));
  const [filterToAdd, setFilterToAdd] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [result, setResult] = useState<CachedStandardDataRead | null>(null);
  const [examplesOpen, setExamplesOpen] = useState(false);
  const mutation = useMutation({
    mutationFn: (payload: CachedStandardDataQueryCreate) => client!.readStandardData(itemCode, payload),
    onSuccess: (value) => {
      setResult(value);
      void queryClient.invalidateQueries({
        queryKey: dataPlatformQueryKeys.standardData.detail(itemCode),
      });
      notify({
        message:
          value.cache_status === "hit"
            ? `已从有效缓存返回 ${value.row_count} 行。`
            : `数据已获取并返回 ${value.row_count} 行。`,
        variant: "success",
      });
    },
  });
  const examples = useMemo(() => buildCacheReadExamples(item, form), [form, item]);
  function runPreview() {
    try {
      setFormError(null);
      mutation.mutate(buildCacheReadPayload(form, item));
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "查询条件无效。");
    }
  }
  async function copyExample(value: string, label: string) {
    await navigator.clipboard.writeText(value);
    notify({ message: `${label} 示例已复制。`, variant: "success" });
  }
  const scopeLabel = cacheScopeLabel(updatePolicy.cache_scope);
  return (
    <div className="flex flex-col gap-5">
      <Alert>
        <AlertTitle>{scopeLabel}级缓存 · {updatePolicy.cadence}</AlertTitle>
        <AlertDescription>
          {updatePolicy.description} “仅使用缓存”不会访问外部 API；“强制更新”会忽略当前缓存。
        </AlertDescription>
      </Alert>
      {formError ? (
        <Alert variant="destructive">
          <AlertTitle>查询条件有误</AlertTitle>
          <AlertDescription>{formError}</AlertDescription>
        </Alert>
      ) : null}
      {mutation.isError ? <DataPlatformErrorState error={mutation.error} /> : null}
      <FieldGroup>
        {updatePolicy.requires_object_ids ? (
          <ObjectIdsField
            item={item}
            onChange={(objectIds) => setForm((current) => ({ ...current, objectIds }))}
            value={form.objectIds}
          />
        ) : null}
        <div className="grid gap-4 md:grid-cols-2">
          <DateField
            id="standard-cache-start"
            label="开始日期（含）"
            onChange={(start) => setForm((current) => ({ ...current, start }))}
            value={form.start}
          />
          <DateField
            id="standard-cache-end"
            label="结束日期（不含）"
            onChange={(end) => setForm((current) => ({ ...current, end }))}
            value={form.end}
          />
        </div>
        <StandardDataFilterBuilder
          filterToAdd={filterToAdd}
          filters={form.fieldFilters}
          item={item}
          onAdd={(fieldName) => {
            const field = item.fields.find((candidate) => candidate.name === fieldName);
            if (!field) return;
            setForm((current) => ({
              ...current,
              fieldFilters: {
                ...current.fieldFilters,
                [fieldName]: createFieldFilterState(field),
              },
            }));
            setFilterToAdd("");
          }}
          onChange={(fieldName, state) =>
            setForm((current) => ({
              ...current,
              fieldFilters: { ...current.fieldFilters, [fieldName]: state },
            }))
          }
          onFilterToAddChange={setFilterToAdd}
          onRemove={(fieldName) =>
            setForm((current) => {
              const fieldFilters = { ...current.fieldFilters };
              delete fieldFilters[fieldName];
              return { ...current, fieldFilters };
            })
          }
        />
        <div className="grid gap-4 md:grid-cols-2">
          <SelectField
            id="standard-cache-refresh"
            label="缓存使用方式"
            onChange={(refresh) => setForm((current) => ({ ...current, refresh: refresh as CacheReadForm["refresh"] }))}
            options={[
              ["if_stale", "优先使用有效缓存"],
              ["cache_only", "仅使用缓存"],
              ["force", "强制更新缓存"],
            ]}
            value={form.refresh}
          />
          <NumberField
            id="standard-cache-limit"
            label="最多返回行数"
            min={1}
            onChange={(limit) => setForm((current) => ({ ...current, limit: Math.min(20_000, limit) }))}
            value={form.limit}
          />
        </div>
        <div className="flex flex-wrap justify-end gap-2 border-t pt-4">
          <Button onClick={() => setExamplesOpen(true)} type="button" variant="outline">
            查看接入示例
          </Button>
          <Button disabled={mutation.isPending} onClick={runPreview} type="button">
            {mutation.isPending ? "正在读取" : form.refresh === "force" ? "更新并预览" : "读取标准数据"}
          </Button>
        </div>
      </FieldGroup>
      {result ? (
        <div className="rounded-lg border">
          <div className="border-b p-4">
            <p className="font-medium">预览结果</p>
            <p className="text-sm text-muted-foreground">
              {cacheStatusLabel(result.cache_status)} · {result.row_count} 行 · 缓存有效至 {formatDataPlatformDateTime(result.fresh_until)}
            </p>
          </div>
          <CachedPreviewTable result={result} />
        </div>
      ) : (
        <DataPlatformEmptyState title="尚未读取">
          填写对象、日期范围和可选字段筛选后，可在这里预览标准数据及缓存状态。
        </DataPlatformEmptyState>
      )}
      <ExamplesDialog
        examples={examples}
        onCopy={copyExample}
        onOpenChange={setExamplesOpen}
        open={examplesOpen}
      />
    </div>
  );
}

function UpdateModeHelp() {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button className="h-auto p-0 text-xs" type="button" variant="link">
          了解缓存更新与过期方式
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-[min(24rem,calc(100vw-2rem))]">
        <div className="flex flex-col gap-3 text-sm">
          <div>
            <p className="font-medium">什么时候获取数据</p>
            <p className="mt-1 text-muted-foreground">
              标准数据默认在调用时检查缓存。缓存缺失或过期才访问外部数据源；有效期内直接从数据库返回。
            </p>
          </div>
          <div>
            <p className="font-medium">怎样判断过期</p>
            <p className="mt-1 text-muted-foreground">
              固定时长适合连续变化的数据；每日、每周或每月截止点适合按交易日或披露周期更新的数据。
            </p>
          </div>
        </div>
      </PopoverContent>
    </Popover>
  );
}

function ExamplesDialog({
  examples,
  onCopy,
  onOpenChange,
  open,
}: DialogProps & {
  examples: { api: string; internal: string; strategy: string };
  onCopy: (value: string, label: string) => Promise<void>;
}) {
  return (
    <Dialog onOpenChange={onOpenChange} open={open}>
      <StandardDataDialogFrame
        description="三种方式共用内部标准数据能力；示例使用当前填写的对象、范围和缓存策略。"
        size="wide"
        title="标准数据接入示例"
      >
        <div className="grid gap-4 xl:grid-cols-3">
          <StandardDataCodeExample code={examples.internal} label="WealthQuant 内部调用" onCopy={() => onCopy(examples.internal, "内部调用")} />
          <StandardDataCodeExample code={examples.api} label="FastAPI" onCopy={() => onCopy(examples.api, "FastAPI")} />
          <StandardDataCodeExample code={examples.strategy} label="wealthquant Python 策略" onCopy={() => onCopy(examples.strategy, "Python 策略")} />
        </div>
      </StandardDataDialogFrame>
    </Dialog>
  );
}

function CachedPreviewTable({ result }: { result: CachedStandardDataRead }) {
  const columns = Array.from(new Set(result.rows.flatMap((row) => Object.keys(row))));
  return (
    <div className="max-h-96 overflow-auto">
      {columns.length ? (
        <Table>
          <TableHeader>
            <TableRow>{columns.map((column) => <TableHead key={column}>{column}</TableHead>)}</TableRow>
          </TableHeader>
          <TableBody>
            {result.rows.map((row, index) => (
              <TableRow key={`${result.item_code}:${index}`}>
                {columns.map((column) => (
                  <TableCell key={column}>{formatStandardDataPreviewValue(row[column])}</TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : (
        <p className="p-4 text-sm text-muted-foreground">当前范围没有数据。</p>
      )}
      {result.truncated ? <p className="p-3 text-sm text-amber-700">结果已按预览上限截断。</p> : null}
    </div>
  );
}

function TextField({
  description,
  id,
  label,
  onChange,
  value,
}: {
  description?: string;
  id: string;
  label: string;
  onChange: (value: string) => void;
  value: string;
}) {
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      {description ? <FieldDescription>{description}</FieldDescription> : null}
      <Input id={id} onChange={(event) => onChange(event.target.value)} value={value} />
    </Field>
  );
}

function ObjectIdsField({
  item,
  onChange,
  value,
}: {
  item: StandardDataItemRead;
  onChange: (value: string) => void;
  value: string;
}) {
  const field = standardDataObjectField(item);
  const options = standardDataObjectOptions(item, field);
  const selected = splitObjectIds(value);
  const label = objectCodeLabel(item.update_policy);
  if (!options.length) {
    return (
      <TextField
        description={`可填写一个或多个值，使用英文逗号分隔，单次最多 100 个。${field?.format ? ` 格式：${field.format}。` : ""}例如：${objectExample(item.update_policy.object_id_parameter)}`}
        id="standard-cache-objects"
        label={label}
        onChange={onChange}
        value={value}
      />
    );
  }
  return (
    <Field>
      <FieldLabel htmlFor={`standard-cache-object-${String(options[0]?.value)}`}>
        {label}
      </FieldLabel>
      <FieldDescription>可以选择一项或多项；查询只会获取所选对象。</FieldDescription>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3" role="group">
        {options.map((option) => {
          const optionValue = String(option.value);
          const id = `standard-cache-object-${optionValue}`;
          return (
            <div className="flex min-w-0 items-start gap-2" key={optionValue}>
              <Checkbox
                checked={selected.includes(optionValue)}
                id={id}
                onCheckedChange={(checked) => {
                  const next = checked
                    ? [...selected, optionValue]
                    : selected.filter((candidate) => candidate !== optionValue);
                  onChange(Array.from(new Set(next)).join(","));
                }}
              />
              <FieldLabel className="min-w-0 font-normal" htmlFor={id}>
                <span className="block">{option.label}</span>
                <span className="block break-all font-mono text-xs text-muted-foreground">
                  {optionValue}
                </span>
              </FieldLabel>
            </div>
          );
        })}
      </div>
    </Field>
  );
}

function StandardDataFilterBuilder({
  filterToAdd,
  filters,
  item,
  onAdd,
  onChange,
  onFilterToAddChange,
  onRemove,
}: {
  filterToAdd: string;
  filters: Record<string, FieldFilterState>;
  item: StandardDataItemRead;
  onAdd: (fieldName: string) => void;
  onChange: (fieldName: string, state: FieldFilterState) => void;
  onFilterToAddChange: (fieldName: string) => void;
  onRemove: (fieldName: string) => void;
}) {
  const objectField = standardDataObjectField(item)?.name;
  const available = item.fields.filter(
    (field) =>
      field.name !== objectField &&
      field.name !== item.query_time_field &&
      (field.filter_operators?.length ?? 0) > 0 &&
      !(field.name in filters),
  );
  const active = item.fields.filter((field) => field.name in filters);
  return (
    <div className="flex flex-col gap-4 border-t pt-4">
      <div>
        <p className="font-medium">结果字段筛选（可选）</p>
        <p className="mt-1 text-sm text-muted-foreground">
          筛选作用于已经转换完成的标准字段，不会改变外部数据源或缓存内容。日期、数字、布尔值和枚举会使用各自对应的输入方式。
        </p>
      </div>
      {available.length ? (
        <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
          <Field>
            <FieldLabel htmlFor="standard-filter-field">添加筛选字段</FieldLabel>
            <Select onValueChange={onFilterToAddChange} value={filterToAdd}>
              <SelectTrigger id="standard-filter-field">
                <SelectValue placeholder="选择一个标准字段" />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {available.map((field) => (
                    <SelectItem key={field.name} value={field.name}>
                      {field.display_name} · {fieldTypeLabel(field)}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </Field>
          <Button
            disabled={!filterToAdd}
            onClick={() => filterToAdd && onAdd(filterToAdd)}
            type="button"
            variant="outline"
          >
            添加筛选
          </Button>
        </div>
      ) : null}
      {active.length ? (
        <div className="flex flex-col gap-4">
          {active.map((field) => (
            <StandardDataFieldFilter
              field={field}
              key={field.name}
              onChange={(state) => onChange(field.name, state)}
              onRemove={() => onRemove(field.name)}
              state={filters[field.name] ?? createFieldFilterState(field)}
            />
          ))}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">未添加字段筛选，将返回日期范围内的全部标准行。</p>
      )}
    </div>
  );
}

function StandardDataFieldFilter({
  field,
  onChange,
  onRemove,
  state,
}: {
  field: StandardDataFieldRead;
  onChange: (state: FieldFilterState) => void;
  onRemove: () => void;
  state: FieldFilterState;
}) {
  return (
    <Field className="border-t pt-4">
      <div className="flex min-w-0 items-start justify-between gap-3">
        <div className="min-w-0">
          <FieldLabel htmlFor={`standard-filter-${field.name}`}>{field.display_name}</FieldLabel>
          <FieldDescription>
            {field.name} · {fieldTypeDescription(field)}
          </FieldDescription>
        </div>
        <Button
          aria-label={`删除${field.display_name}筛选`}
          onClick={onRemove}
          size="icon"
          type="button"
          variant="ghost"
        >
          <X aria-hidden="true" />
        </Button>
      </div>
      <StandardDataFieldFilterControl field={field} onChange={onChange} state={state} />
    </Field>
  );
}

function StandardDataFieldFilterControl({
  field,
  onChange,
  state,
}: {
  field: StandardDataFieldRead;
  onChange: (state: FieldFilterState) => void;
  state: FieldFilterState;
}) {
  const options = field.allowed_values ?? [];
  if (options.length) {
    const selected = state.values ?? [];
    return (
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3" role="group">
        {options.map((option) => {
          const optionValue = String(option.value);
          const id = `standard-filter-${field.name}-${optionValue}`;
          return (
            <div className="flex min-w-0 items-center gap-2" key={optionValue}>
              <Checkbox
                checked={selected.includes(optionValue)}
                id={id}
                onCheckedChange={(checked) =>
                  onChange({
                    ...state,
                    values: checked
                      ? Array.from(new Set([...selected, optionValue]))
                      : selected.filter((candidate) => candidate !== optionValue),
                  })
                }
              />
              <FieldLabel className="font-normal" htmlFor={id}>
                {option.label} <span className="font-mono text-xs text-muted-foreground">{optionValue}</span>
              </FieldLabel>
            </div>
          );
        })}
      </div>
    );
  }
  if (field.type === "boolean") {
    return (
      <SelectField
        id={`standard-filter-${field.name}`}
        label="取值"
        onChange={(booleanValue) =>
          onChange({ ...state, booleanValue: booleanValue as "false" | "true" })
        }
        options={[
          ["true", "是（true）"],
          ["false", "否（false）"],
        ]}
        value={state.booleanValue ?? "true"}
      />
    );
  }
  if (field.type === "date") {
    return (
      <div className="grid gap-3 sm:grid-cols-2">
        <DateField
          id={`standard-filter-${field.name}-start`}
          label="不早于"
          onChange={(start) => onChange({ ...state, start })}
          value={state.start ?? ""}
        />
        <DateField
          id={`standard-filter-${field.name}-end`}
          label="不晚于"
          onChange={(end) => onChange({ ...state, end })}
          value={state.end ?? ""}
        />
      </div>
    );
  }
  if (field.type === "datetime") {
    return (
      <div className="grid gap-3 sm:grid-cols-2">
        <DateTimeField
          id={`standard-filter-${field.name}-start`}
          label="不早于"
          onChange={(start) => onChange({ ...state, start })}
          value={state.start ?? defaultTimeRange().start}
        />
        <DateTimeField
          id={`standard-filter-${field.name}-end`}
          label="不晚于"
          onChange={(end) => onChange({ ...state, end })}
          value={state.end ?? defaultTimeRange().end}
        />
      </div>
    );
  }
  if (["decimal", "float", "integer"].includes(field.type)) {
    return (
      <div className="grid gap-3 sm:grid-cols-2">
        <NumberTextField
          id={`standard-filter-${field.name}-lower`}
          label="最小值"
          onChange={(lower) => onChange({ ...state, lower })}
          value={state.lower ?? ""}
        />
        <NumberTextField
          id={`standard-filter-${field.name}-upper`}
          label="最大值"
          onChange={(upper) => onChange({ ...state, upper })}
          value={state.upper ?? ""}
        />
      </div>
    );
  }
  return (
    <TextField
      description={`按包含关系筛选，不区分大小写。${field.format ? ` 格式：${field.format}。` : ""}`}
      id={`standard-filter-${field.name}`}
      label="包含文本"
      onChange={(text) => onChange({ ...state, text })}
      value={state.text ?? ""}
    />
  );
}

function DateTimeField({
  id,
  label,
  onChange,
  value,
}: {
  id: string;
  label: string;
  onChange: (value: string) => void;
  value: string;
}) {
  const date = value.slice(0, 10);
  const time = value.slice(11, 16) || "00:00";
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <FieldDescription>RFC3339 日期时间；提交时会包含当前时区。</FieldDescription>
      <div className="grid grid-cols-[minmax(0,1fr)_7rem] gap-2">
        <DatePicker aria-label={`${label}日期`} id={id} onChange={(nextDate) => onChange(`${nextDate}T${time}`)} value={date} />
        <Input aria-label={`${label}时间`} onChange={(event) => onChange(`${date}T${event.target.value}`)} type="time" value={time} />
      </div>
    </Field>
  );
}

function DateField({
  id,
  label,
  onChange,
  value,
}: {
  id: string;
  label: string;
  onChange: (value: string) => void;
  value: string;
}) {
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <FieldDescription>格式：YYYY-MM-DD。</FieldDescription>
      <DatePicker aria-label={label} id={id} onChange={onChange} value={value.slice(0, 10)} />
    </Field>
  );
}

function NumberTextField({
  id,
  label,
  onChange,
  value,
}: {
  id: string;
  label: string;
  onChange: (value: string) => void;
  value: string;
}) {
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Input
        id={id}
        inputMode="decimal"
        onChange={(event) => onChange(event.target.value)}
        step="any"
        type="number"
        value={value}
      />
    </Field>
  );
}

function NumberField({
  id,
  label,
  min,
  onChange,
  value,
}: {
  id: string;
  label: string;
  min: number;
  onChange: (value: number) => void;
  value: number;
}) {
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Input id={id} min={min} onChange={(event) => onChange(Number(event.target.value))} type="number" value={value} />
    </Field>
  );
}

function SelectField({
  id,
  label,
  onChange,
  options,
  value,
}: {
  id: string;
  label: string;
  onChange: (value: string) => void;
  options: [string, string][];
  value: string;
}) {
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Select onValueChange={onChange} value={value}>
        <SelectTrigger id={id}><SelectValue /></SelectTrigger>
        <SelectContent>
          <SelectGroup>
            {options.map(([option, labelValue]) => <SelectItem key={option} value={option}>{labelValue}</SelectItem>)}
          </SelectGroup>
        </SelectContent>
      </Select>
    </Field>
  );
}

function buildCacheReadPayload(
  form: CacheReadForm,
  item: StandardDataItemRead,
): CachedStandardDataQueryCreate {
  const updatePolicy = item.update_policy;
  const objectIds = splitObjectIds(form.objectIds);
  if (updatePolicy.requires_object_ids && !objectIds.length) {
    throw new Error(`请填写${objectCodeLabel(updatePolicy)}。`);
  }
  const start = localDateStart(form.start);
  const end = localDateStart(form.end);
  if (!Number.isFinite(start.getTime()) || !Number.isFinite(end.getTime()) || start >= end) {
    throw new Error("范围开始必须早于范围结束。");
  }
  return {
    end: end.toISOString(),
    filters: buildFieldFilters(item, form.fieldFilters),
    limit: Math.min(20_000, Math.max(1, form.limit)),
    object_ids: objectIds,
    refresh: form.refresh,
    start: start.toISOString(),
  };
}

function buildCacheReadExamples(item: StandardDataItemRead, form: CacheReadForm) {
  const itemCode = item.code;
  const objectIds = splitObjectIds(form.objectIds);
  const filters = buildFieldFilters(item, form.fieldFilters);
  const payload: CachedStandardDataQueryCreate = {
    end: localDateStart(form.end).toISOString(),
    filters,
    limit: form.limit,
    object_ids: objectIds,
    refresh: form.refresh,
    start: localDateStart(form.start).toISOString(),
  };
  const body = JSON.stringify(payload, null, 2);
  const internal = `from datetime import datetime

from app.application.data import StandardDataFilter, StandardDataReadRequest

# standard_data 由应用依赖注入提供，不经过 HTTP。
result = standard_data.read(
    ${JSON.stringify(itemCode)},
    StandardDataReadRequest(
        object_ids=(${objectIds.map((value) => JSON.stringify(value)).join(", ")}${objectIds.length === 1 ? "," : ""}),
        start=datetime.fromisoformat(${JSON.stringify(payload.start)}),
        end=datetime.fromisoformat(${JSON.stringify(payload.end)}),
        refresh=${JSON.stringify(payload.refresh)},
        limit=${payload.limit},
        filters=${pythonFilterTuple(filters, "        ")},
    ),
)
print(result.cache_status, result.fresh_until, result.rows)`;
  const strategy = `from wealthquant import StandardDataFilter, standard_data

rows = standard_data.read(
    ${JSON.stringify(itemCode)},
    object_ids=(${objectIds.map((value) => JSON.stringify(value)).join(", ")}${objectIds.length === 1 ? "," : ""}),
    count=${payload.limit},
    filters=${pythonFilterTuple(filters, "    ")},
)
print(rows)`;
  return {
    api: `curl -X POST "$WEALTH_QUANT_API_URL/api/v1/data/standard-items/${itemCode}/read" \\
  -H "Authorization: Bearer $WEALTH_QUANT_ACCESS_TOKEN" \\
  -H "Content-Type: application/json" \\
  --data '${body}'`,
    internal,
    strategy,
  };
}

function createCacheReadForm(): CacheReadForm {
  const range = defaultTimeRange();
  return {
    end: range.end.slice(0, 10),
    fieldFilters: {},
    limit: 500,
    objectIds: "",
    refresh: "if_stale",
    start: range.start.slice(0, 10),
  };
}

function buildFieldFilters(
  item: StandardDataItemRead,
  states: Record<string, FieldFilterState>,
): StandardDataFilterCreate[] {
  return item.fields.reduce<StandardDataFilterCreate[]>((filters, field) => {
    const state = states[field.name];
    if (!state) return filters;
    const allowedValues = field.allowed_values ?? [];
    if (allowedValues.length) {
      const values = (state.values ?? []).map((value) => {
        const option = allowedValues.find((candidate) => String(candidate.value) === value);
        return option?.value ?? value;
      });
      if (values.length) {
        filters.push({
          field: field.name,
          operator: values.length === 1 ? "eq" : "in",
          values,
        });
      }
      return filters;
    }
    if (field.type === "boolean") {
      filters.push({
        field: field.name,
        operator: "eq",
        values: [(state.booleanValue ?? "true") === "true"],
      });
      return filters;
    }
    if (field.type === "date") {
      if (state.start) filters.push({ field: field.name, operator: "gte", values: [state.start] });
      if (state.end) filters.push({ field: field.name, operator: "lte", values: [state.end] });
      return filters;
    }
    if (field.type === "datetime") {
      if (state.start) {
        filters.push({
          field: field.name,
          operator: "gte",
          values: [new Date(state.start).toISOString()],
        });
      }
      if (state.end) {
        filters.push({
          field: field.name,
          operator: "lte",
          values: [new Date(state.end).toISOString()],
        });
      }
      return filters;
    }
    if (["decimal", "float", "integer"].includes(field.type)) {
      if (state.lower !== undefined && state.lower !== "") {
        filters.push({ field: field.name, operator: "gte", values: [Number(state.lower)] });
      }
      if (state.upper !== undefined && state.upper !== "") {
        filters.push({ field: field.name, operator: "lte", values: [Number(state.upper)] });
      }
      return filters;
    }
    if (state.text?.trim()) {
      filters.push({ field: field.name, operator: "contains", values: [state.text.trim()] });
    }
    return filters;
  }, []);
}

function pythonFilterTuple(filters: StandardDataFilterCreate[], indent: string) {
  if (!filters.length) return "()";
  const lines = filters.map(
    (condition) =>
      `${indent}StandardDataFilter(field=${JSON.stringify(condition.field)}, operator=${JSON.stringify(condition.operator)}, values=(${condition.values.map(pythonLiteral).join(", ")}${condition.values.length === 1 ? "," : ""})),`,
  );
  return `(\n${lines.join("\n")}\n${indent.slice(0, Math.max(0, indent.length - 4))})`;
}

function pythonLiteral(value: string | number | boolean) {
  if (typeof value === "boolean") return value ? "True" : "False";
  return typeof value === "string" ? JSON.stringify(value) : String(value);
}

function createFieldFilterState(field: StandardDataFieldRead): FieldFilterState {
  const firstOption = field.allowed_values?.[0];
  if (firstOption) return { values: [String(firstOption.value)] };
  if (field.type === "boolean") return { booleanValue: "true" };
  if (field.type === "datetime") return defaultTimeRange();
  return {};
}

function standardDataObjectField(item: StandardDataItemRead) {
  const parameter = item.update_policy.object_id_parameter;
  const fieldName = parameter === "indicator" ? "tenor" : parameter;
  return item.fields.find((field) => field.name === fieldName) ?? null;
}

function standardDataObjectOptions(
  item: StandardDataItemRead,
  field: StandardDataFieldRead | null,
) {
  if (field?.allowed_values?.length) return field.allowed_values;
  if (item.update_policy.object_id_parameter === "api_name") {
    return Array.from(
      new Map(
        item.sources.map((source) => [
          source.api_name,
          { label: `${source.package_name} · ${source.api_name}`, value: source.api_name },
        ]),
      ).values(),
    );
  }
  return [];
}

function fieldTypeLabel(field: StandardDataFieldRead) {
  const labels = {
    boolean: "布尔值",
    date: "日期",
    datetime: "日期时间",
    decimal: "高精度数值",
    float: "数值",
    integer: "整数",
    string: field.allowed_values?.length ? "枚举" : "文本",
  } as const;
  return labels[field.type];
}

function fieldTypeDescription(field: StandardDataFieldRead) {
  const parts: string[] = [fieldTypeLabel(field)];
  if (field.format) parts.push(field.format);
  if (field.unit) parts.push(`单位：${field.unit}`);
  return parts.join(" · ");
}

function localDateStart(value: string) {
  return new Date(`${value.slice(0, 10)}T00:00:00`);
}

function cacheScopeLabel(scope: StandardDataUpdatePolicyRead["cache_scope"] | undefined) {
  const labels = {
    exchange: "交易所",
    fund: "基金",
    global: "整项数据",
    index: "指数",
    instrument: "证券",
    market: "市场",
    series: "指标",
  } as const;
  return labels[scope ?? "global"];
}

function objectExample(parameter: string | null | undefined) {
  const examples: Record<string, string> = {
    api_name: "macro_china_gdp",
    exchange: "SSE",
    index_code: "000300.SH",
    indicator: "隔夜",
    ts_code: "000001.SZ",
  };
  return examples[parameter ?? ""] ?? "000001.SZ";
}

function objectCodeLabel(updatePolicy: StandardDataUpdatePolicyRead) {
  const parameter = updatePolicy.object_id_parameter;
  if (parameter === "exchange") return "交易所代码";
  if (parameter === "index_code" || updatePolicy.cache_scope === "index") return "指数代码";
  if (parameter === "ts_code") {
    return updatePolicy.cache_scope === "fund" ? "基金代码" : "证券代码";
  }
  if (parameter === "api_name") return "原始 API 名称";
  if (parameter === "indicator") return "利率期限";
  return `${cacheScopeLabel(updatePolicy.cache_scope)}代码或名称`;
}

function cacheStatusLabel(status: CachedStandardDataRead["cache_status"]) {
  if (status === "hit") return "命中有效缓存";
  if (status === "partial_hit") return "部分命中缓存，其余已更新";
  return "已从外部数据源更新缓存";
}

function splitObjectIds(value: string) {
  return value.split(",").map((item) => item.trim()).filter(Boolean);
}

function defaultTimeRange() {
  const end = new Date();
  end.setHours(0, 0, 0, 0);
  end.setDate(end.getDate() + 1);
  const start = new Date(end);
  start.setDate(start.getDate() - 30);
  return { end: toLocalInputValue(end), start: toLocalInputValue(start) };
}

function toLocalInputValue(value: Date) {
  const offset = value.getTimezoneOffset() * 60_000;
  return new Date(value.getTime() - offset).toISOString().slice(0, 16);
}

type DialogProps = { onOpenChange: (open: boolean) => void; open: boolean };
