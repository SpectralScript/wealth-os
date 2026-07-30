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
      description="分别查看不可变 Snapshot 与按 channel 推进的 Release generation。"
      title="版本与使用"
    >
      <Card>
        <CardHeader>
          <CardTitle>DatasetSnapshot</CardTitle>
          <CardDescription>
            Snapshot 是一次物化的不可变数据版本；degraded 是版本证据，不是 Release 状态。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {snapshots.isPending || assets.isPending ? (
            <LoadingState>正在加载 Snapshot…</LoadingState>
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
            <DataPlatformEmptyState title="没有匹配的 Snapshot">
              先完成成功物化并提交 canonical partition。
            </DataPlatformEmptyState>
          ) : null}
          {snapshots.data && snapshots.data.items.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Snapshot</TableHead>
                  <TableHead>资产 / 契约</TableHead>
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
                          {snapshot.degraded ? "degraded" : "完整"}
                        </Badge>
                      </div>
                    </TableCell>
                    <TableCell>
                      <p>{assetKeysById.get(snapshot.data_asset_id) ?? snapshot.data_asset_id}</p>
                      <p className="text-xs text-muted-foreground">
                        Contract v{snapshot.data_contract_version}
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
                        {snapshot.file_count} 文件 / {snapshot.byte_count} bytes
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
          <CardTitle>AssetRelease</CardTitle>
          <CardDescription>
            Release 只表示某个 channel 的已批准 generation，不改变 Snapshot 本身。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {releases.isPending ? <LoadingState>正在加载 Release…</LoadingState> : null}
          {releases.isError ? (
            <DataPlatformErrorState
              error={releases.error}
              onRetry={() => void releases.refetch()}
            />
          ) : null}
          {releases.data?.items.length === 0 ? (
            <DataPlatformEmptyState title="尚无 Release">
              从 Snapshot 详情完成 Fitness 评估与发布确认。
            </DataPlatformEmptyState>
          ) : null}
          {releases.data && releases.data.items.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Channel / Generation</TableHead>
                  <TableHead>Snapshot</TableHead>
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
                        {release.channel}
                      </Badge>
                      <p className="mt-1">generation {release.generation}</p>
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
