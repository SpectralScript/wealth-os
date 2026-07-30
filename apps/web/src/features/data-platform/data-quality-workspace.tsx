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
      description="将不可变 AssetCheckResult 与可处置 QualityIssue 分开管理。"
      title="质量"
    >
      <Card>
        <CardHeader>
          <CardTitle>资产范围</CardTitle>
          <CardDescription>
            检查结果以 Asset key 查询；问题处置不会修改原始检查事实。
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form className="flex flex-col gap-3 sm:flex-row sm:items-end" onSubmit={applyAsset}>
            <Field className="flex-1">
              <FieldLabel htmlFor="quality-asset-key">Asset key</FieldLabel>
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
          <CardTitle>QualityIssue</CardTitle>
          <CardDescription>
            Issue 是对检查证据的治理状态；其状态不覆盖 AssetCheckResult。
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
              当前资产范围内没有待处置问题。
            </DataPlatformEmptyState>
          ) : null}
          {issues.data && issues.data.items.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>问题</TableHead>
                  <TableHead>资产</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead>Owner</TableHead>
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
          <CardTitle>不可变检查结果</CardTitle>
          <CardDescription>
            {selectedAsset
              ? `当前资产：${selectedAsset}`
              : "输入 Asset key 后加载 AssetCheckResult。"}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {!selectedAsset ? (
            <DataPlatformEmptyState title="尚未选择资产">
              检查结果接口要求明确 Asset key，以保持查询有界。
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
              该资产尚未产生 AssetCheckResult。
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
