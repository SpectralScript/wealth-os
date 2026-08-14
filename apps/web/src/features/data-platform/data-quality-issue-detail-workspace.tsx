"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
import { Textarea } from "@/components/ui/textarea";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
  DataPlatformStatus,
  dataPlatformValueLabel,
  formatDataPlatformDateTime,
  JsonEvidence,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type { QualityIssueDisposition } from "@/types/data-platform";

const purposes = ["research", "backtest", "risk", "performance", "trading"];

export function DataQualityIssueDetailWorkspace({ issueId }: { issueId: string }) {
  const searchParams = useSearchParams();
  const { notify } = useNotifications();
  const queryClient = useQueryClient();
  const { client, isAuthenticated } = useDataPlatformClient();
  const hintedAssetKey = searchParams.get("asset");
  const [resolution, setResolution] = useState("");
  const [waiverPurposes, setWaiverPurposes] = useState<string[]>([]);
  const [waiverExpiresAt, setWaiverExpiresAt] = useState("");
  const [approvalConfirmed, setApprovalConfirmed] = useState(false);
  const issue = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.getQualityIssue(issueId, signal),
    queryKey: dataPlatformQueryKeys.qualityIssues.detail(issueId),
  });
  const assetQuery = { limit: 200 };
  const assets = useQuery({
    enabled: Boolean(client && !hintedAssetKey),
    queryFn: ({ signal }) => client!.listAssets(assetQuery, signal),
    queryKey: dataPlatformQueryKeys.assets.list(assetQuery),
  });
  const resolvedAssetKey = useMemo(
    () =>
      hintedAssetKey ??
      assets.data?.items.find((asset) => asset.id === issue.data?.data_asset_id)?.asset_key ??
      null,
    [assets.data?.items, hintedAssetKey, issue.data?.data_asset_id],
  );
  const checks = useQuery({
    enabled: Boolean(client && resolvedAssetKey),
    queryFn: ({ signal }) =>
      client!.listAssetCheckResults(resolvedAssetKey!, { limit: 100 }, signal),
    queryKey: dataPlatformQueryKeys.assets.checks(resolvedAssetKey ?? "unresolved"),
  });
  const dispose = useMutation({
    mutationFn: (payload: QualityIssueDisposition) =>
      client!.disposeQualityIssue(issueId, payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(dataPlatformQueryKeys.qualityIssues.detail(issueId), updated);
      void queryClient.invalidateQueries({
        queryKey: dataPlatformQueryKeys.qualityIssues.all(),
      });
      notify({ message: "质量问题处置已记录，首次检查证据保持不变。", variant: "success" });
    },
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能处置质量问题。</LoginRequiredState>;
  }

  const current = issue.data;
  const originalResults =
    checks.data?.items.filter((result) => current?.result_ids.includes(result.id)) ?? [];

  function submitAction(action: QualityIssueDisposition["action"]) {
    if (!current) {
      return;
    }
    const payload: QualityIssueDisposition = {
      action,
      expected_lock_version: current.lock_version,
    };
    if (action === "resolve" || action === "waive") {
      payload.resolution = resolution.trim();
    }
    if (action === "waive") {
      payload.applicable_purposes = waiverPurposes;
      payload.waiver_expires_at = new Date(waiverExpiresAt).toISOString();
    }
    dispose.mutate(payload);
  }

  return (
    <DataPlatformWorkspaceFrame
      actions={
        <Button asChild size="sm" variant="outline">
          <Link href={resolvedAssetKey ? `/data/quality?asset=${resolvedAssetKey}` : "/data/quality"}>
            返回质量目录
          </Link>
        </Button>
      }
      description="这里查看数据资产的质量问题、首次检查证据和影响范围，并完成确认、解决、重新打开或限期豁免。"
      title={current?.title ?? issueId}
    >
      {issue.isPending ? <LoadingState>正在加载质量问题…</LoadingState> : null}
      {issue.isError ? (
        <DataPlatformErrorState error={issue.error} onRetry={() => void issue.refetch()} />
      ) : null}
      {current ? (
        <>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card>
              <CardHeader>
                <CardTitle>处理状态</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col items-start gap-2">
                <DataPlatformStatus status={current.status} />
                <p className="text-sm">负责人：{current.owner ?? "未分配"}</p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
              <CardTitle>数据资产与契约</CardTitle>
              </CardHeader>
              <CardContent className="text-sm">
                <p>数据资产：{resolvedAssetKey ?? current.data_asset_id}</p>
                <p className="font-mono text-xs">字段约定：{current.data_contract_id}</p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>豁免状态</CardTitle>
              </CardHeader>
              <CardContent className="text-sm">
                <p>批准人：{current.approved_by ?? "—"}</p>
                <p>到期：{formatDataPlatformDateTime(current.waiver_expires_at)}</p>
                <div className="mt-2 flex flex-wrap gap-1">
                  {current.applicable_purposes.map((purpose) => (
                    <Badge key={purpose} variant="outline">
                      {dataPlatformValueLabel(purpose)}
                    </Badge>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>
          <Card>
            <CardHeader>
              <CardTitle>问题说明</CardTitle>
              <CardDescription>{current.description}</CardDescription>
            </CardHeader>
            <CardContent>
              <p className="text-sm">当前处置说明：{current.resolution ?? "—"}</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>处置</CardTitle>
              <CardDescription>
                页面只显示当前状态允许的操作；所有处理都会保留记录，不会删除首次检查结果。
              </CardDescription>
            </CardHeader>
            <CardContent>
              {dispose.isError ? <DataPlatformErrorState error={dispose.error} /> : null}
              <FieldGroup>
                {(current.allowed_actions.includes("resolve") ||
                  current.allowed_actions.includes("waive")) ? (
                  <Field>
                    <FieldLabel htmlFor="quality-resolution">处置说明</FieldLabel>
                    <Textarea
                      id="quality-resolution"
                      onChange={(event) => setResolution(event.target.value)}
                      rows={4}
                      value={resolution}
                    />
                  </Field>
                ) : null}
                {current.allowed_actions.includes("waive") ? (
                  <div className="rounded-lg border border-amber-500/50 p-4">
                    <Alert>
                      <AlertTitle>豁免会改变用途准入判断</AlertTitle>
                      <AlertDescription>
                        必须限定用途、独立批准并设置到期时间；首次检查失败仍会保留。
                      </AlertDescription>
                    </Alert>
                    <div className="mt-4 grid gap-4">
                      <fieldset>
                        <legend className="text-sm font-medium">适用用途</legend>
                        <div className="mt-2 flex flex-wrap gap-4">
                          {purposes.map((purpose) => {
                            const purposeId = `waiver-purpose-${purpose}`;
                            return (
                              <div className="flex items-center gap-2 text-sm" key={purpose}>
                                <Checkbox
                                  checked={waiverPurposes.includes(purpose)}
                                  id={purposeId}
                                  onCheckedChange={(checked) =>
                                    setWaiverPurposes((current) =>
                                      checked === true
                                        ? [...current, purpose]
                                        : current.filter((item) => item !== purpose),
                                    )
                                  }
                                />
                                <FieldLabel htmlFor={purposeId}>
                                  {dataPlatformValueLabel(purpose)}
                                </FieldLabel>
                              </div>
                            );
                          })}
                        </div>
                      </fieldset>
                      <Field>
                        <FieldLabel htmlFor="waiver-expiry">豁免到期时间</FieldLabel>
                        <Input
                          id="waiver-expiry"
                          onChange={(event) => setWaiverExpiresAt(event.target.value)}
                          type="datetime-local"
                          value={waiverExpiresAt}
                        />
                      </Field>
                      <div className="flex items-start gap-2 text-sm">
                        <Checkbox
                          checked={approvalConfirmed}
                          id="waiver-approval-confirmation"
                          onCheckedChange={(checked) => setApprovalConfirmed(checked === true)}
                        />
                        <FieldLabel htmlFor="waiver-approval-confirmation">
                          我确认当前登录身份是独立批准人，并理解豁免只适用于所选用途和期限。
                        </FieldLabel>
                      </div>
                    </div>
                  </div>
                ) : null}
                <div className="flex flex-wrap gap-2">
                  {current.allowed_actions.includes("acknowledge") ? (
                    <Button
                      disabled={dispose.isPending}
                      onClick={() => submitAction("acknowledge")}
                      type="button"
                      variant="outline"
                    >
                      确认问题
                    </Button>
                  ) : null}
                  {current.allowed_actions.includes("resolve") ? (
                    <Button
                      disabled={!resolution.trim() || dispose.isPending}
                      onClick={() => submitAction("resolve")}
                      type="button"
                    >
                      标记已解决
                    </Button>
                  ) : null}
                  {current.allowed_actions.includes("reopen") ? (
                    <Button
                      disabled={dispose.isPending}
                      onClick={() => submitAction("reopen")}
                      type="button"
                      variant="outline"
                    >
                      重新打开
                    </Button>
                  ) : null}
                  {current.allowed_actions.includes("waive") ? (
                    <Button
                      disabled={
                        !approvalConfirmed ||
                        !resolution.trim() ||
                        waiverPurposes.length === 0 ||
                        !waiverExpiresAt ||
                        dispose.isPending
                      }
                      onClick={() => submitAction("waive")}
                      type="button"
                      variant="destructive"
                    >
                      批准有期豁免
                    </Button>
                  ) : null}
                </div>
              </FieldGroup>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>首次检查记录</CardTitle>
              <CardDescription>
                无论问题如何处理，相关检查结果和校验值都会原样保留，便于复核。
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              {checks.isPending ? <LoadingState>正在加载首次检查证据…</LoadingState> : null}
              {checks.isError ? (
                <DataPlatformErrorState error={checks.error} onRetry={() => checks.refetch()} />
              ) : null}
              {!resolvedAssetKey ? (
                <DataPlatformEmptyState title="无法解析资产">
                  请从已选择数据资产的质量目录进入此问题。
                </DataPlatformEmptyState>
              ) : null}
              {checks.data && originalResults.length === 0 ? (
                <DataPlatformEmptyState title="检查证据不在当前窗口">
                  结果可能不在当前最近 100 条记录中，请按运行记录或状态进一步定位。
                </DataPlatformEmptyState>
              ) : null}
              {originalResults.map((result) => (
                <div className="rounded-lg border p-4" key={result.id}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-mono text-xs">{result.result_hash}</p>
                    <DataPlatformStatus status={result.status} />
                  </div>
                  <JsonEvidence
                    value={{
                      evidence_refs: result.evidence_refs,
                      findings: result.findings,
                      metrics: result.metrics,
                    }}
                  />
                </div>
              ))}
            </CardContent>
          </Card>
        </>
      ) : null}
    </DataPlatformWorkspaceFrame>
  );
}
