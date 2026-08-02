"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
  dataPlatformValueLabel,
  formatDataPlatformDateTime,
  JsonEvidence,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";

export function DataSnapshotsWorkspace() {
  const searchParams = useSearchParams();
  const { client, isAuthenticated } = useDataPlatformClient();
  const assetKey = searchParams.get("asset");
  const assetQuery = { limit: 200 };
  const snapshotQuery = { assetKey, limit: 100 };
  const releaseQuery = { assetKey, limit: 100 };
  const assets = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listAssets(assetQuery, signal),
    queryKey: dataPlatformQueryKeys.assets.list(assetQuery),
  });
  const snapshots = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listSnapshots(snapshotQuery, signal),
    queryKey: dataPlatformQueryKeys.snapshots.list(snapshotQuery),
  });
  const releases = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listReleases(releaseQuery, signal),
    queryKey: dataPlatformQueryKeys.releases.list(releaseQuery),
  });
  const assetKeysById = new Map(
    (assets.data?.items ?? []).map((asset) => [asset.id, asset.asset_key]),
  );

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看数据版本。</LoginRequiredState>;
  }

  return (
    <DataPlatformWorkspaceFrame
      description="这里查看平台标准数据每次生成后冻结的版本，并确认哪些标准数据快照已发布给研究或生产使用；它们不是外部数据源的原始响应。"
      title="版本发布"
    >
      <Card>
        <CardHeader>
          <CardTitle>标准数据快照</CardTitle>
          <CardDescription>
            标准数据快照是转换和检查完成后固定不变的版本；“降级”表示快照存在已知问题，不等同于发布失败。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {snapshots.isPending || assets.isPending ? (
            <LoadingState>正在加载标准数据快照…</LoadingState>
          ) : null}
          {snapshots.isError || assets.isError ? (
            <DataPlatformErrorState
              error={snapshots.error ?? assets.error}
              onRetry={() => {
                void snapshots.refetch();
                void assets.refetch();
              }}
            />
          ) : null}
          {snapshots.data?.items.length === 0 ? (
            <DataPlatformEmptyState title="没有匹配的标准数据快照">
              请先按生成规则成功拉取并保存标准数据，再生成固定快照。
            </DataPlatformEmptyState>
          ) : null}
          {snapshots.data && snapshots.data.items.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>标准数据快照</TableHead>
                  <TableHead>标准数据 / 字段约定</TableHead>
                  <TableHead>覆盖</TableHead>
                  <TableHead>质量</TableHead>
                  <TableHead>规模</TableHead>
                  <TableHead>创建时间</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {snapshots.data.items.map((snapshot) => (
                  <TableRow key={snapshot.id}>
                    <TableCell>
                      <Button asChild className="h-auto justify-start p-0" variant="link">
                        <Link href={`/data/snapshots/${encodeURIComponent(snapshot.id)}`}>
                          {snapshot.id}
                        </Link>
                      </Button>
                      <div className="mt-1">
                        <Badge variant={snapshot.degraded ? "destructive" : "secondary"}>
                          {snapshot.degraded ? "降级" : "完整"}
                        </Badge>
                      </div>
                    </TableCell>
                    <TableCell>
                      <p>{assetKeysById.get(snapshot.data_asset_id) ?? snapshot.data_asset_id}</p>
                      <p className="text-xs text-muted-foreground">
                        数据契约 v{snapshot.data_contract_version}
                      </p>
                    </TableCell>
                    <TableCell>
                      <JsonEvidence value={snapshot.coverage} />
                    </TableCell>
                    <TableCell>
                      <JsonEvidence value={snapshot.quality_summary} />
                    </TableCell>
                    <TableCell>
                      <p>{snapshot.row_count} 行</p>
                      <p className="text-xs text-muted-foreground">
                        {snapshot.file_count} 个文件 / {snapshot.byte_count} 字节
                      </p>
                    </TableCell>
                    <TableCell>{formatDataPlatformDateTime(snapshot.created_at)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : null}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>已发布版本</CardTitle>
          <CardDescription>
            发布（Release）只决定某个使用渠道当前采用哪份快照，不会修改快照本身。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {releases.isPending ? <LoadingState>正在加载已发布版本…</LoadingState> : null}
          {releases.isError ? (
            <DataPlatformErrorState
              error={releases.error}
              onRetry={() => void releases.refetch()}
            />
          ) : null}
          {releases.data?.items.length === 0 ? (
            <DataPlatformEmptyState title="尚无已发布版本">
              请进入标准数据快照详情，先评估是否适合目标用途，再确认发布。
            </DataPlatformEmptyState>
          ) : null}
          {releases.data && releases.data.items.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>发布渠道 / 代次</TableHead>
                  <TableHead>标准数据快照</TableHead>
                  <TableHead>适用性证据</TableHead>
                  <TableHead>发布原因</TableHead>
                  <TableHead>批准 / 时间</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {releases.data.items.map((release) => (
                  <TableRow key={release.id}>
                    <TableCell>
                      <Badge variant={release.channel === "production" ? "default" : "secondary"}>
                        {dataPlatformValueLabel(release.channel)}
                      </Badge>
                      <p className="mt-1">第 {release.generation} 代</p>
                    </TableCell>
                    <TableCell>
                      <Button asChild className="h-auto p-0" variant="link">
                        <Link href={`/data/snapshots/${release.snapshot_id}`}>
                          {release.snapshot_id}
                        </Link>
                      </Button>
                    </TableCell>
                    <TableCell>
                      <JsonEvidence value={release.fitness_evidence} />
                    </TableCell>
                    <TableCell>{release.publication_reason}</TableCell>
                    <TableCell>
                      <p>{release.approved_by}</p>
                      <p className="text-xs text-muted-foreground">
                        {formatDataPlatformDateTime(release.published_at)}
                      </p>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : null}
        </CardContent>
      </Card>
    </DataPlatformWorkspaceFrame>
  );
}
