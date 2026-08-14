"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { FormEvent, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogFooter } from "@/components/ui/dialog";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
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
  StandardDataDialogFrame,
  StandardDataFact,
} from "@/features/data-platform/standard-data-dialog-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type {
  StandardDataQueryCreate,
  StandardDataRead,
  StandardDataItemRead,
} from "@/types/data-platform";

export type StandardDataManagementFeature = "access" | "storage";

export function StandardDataItemManagement({
  activeFeature,
  item,
  onFeatureChange,
}: {
  activeFeature: StandardDataManagementFeature | null;
  item: StandardDataItemRead;
  onFeatureChange: (feature: StandardDataManagementFeature | null) => void;
}) {
  const storage = activeFeature === "storage";
  return (
    <Dialog
      onOpenChange={(open) => {
        if (!open) onFeatureChange(null);
      }}
      open={Boolean(activeFeature)}
    >
      <StandardDataDialogFrame
        description={
          storage
            ? "查看当前 L2 Canonical Parquet 分区、业务主键、L1 输入身份和覆盖范围。"
            : "按对象和时间范围物化标准数据，并固定本次读取的 StandardDataSnapshot。"
        }
        size="wide"
        title={`${storage ? "分区与存储" : "查询与接入"} · ${item.name}`}
      >
        {storage ? <PartitionManagement item={item} /> : <MaterializedAccess item={item} />}
      </StandardDataDialogFrame>
    </Dialog>
  );
}

function PartitionManagement({ item }: { item: StandardDataItemRead }) {
  const { client } = useDataPlatformClient();
  const [status, setStatus] = useState<"all" | "fresh" | "stale">("all");
  const query = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listStandardDataPartitions(item.code, status, signal),
    queryKey: dataPlatformQueryKeys.standardData.partitions(item.code, status),
  });
  const data = query.data;
  const strategy = item.storage_strategy;

  return (
    <div className="flex flex-col gap-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StandardDataFact label="当前分区">{data ? `${data.total} 个` : "加载中"}</StandardDataFact>
        <StandardDataFact label="可复用">{data ? `${data.fresh_count} 个` : "加载中"}</StandardDataFact>
        <StandardDataFact label="待更新">{data ? `${data.stale_count} 个` : "加载中"}</StandardDataFact>
        <StandardDataFact label="标准数据量">
          {data ? `${data.row_count.toLocaleString()} 行` : "加载中"}
        </StandardDataFact>
      </div>

      <Alert>
        <AlertTitle>主键与固定自然分区</AlertTitle>
        <AlertDescription>
          业务主键：{item.primary_key.join(" + ")}。逻辑分区：
          {strategy?.logical_partition_rule ?? "未配置"}；物理分区：
          {strategy?.physical_partition_rule ?? "未配置"}。查询按完整原子分区和输入 hash 精确复用。
        </AlertDescription>
      </Alert>

      <Select onValueChange={(value) => setStatus(value as typeof status)} value={status}>
        <SelectTrigger aria-label="筛选物化分区状态" className="w-full sm:w-44">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            <SelectItem value="all">全部分区</SelectItem>
            <SelectItem value="fresh">可复用分区</SelectItem>
            <SelectItem value="stale">待更新分区</SelectItem>
          </SelectGroup>
        </SelectContent>
      </Select>

      {query.isPending ? <LoadingState>正在读取物化分区…</LoadingState> : null}
      {query.isError ? (
        <DataPlatformErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : null}
      {data?.entries.length === 0 ? (
        <DataPlatformEmptyState title="尚无物化分区">
          首次按对象查询后，系统才会依次物化缺失的 L1 与 L2 分区。
        </DataPlatformEmptyState>
      ) : null}
      {data?.entries.length ? (
        <div className="overflow-x-auto rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>对象与分区</TableHead>
                <TableHead>覆盖范围</TableHead>
                <TableHead>内容身份</TableHead>
                <TableHead>L1 输入</TableHead>
                <TableHead>状态</TableHead>
                <TableHead>数据量</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.entries.map((entry) => (
                <TableRow key={entry.partition_id}>
                  <TableCell>
                    <p className="font-medium">
                      {entry.scope_identity === "__global__" ? "整项数据" : entry.scope_identity}
                    </p>
                    <p className="font-mono text-xs text-muted-foreground">{entry.partition_key}</p>
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-xs">
                    <p>{formatDataPlatformDateTime(entry.range_start)}</p>
                    <p className="text-muted-foreground">
                      至 {formatDataPlatformDateTime(entry.range_end)}
                    </p>
                  </TableCell>
                  <TableCell className="max-w-52 break-all font-mono text-xs">
                    <p>{entry.object_hash ?? "完整空分区"}</p>
                    <p className="text-muted-foreground">输入 {entry.input_hash}</p>
                  </TableCell>
                  <TableCell>{entry.source_partition_ids.length} 个来源分区</TableCell>
                  <TableCell>
                    <Badge variant={new Date(entry.fresh_until) > new Date() ? "secondary" : "outline"}>
                      {new Date(entry.fresh_until) > new Date() ? "可复用" : "待更新"}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    {entry.row_count.toLocaleString()} 行 / {entry.byte_size.toLocaleString()} B
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : null}
    </div>
  );
}

function MaterializedAccess({ item }: { item: StandardDataItemRead }) {
  const { client } = useDataPlatformClient();
  const [objectIds, setObjectIds] = useState("");
  const [start, setStart] = useState("2026-01-01T00:00:00+08:00");
  const [end, setEnd] = useState("2026-02-01T00:00:00+08:00");
  const [refresh, setRefresh] = useState<StandardDataQueryCreate["refresh"]>(
    "if_missing_or_stale",
  );
  const [result, setResult] = useState<StandardDataRead | null>(null);
  const mutation = useMutation({
    mutationFn: (payload: StandardDataQueryCreate) => client!.readStandardData(item.code, payload),
    onSuccess: setResult,
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    mutation.mutate({
      end,
      filters: [],
      limit: 5_000,
      object_ids: objectIds
        .split(/[\s,，]+/)
        .map((value) => value.trim())
        .filter(Boolean),
      refresh,
      start,
    });
  }

  return (
    <div className="flex flex-col gap-5">
      <Alert>
        <AlertTitle>L2 → L1 单向按需物化</AlertTitle>
        <AlertDescription>
          L2 先检查固定分区；已有标准数据可直接读取。缺失或待更新时先复用已提交的 L1 来源副本
          Parquet，只有 L1 仍缺失时才访问
          {item.sources.map((source) => source.package_name).join("、")}。固定来源一旦禁用，新的拉取会明确报错，系统不会回退到其他来源。
        </AlertDescription>
      </Alert>
      <form className="flex flex-col gap-5" onSubmit={submit}>
        <FieldGroup className="grid gap-4 md:grid-cols-2">
          <Field>
            <FieldLabel htmlFor="standard-data-start">范围开始</FieldLabel>
            <Input id="standard-data-start" onChange={(event) => setStart(event.target.value)} value={start} />
          </Field>
          <Field>
            <FieldLabel htmlFor="standard-data-end">范围结束（不含）</FieldLabel>
            <Input id="standard-data-end" onChange={(event) => setEnd(event.target.value)} value={end} />
          </Field>
          <Field>
            <FieldLabel htmlFor="standard-data-objects">数据对象</FieldLabel>
            <Input
              id="standard-data-objects"
              onChange={(event) => setObjectIds(event.target.value)}
              placeholder="000001.SZ，多个对象用逗号分隔"
              value={objectIds}
            />
            <FieldDescription>
              {item.update_policy.requires_object_ids ? "该数据项必须指定对象。" : "留空表示整项数据。"}
            </FieldDescription>
          </Field>
          <Field>
            <FieldLabel htmlFor="standard-data-refresh">物化方式</FieldLabel>
            <Select onValueChange={(value) => setRefresh(value as typeof refresh)} value={refresh}>
              <SelectTrigger id="standard-data-refresh"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="if_missing_or_stale">复用可用分区，仅补缺失或过期</SelectItem>
                  <SelectItem value="stored_only">只读已物化分区</SelectItem>
                  <SelectItem value="rematerialize">重新物化请求分区</SelectItem>
                </SelectGroup>
              </SelectContent>
            </Select>
          </Field>
        </FieldGroup>
        <DialogFooter>
          <Button disabled={mutation.isPending || !client} type="submit">
            {mutation.isPending ? "正在物化" : "物化并固定本次读取"}
          </Button>
        </DialogFooter>
      </form>
      {mutation.isError ? <DataPlatformErrorState error={mutation.error} /> : null}
      {result ? <MaterializedPreview result={result} /> : null}
    </div>
  );
}

function MaterializedPreview({ result }: { result: StandardDataRead }) {
  const columns = result.rows.length ? Object.keys(result.rows[0] ?? {}) : [];
  const emptyState = standardDataEmptyState(result);
  return (
    <div className="flex flex-col gap-3">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StandardDataFact label="物化结果">{materializationLabel(result.materialization_status)}</StandardDataFact>
        <StandardDataFact label="本次读取快照"><span className="break-all font-mono text-xs">{result.snapshot_hash}</span></StandardDataFact>
        <StandardDataFact label="引用分区">{result.partition_ids.length} 个</StandardDataFact>
        <StandardDataFact label="分区 → 时间范围 → 筛选">
          {result.partition_row_count.toLocaleString()} → {result.range_row_count.toLocaleString()} → {result.matched_row_count.toLocaleString()} 行
        </StandardDataFact>
      </div>
      {result.rows.length ? (
        <div className="overflow-x-auto rounded-lg border">
          <Table>
            <TableHeader><TableRow>{columns.map((column) => <TableHead key={column}>{column}</TableHead>)}</TableRow></TableHeader>
            <TableBody>
              {result.rows.map((row, index) => (
                <TableRow key={`${result.snapshot_id}-${index}`}>
                  {columns.map((column) => <TableCell key={column}>{formatStandardDataPreviewValue(row[column])}</TableCell>)}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : (
        <DataPlatformEmptyState title={emptyState.title}>{emptyState.description}</DataPlatformEmptyState>
      )}
    </div>
  );
}

function materializationLabel(status: StandardDataRead["materialization_status"]) {
  if (status === "reused") return "全部复用已有分区";
  if (status === "partial_materialized") return "复用并新建所需分区";
  return "已新建所需分区";
}

function standardDataEmptyState(result: StandardDataRead) {
  if (result.empty_reason === "materialized_partitions_empty") {
    return {
      title: "已完成物化，但分区内没有标准数据",
      description:
        "外部请求与标准化流程已完成，但本次引用的 L2 分区没有数据。系统已记录短期空分区证据；请核对数据对象、日期范围及来源接口覆盖。",
    };
  }
  if (result.empty_reason === "no_rows_in_range") {
    return {
      title: "分区有数据，但当前时间范围没有匹配记录",
      description: `本次引用分区共有 ${result.partition_row_count.toLocaleString()} 行，但都不在查询时间范围内。请调整开始或结束时间；有效区间类数据会按区间重叠关系自动匹配。`,
    };
  }
  if (result.empty_reason === "filters_excluded_all") {
    return {
      title: "筛选条件排除了全部记录",
      description: `时间范围内原有 ${result.range_row_count.toLocaleString()} 行，但没有记录满足当前筛选条件。请修改或清除筛选条件后重试。`,
    };
  }
  return {
    title: "本次读取没有返回数据",
    description: "请核对数据对象、时间范围和筛选条件后重试。",
  };
}
