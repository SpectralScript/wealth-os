"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
  DataPlatformStatus,
  JsonEvidence,
  dataPlatformValueLabel,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";

export function DataAssetDetailWorkspace({ assetKey }: { assetKey: string }) {
  const { client, isAuthenticated } = useDataPlatformClient();
  const asset = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.getAsset(assetKey, signal),
    queryKey: dataPlatformQueryKeys.assets.detail(assetKey),
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看数据资产详情。</LoginRequiredState>;
  }

  return (
    <DataPlatformWorkspaceFrame
      actions={<Button asChild size="sm" variant="outline"><Link href="/data/assets">返回数据目录</Link></Button>}
      description="查看数据资产的契约、健康分面和物化定义；页面只呈现服务端登记的权威元数据。"
      title={asset.data?.asset.name ?? assetKey}
    >
      {asset.isPending ? <LoadingState>正在加载数据资产…</LoadingState> : null}
      {asset.isError ? <DataPlatformErrorState error={asset.error} onRetry={() => void asset.refetch()} /> : null}
      {asset.data ? (
        <>
          <Card>
            <CardHeader className="flex-row items-start justify-between gap-4">
              <div className="flex flex-col gap-1">
                <CardTitle>资产定义</CardTitle>
                <CardDescription>{asset.data.asset.description}</CardDescription>
              </div>
              <DataPlatformStatus status={asset.data.health.status} />
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <Definition label="资产标识" value={asset.data.asset.asset_key} />
              <Definition label="数据层级" value={dataPlatformValueLabel(asset.data.asset.data_layer)} />
              <Definition label="领域 / 类型" value={`${asset.data.asset.domain} / ${dataPlatformValueLabel(asset.data.asset.asset_kind)}`} />
              <Definition label="Owner" value={asset.data.asset.owner} />
              <Definition label="可见性" value={dataPlatformValueLabel(asset.data.asset.visibility)} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>健康分面</CardTitle>
              <CardDescription>各分面由后端质量评估结果生成，不能由页面覆盖。</CardDescription>
            </CardHeader>
            <CardContent>
              {asset.data.health.facets.length ? (
                <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {asset.data.health.facets.map((facet) => (
                    <div className="rounded-md border border-border p-4" key={facet.code}>
                      <div className="flex items-center justify-between gap-3">
                        <p className="font-mono text-xs">{facet.code}</p>
                        <DataPlatformStatus status={facet.status} />
                      </div>
                      <p className="mt-3 text-sm text-muted-foreground">{facet.summary}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <DataPlatformEmptyState title="尚无健康分面">运行质量检查后，评估结果会显示在这里。</DataPlatformEmptyState>
              )}
            </CardContent>
          </Card>

          <div className="grid gap-4 xl:grid-cols-2">
            <Card>
              <CardHeader className="flex-row items-start justify-between gap-4">
                <div>
                  <CardTitle>当前数据契约</CardTitle>
                  <CardDescription>版本、时点字段、主键与数据粒度。</CardDescription>
                </div>
                {asset.data.active_contract ? <Badge variant="outline">v{asset.data.active_contract.version}</Badge> : null}
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                {asset.data.active_contract ? (
                  <>
                    <div className="grid gap-4 sm:grid-cols-2">
                      <Definition label="主键" value={asset.data.active_contract.primary_key.join(", ") || "暂无"} />
                      <Definition label="实体键" value={asset.data.active_contract.entity_keys.join(", ") || "暂无"} />
                      <Definition label="生效时间" value={asset.data.active_contract.effective_time_field} />
                      <Definition label="已知时间" value={asset.data.active_contract.known_time_field} />
                    </div>
                    <JsonEvidence value={asset.data.active_contract.grain} />
                  </>
                ) : (
                  <DataPlatformEmptyState title="尚无生效契约">该资产还没有可用于正式计算的数据契约。</DataPlatformEmptyState>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>物化定义</CardTitle>
                <CardDescription>描述该层数据资产如何从直接上游确定性生成并提交到受控存储。</CardDescription>
              </CardHeader>
              <CardContent>
                {asset.data.active_materialization_definitions.length ? (
                  <div className="flex flex-col gap-3">
                    {asset.data.active_materialization_definitions.map((definition) => (
                      <div className="rounded-md border border-border p-4" key={definition.id}>
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <p className="font-mono text-xs">{definition.code}</p>
                          <DataPlatformStatus status={definition.lifecycle_status} />
                        </div>
                        <div className="mt-3 grid gap-3 sm:grid-cols-2">
                          <Definition label="版本" value={`v${definition.version}`} />
                          <Definition label="物化类型" value={dataPlatformValueLabel(definition.materialization_kind)} />
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <DataPlatformEmptyState title="尚无物化定义">该资产还没有激活的物化路径。</DataPlatformEmptyState>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      ) : null}
    </DataPlatformWorkspaceFrame>
  );
}

function Definition({ label, value }: { label: string; value: string }) {
  return (
    <dl className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 break-words text-sm font-medium">{value}</dd>
    </dl>
  );
}
