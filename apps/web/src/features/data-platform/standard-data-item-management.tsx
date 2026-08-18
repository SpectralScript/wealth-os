"use client";

import { useQuery } from "@tanstack/react-query";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Dialog } from "@/components/ui/dialog";
import { LoadingState } from "@/components/ui/feedback-state";
import { useNotifications } from "@/components/ui/notification";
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
} from "@/features/data-platform/data-platform-presenters";
import {
  StandardDataCodeExample,
  StandardDataDialogFrame,
  StandardDataFact,
} from "@/features/data-platform/standard-data-dialog-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type { QuantDataSnapshotRead, StandardDataItemRead } from "@/types/data-platform";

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
            ? "只读查看 WealthQuant 权威 L2 Snapshot、不可变 Parquet 分区和冻结的 L1 输入。"
            : "查看 WealthQuant 本地 Python 与 WealthOS API 的统一 Snapshot 接入方式。"
        }
        size="wide"
        title={`${storage ? "Snapshot 与分区" : "查询与接入"} · ${item.name}`}
      >
        <WealthQuantSnapshotManagement item={item} mode={storage ? "storage" : "access"} />
      </StandardDataDialogFrame>
    </Dialog>
  );
}

function WealthQuantSnapshotManagement({
  item,
  mode,
}: {
  item: StandardDataItemRead;
  mode: StandardDataManagementFeature;
}) {
  const { client } = useDataPlatformClient();
  const { notify } = useNotifications();
  const query = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listQuantDataSnapshots(item.code, signal),
    queryKey: dataPlatformQueryKeys.standardData.snapshots(item.code),
  });
  const snapshots = query.data ?? [];
  const latest = snapshots[0] ?? null;

  async function copy(value: string, label: string) {
    await navigator.clipboard.writeText(value);
    notify({ message: `${label} 已复制。`, variant: "success" });
  }

  return (
    <div className="flex flex-col gap-5">
      <Alert>
        <AlertTitle>WealthQuant 是 L1—L4 唯一技术事实源</AlertTitle>
        <AlertDescription>
          WealthOS 只展示目录、权限和运行入口，不再创建或更新自己的 L1/L2 分区。
          Snapshot、manifest、Parquet、质量与 lineage 均来自独立 WealthQuant runtime；读取失败不会回退到旧 writer。
        </AlertDescription>
      </Alert>

      {query.isPending ? <LoadingState>正在读取 WealthQuant Snapshot 目录…</LoadingState> : null}
      {query.isError ? (
        <DataPlatformErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : null}
      {!query.isPending && !query.isError && snapshots.length === 0 ? (
        <DataPlatformEmptyState title="尚无 WealthQuant L2 Snapshot">
          请在本地 Python 中使用 wealth_quant 构建 L1/L2，或提交 quant_data_build 结构化任务；平台不会调用已退役的旧物化链补写数据。
        </DataPlatformEmptyState>
      ) : null}

      {latest ? <SnapshotFacts latest={latest} snapshotCount={snapshots.length} /> : null}
      {mode === "storage" && latest ? (
        <>
          <SnapshotTable snapshots={snapshots} />
          <PartitionTable snapshot={latest} />
        </>
      ) : null}
      {mode === "access" ? <AccessExamples item={item} onCopy={copy} /> : null}
    </div>
  );
}

function SnapshotFacts({
  latest,
  snapshotCount,
}: {
  latest: QuantDataSnapshotRead;
  snapshotCount: number;
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <StandardDataFact label="可见 Snapshot">{snapshotCount} 个</StandardDataFact>
      <StandardDataFact label="最新数据量">{latest.row_count.toLocaleString()} 行</StandardDataFact>
      <StandardDataFact label="最新分区">{latest.partition_count} 个</StandardDataFact>
      <StandardDataFact label="最新状态">
        {qualityLabel(latest.quality_status)} · {dispositionLabel(latest.disposition)}
      </StandardDataFact>
    </div>
  );
}

function SnapshotTable({ snapshots }: { snapshots: QuantDataSnapshotRead[] }) {
  return (
    <section className="flex flex-col gap-3">
      <h3 className="text-sm font-semibold">不可变 Snapshot</h3>
      <div className="overflow-x-auto rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Snapshot</TableHead>
              <TableHead>数据截至</TableHead>
              <TableHead>质量 / 处置</TableHead>
              <TableHead>数据量</TableHead>
              <TableHead>上游 L1</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {snapshots.map((snapshot) => (
              <TableRow key={snapshot.identity.snapshot_id}>
                <TableCell className="max-w-64 break-all font-mono text-xs">
                  <p>{snapshot.identity.snapshot_id}</p>
                  <p className="mt-1 text-muted-foreground">
                    contract v{snapshot.identity.contract_version} · {snapshot.identity.manifest_hash}
                  </p>
                </TableCell>
                <TableCell className="whitespace-nowrap text-xs">
                  {formatDataPlatformDateTime(snapshot.as_of)}
                </TableCell>
                <TableCell>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge variant={snapshot.quality_status === "pass" ? "secondary" : "outline"}>
                      {qualityLabel(snapshot.quality_status)}
                    </Badge>
                    <Badge variant="outline">{dispositionLabel(snapshot.disposition)}</Badge>
                  </div>
                </TableCell>
                <TableCell className="whitespace-nowrap">
                  {snapshot.row_count.toLocaleString()} 行 / {formatBytes(snapshot.byte_count)}
                </TableCell>
                <TableCell>{snapshot.input_snapshot_ids.length} 个 Snapshot</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </section>
  );
}

function PartitionTable({ snapshot }: { snapshot: QuantDataSnapshotRead }) {
  return (
    <section className="flex flex-col gap-3">
      <h3 className="text-sm font-semibold">最新 Snapshot 的不可变分区</h3>
      <div className="overflow-x-auto rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>分区键</TableHead>
              <TableHead>有效时间</TableHead>
              <TableHead>对象身份</TableHead>
              <TableHead>上游输入</TableHead>
              <TableHead>数据量</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {snapshot.partitions.map((partition) => (
              <TableRow key={JSON.stringify(partition.partition_key)}>
                <TableCell className="font-mono text-xs">
                  {Object.entries(partition.partition_key)
                    .map(([key, value]) => `${key}=${value}`)
                    .join(" / ")}
                </TableCell>
                <TableCell className="whitespace-nowrap text-xs">
                  <p>{formatDataPlatformDateTime(partition.effective_start)}</p>
                  <p className="text-muted-foreground">
                    至 {formatDataPlatformDateTime(partition.effective_end)}
                  </p>
                </TableCell>
                <TableCell className="max-w-56 break-all font-mono text-xs">
                  {partition.object_hash}
                </TableCell>
                <TableCell>{partition.input_snapshot_ids.length} 个分区引用</TableCell>
                <TableCell className="whitespace-nowrap">
                  {partition.row_count.toLocaleString()} 行 / {formatBytes(partition.byte_count)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </section>
  );
}

function AccessExamples({
  item,
  onCopy,
}: {
  item: StandardDataItemRead;
  onCopy: (value: string, label: string) => Promise<void>;
}) {
  const python = `import os

from wealth_quant import QuantConfig, open_quant
from wealth_quant.data import AssetKey, DataLayer, ManifestCatalogQuery

with open_quant(QuantConfig(root=os.environ["WEALTH_QUANT_RUNTIME_ROOT"])) as quant:
    snapshots = quant.data.catalog(
        ManifestCatalogQuery(
            layer=DataLayer.STANDARD,
            asset_key=AssetKey("${item.code}"),
            limit=100,
        )
    )
    latest = snapshots[0].manifest if snapshots else None
    print(latest.snapshot_id if latest else "no snapshot")`;
  const http = `curl "$WEALTH_OS_API_URL/api/v1/quant/data/snapshots?layer=standard&asset_key=${item.code}&limit=100" \\
  -H "Authorization: Bearer $WEALTH_OS_ACCESS_TOKEN"`;

  return (
    <section className="flex flex-col gap-4">
      <Alert>
        <AlertTitle>读取必须绑定完整契约和有界分区</AlertTitle>
        <AlertDescription>
          先从 manifest 固定 Snapshot 与 partition key，再以对应 DataContract 调用
          quant.data.read 或 POST /api/v1/quant/data/read。平台不根据旧标准数据字段猜测 WealthQuant
          的 effective / known / ingested 时间语义。
        </AlertDescription>
      </Alert>
      <div className="grid gap-4 xl:grid-cols-2">
        <StandardDataCodeExample
          code={python}
          label="独立 Python 包"
          onCopy={() => void onCopy(python, "Python 示例")}
        />
        <StandardDataCodeExample
          code={http}
          label="WealthOS 只读 API"
          onCopy={() => void onCopy(http, "HTTP 示例")}
        />
      </div>
    </section>
  );
}

function qualityLabel(status: string) {
  if (status === "pass") return "通过";
  if (status === "warn") return "有警告";
  return "未通过";
}

function dispositionLabel(disposition: string) {
  if (disposition === "canonical") return "权威";
  if (disposition === "quarantine") return "隔离";
  return disposition;
}

function formatBytes(value: number) {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KiB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MiB`;
}
