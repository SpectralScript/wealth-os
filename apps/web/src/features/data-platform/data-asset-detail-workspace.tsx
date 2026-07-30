"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { Separator } from "@/components/ui/separator";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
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
  DataPlatformStatus,
  JsonEvidence,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type { DataAssetDetailRead } from "@/types/data-platform";

type AssetDetailTab = "overview" | "contracts" | "materializations" | "usage";

export function DataAssetDetailWorkspace({ assetKey }: { assetKey: string }) {
  const { client, isAuthenticated } = useDataPlatformClient();
  const [activeTab, setActiveTab] = useState<AssetDetailTab>("overview");
  const detailQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.getAsset(assetKey, signal),
    queryKey: dataPlatformQueryKeys.assets.detail(assetKey),
  });
  const contractsQuery = useQuery({
    enabled: Boolean(client) && activeTab === "contracts",
    queryFn: ({ signal }) =>
      client!.listAssetContracts(assetKey, { limit: 100 }, signal),
    queryKey: dataPlatformQueryKeys.assets.contracts(assetKey),
  });
  const materializationsQuery = useQuery({
    enabled: Boolean(client) && activeTab === "materializations",
    queryFn: ({ signal }) =>
      client!.listAssetMaterializationDefinitions(assetKey, { limit: 100 }, signal),
    queryKey: dataPlatformQueryKeys.assets.materializations(assetKey),
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看目标数据资产详情。</LoginRequiredState>;
  }

  return (
    <DataPlatformWorkspaceFrame
      actions={
        <Button asChild size="sm" variant="outline">
          <Link href="/data/assets">返回资产目录</Link>
        </Button>
      }
      description="区分目录定义、运行事实、发布版本与具体用途适用性。"
      title={detailQuery.data?.asset.name ?? assetKey}
    >
      {detailQuery.isPending ? <LoadingState>正在加载资产详情…</LoadingState> : null}
      {detailQuery.isError ? (
        <DataPlatformErrorState
          error={detailQuery.error}
          onRetry={() => void detailQuery.refetch()}
        />
      ) : null}
      {detailQuery.data ? (
        <Tabs
          onValueChange={(value) => setActiveTab(value as AssetDetailTab)}
          value={activeTab}
        >
          <TabsList className="h-auto w-full justify-start overflow-x-auto">
            <TabsTrigger value="overview">概览</TabsTrigger>
            <TabsTrigger value="contracts">契约</TabsTrigger>
            <TabsTrigger value="materializations">物化定义</TabsTrigger>
            <TabsTrigger value="usage">使用</TabsTrigger>
          </TabsList>
          <TabsContent value="overview">
            <AssetOverview detail={detailQuery.data} />
          </TabsContent>
          <TabsContent value="contracts">
            {contractsQuery.isPending ? <LoadingState>正在按需加载契约…</LoadingState> : null}
            {contractsQuery.isError ? (
              <DataPlatformErrorState
                error={contractsQuery.error}
                onRetry={() => void contractsQuery.refetch()}
              />
            ) : null}
            {contractsQuery.data ? <AssetContracts contracts={contractsQuery.data.items} /> : null}
          </TabsContent>
          <TabsContent value="materializations">
            {materializationsQuery.isPending ? (
              <LoadingState>正在按需加载物化定义…</LoadingState>
            ) : null}
            {materializationsQuery.isError ? (
              <DataPlatformErrorState
                error={materializationsQuery.error}
                onRetry={() => void materializationsQuery.refetch()}
              />
            ) : null}
            {materializationsQuery.data ? (
              <AssetMaterializations definitions={materializationsQuery.data.items} />
            ) : null}
          </TabsContent>
          <TabsContent value="usage">
            <AssetUsage assetKey={assetKey} />
          </TabsContent>
        </Tabs>
      ) : null}
    </DataPlatformWorkspaceFrame>
  );
}

function AssetOverview({
  detail,
}: {
  detail: DataAssetDetailRead;
}) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>资产定义</CardTitle>
          <CardDescription>{detail.asset.description}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3 text-sm">
          <DefinitionRow label="资产 key" value={detail.asset.asset_key} />
          <DefinitionRow label="领域" value={detail.asset.domain} />
          <DefinitionRow label="分类" value={detail.asset.classification} />
          <DefinitionRow label="负责人" value={detail.asset.owner} />
          <div className="flex items-center justify-between gap-3">
            <span className="text-muted-foreground">生命周期</span>
            <DataPlatformStatus status={detail.asset.lifecycle_status} />
          </div>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>目录健康</CardTitle>
          <CardDescription>目录健康是多分面事实，不代表具体用途一定适用。</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <DataPlatformStatus status={detail.health.status} />
          <Separator />
          {detail.health.facets.map((facet) => (
            <div className="flex items-start justify-between gap-4 text-sm" key={facet.code}>
              <div>
                <p className="font-medium">{facet.code}</p>
                <p className="text-muted-foreground">{facet.summary}</p>
              </div>
              <DataPlatformStatus status={facet.status} />
            </div>
          ))}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>上下文适用性</CardTitle>
          <CardDescription>
            Fitness 必须绑定用途、范围、决策时点和口径，不能由目录健康推断。
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col items-start gap-3">
          <DataPlatformStatus status="unknown" />
          <p className="text-sm text-muted-foreground">
            尚未评估。请在“使用”视图提交明确上下文后获取服务端结论。
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>定义与动作</CardTitle>
          <CardDescription>这里只展示目录定义，不把 Run 或 Release 状态混入定义状态。</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div>
            <p className="text-sm font-medium">当前契约</p>
            <p className="mt-1 text-sm text-muted-foreground">
              {detail.active_contract
                ? `v${detail.active_contract.version} · ${detail.active_contract.frequency}`
                : "尚无 active contract"}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {detail.asset.allowed_actions.length ? (
              detail.asset.allowed_actions.map((action) => (
                <Badge key={action} variant="outline">
                  {action}
                </Badge>
              ))
            ) : (
              <Badge variant="secondary">当前无可执行动作</Badge>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

function DefinitionRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-4">
      <span className="text-muted-foreground">{label}</span>
      <span className="text-right font-mono">{value}</span>
    </div>
  );
}

function AssetContracts({
  contracts,
}: {
  contracts: import("@/types/data-platform").DataContractRead[];
}) {
  if (!contracts.length) {
    return (
      <DataPlatformEmptyState title="尚无契约">
        资产定义已存在，但还没有可读取的 DataContract 修订。
      </DataPlatformEmptyState>
    );
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>DataContract 修订</CardTitle>
        <CardDescription>schema、主键和三时态来自版本化契约，不由页面推断。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>版本</TableHead>
              <TableHead>生命周期</TableHead>
              <TableHead>频率 / 时区</TableHead>
              <TableHead>主键</TableHead>
              <TableHead>三时态</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {contracts.map((contract) => (
              <TableRow key={contract.id}>
                <TableCell>v{contract.version}</TableCell>
                <TableCell>
                  <DataPlatformStatus status={contract.lifecycle_status} />
                </TableCell>
                <TableCell>
                  {contract.frequency} / {contract.timezone}
                </TableCell>
                <TableCell className="font-mono text-xs">
                  {contract.primary_key.join(" + ")}
                </TableCell>
                <TableCell className="text-xs">
                  {contract.effective_time_field} / {contract.known_time_field} /{" "}
                  {contract.ingested_time_field}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <details>
          <summary className="cursor-pointer text-sm font-medium">
            查看最新契约 schema 证据
          </summary>
          <div className="mt-3">
            <JsonEvidence value={contracts[0].schema_definition} />
          </div>
        </details>
      </CardContent>
    </Card>
  );
}

function AssetMaterializations({
  definitions,
}: {
  definitions: import("@/types/data-platform").MaterializationDefinitionRead[];
}) {
  if (!definitions.length) {
    return (
      <DataPlatformEmptyState title="尚无物化定义">
        该资产还没有部署 MaterializationDefinition。
      </DataPlatformEmptyState>
    );
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>MaterializationDefinition</CardTitle>
        <CardDescription>
          这里只展示可执行定义与输入依赖；实际执行结果在 Run 中查看。
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>定义</TableHead>
              <TableHead>类型</TableHead>
              <TableHead>输入</TableHead>
              <TableHead>转换版本</TableHead>
              <TableHead>状态</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {definitions.map((definition) => (
              <TableRow key={definition.id}>
                <TableCell>
                  <p>{definition.code}</p>
                  <p className="font-mono text-xs text-muted-foreground">
                    definition v{definition.version}
                  </p>
                </TableCell>
                <TableCell>{definition.materialization_kind}</TableCell>
                <TableCell>
                  {definition.inputs.map((input) => input.input_name).join("、") || "无"}
                </TableCell>
                <TableCell>
                  {definition.transform_ref} v{definition.transform_version}
                </TableCell>
                <TableCell>
                  <DataPlatformStatus status={definition.lifecycle_status} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function AssetUsage({ assetKey }: { assetKey: string }) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>使用前先固定版本</CardTitle>
          <CardDescription>
            查询必须选择具体 Snapshot、Release 或明确 channel，并提交用途和口径。
          </CardDescription>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          当前资产：<span className="font-mono text-foreground">{assetKey}</span>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>下一步</CardTitle>
          <CardDescription>
            完整 API/Python 示例、预览、QueryReceipt 与消费者影响将在数据使用页面提供。
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button asChild variant="outline">
            <Link href={`/data/snapshots?asset=${encodeURIComponent(assetKey)}`}>
              选择 Snapshot 或 Release
            </Link>
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
