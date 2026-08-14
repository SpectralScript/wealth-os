"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { FormEvent, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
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
  formatDataPlatformDateTime,
  JsonEvidence,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";

export function DataQualityWorkspace() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const { client, isAuthenticated } = useDataPlatformClient();
  const selectedAsset = searchParams.get("asset") ?? "";
  const [assetInput, setAssetInput] = useState(selectedAsset);
  const assetQuery = { limit: 200 };
  const issueQuery = { assetKey: selectedAsset || null, limit: 100 };
  const assets = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listAssets(assetQuery, signal),
    queryKey: dataPlatformQueryKeys.assets.list(assetQuery),
  });
  const issues = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listQualityIssues(issueQuery, signal),
    queryKey: dataPlatformQueryKeys.qualityIssues.list(issueQuery),
  });
  const checks = useQuery({
    enabled: Boolean(client && selectedAsset),
    queryFn: ({ signal }) =>
      client!.listAssetCheckResults(selectedAsset, { limit: 100 }, signal),
    queryKey: dataPlatformQueryKeys.assets.checks(selectedAsset),
  });
  const assetKeysById = new Map(
    (assets.data?.items ?? []).map((asset) => [asset.id, asset.asset_key]),
  );

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看质量证据。</LoginRequiredState>;
  }

  function applyAsset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = assetInput.trim();
    router.replace(
      trimmed ? `/data/quality?asset=${encodeURIComponent(trimmed)}` : "/data/quality",
    );
  }

  return (
    <DataPlatformWorkspaceFrame
      description="这里检查各层数据资产的契约、覆盖、主键、新鲜度和异常值，并跟踪问题是否已确认、解决或限期豁免。L1 来源副本和 L2 标准数据使用各自契约检查。"
      title="数据质量"
    >
      <Card>
        <CardHeader>
          <CardTitle>数据资产范围</CardTitle>
          <CardDescription>
            输入数据资产标识可查看对应检查结果；处理问题不会改写首次生成的检查记录。
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form className="flex flex-col gap-3 sm:flex-row sm:items-end" onSubmit={applyAsset}>
            <Field className="flex-1">
              <FieldLabel htmlFor="quality-asset-key">数据资产标识</FieldLabel>
              <FieldDescription>例如 cn_a_daily_bars；留空查看全部问题。</FieldDescription>
              <Input
                id="quality-asset-key"
                onChange={(event) => setAssetInput(event.target.value)}
                value={assetInput}
              />
            </Field>
            <Button type="submit">应用范围</Button>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>待处理的质量问题</CardTitle>
          <CardDescription>
            这里记录问题的处理进度；确认、解决或豁免都不会覆盖首次检查结果。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {issues.isPending || assets.isPending ? (
            <LoadingState>正在加载质量问题…</LoadingState>
          ) : null}
          {issues.isError || assets.isError ? (
            <DataPlatformErrorState
              error={issues.error ?? assets.error}
              onRetry={() => {
                void issues.refetch();
                void assets.refetch();
              }}
            />
          ) : null}
          {issues.data?.items.length === 0 ? (
            <DataPlatformEmptyState title="没有匹配的质量问题">
              当前数据资产范围内没有待处置问题。
            </DataPlatformEmptyState>
          ) : null}
          {issues.data && issues.data.items.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>问题</TableHead>
                  <TableHead>数据资产</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead>负责人</TableHead>
                  <TableHead>检查证据</TableHead>
                  <TableHead>更新时间</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {issues.data.items.map((issue) => {
                  const assetKey = assetKeysById.get(issue.data_asset_id);
                  const suffix = assetKey ? `?asset=${encodeURIComponent(assetKey)}` : "";
                  return (
                    <TableRow key={issue.id}>
                      <TableCell>
                        <Button asChild className="h-auto justify-start p-0" variant="link">
                          <Link href={`/data/quality/${encodeURIComponent(issue.id)}${suffix}`}>
                            {issue.title}
                          </Link>
                        </Button>
                        <p className="max-w-lg text-xs text-muted-foreground">
                          {issue.description}
                        </p>
                      </TableCell>
                      <TableCell>{assetKey ?? issue.data_asset_id}</TableCell>
                      <TableCell>
                        <DataPlatformStatus status={issue.status} />
                      </TableCell>
                      <TableCell>{issue.owner ?? "—"}</TableCell>
                      <TableCell>{issue.result_ids.length}</TableCell>
                      <TableCell>{formatDataPlatformDateTime(issue.updated_at)}</TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          ) : null}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>首次检查结果</CardTitle>
          <CardDescription>
            {selectedAsset
              ? `当前数据资产：${selectedAsset}`
              : "输入数据资产标识后加载检查结果。"}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {!selectedAsset ? (
            <DataPlatformEmptyState title="尚未选择资产">
              请输入数据资产标识，避免一次读取过多记录。
            </DataPlatformEmptyState>
          ) : null}
          {checks.isPending && selectedAsset ? (
            <LoadingState>正在加载检查结果…</LoadingState>
          ) : null}
          {checks.isError ? (
            <DataPlatformErrorState
              error={checks.error}
              onRetry={() => void checks.refetch()}
            />
          ) : null}
          {checks.data?.items.length === 0 ? (
            <DataPlatformEmptyState title="没有检查结果">
              该项数据资产尚未产生检查结果。
            </DataPlatformEmptyState>
          ) : null}
          {checks.data && checks.data.items.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>结果</TableHead>
                  <TableHead>状态 / 严重性</TableHead>
                  <TableHead>分区</TableHead>
                  <TableHead>指标与发现</TableHead>
                  <TableHead>完成时间</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {checks.data.items.map((result) => (
                  <TableRow key={result.id}>
                    <TableCell>
                      <p className="font-mono text-xs">{result.id}</p>
                      <p className="text-xs text-muted-foreground">{result.result_hash}</p>
                    </TableCell>
                    <TableCell>
                      <DataPlatformStatus status={result.status} />
                      <p className="mt-1 text-xs">{result.severity}</p>
                    </TableCell>
                    <TableCell>
                      <JsonEvidence value={result.partition_key} />
                    </TableCell>
                    <TableCell>
                      <JsonEvidence value={{ findings: result.findings, metrics: result.metrics }} />
                    </TableCell>
                    <TableCell>{formatDataPlatformDateTime(result.completed_at)}</TableCell>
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
