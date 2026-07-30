"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  DataPlatformErrorState,
  DataPlatformStatus,
  formatDataPlatformDateTime,
  JsonEvidence,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";

export function DataAutomationDetailWorkspace({ policyKey }: { policyKey: string }) {
  const { notify } = useNotifications();
  const queryClient = useQueryClient();
  const { client, isAuthenticated } = useDataPlatformClient();
  const [reason, setReason] = useState("");
  const policyQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.getAutomation(policyKey, signal),
    queryKey: dataPlatformQueryKeys.automations.detail(policyKey),
  });
  const updateMutation = useMutation({
    mutationFn: (status: string) =>
      client!.updateAutomation(policyKey, {
        expected_lock_version: policyQuery.data!.lock_version,
        reason: reason.trim(),
        status,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(dataPlatformQueryKeys.automations.detail(policyKey), updated);
      void queryClient.invalidateQueries({
        queryKey: dataPlatformQueryKeys.automations.all(),
      });
      notify({ message: "自动化政策状态已更新。", variant: "success" });
    },
  });
  const triggerMutation = useMutation({
    mutationFn: () => client!.triggerAutomation(policyKey, { reason: reason.trim() }),
    onSuccess: (accepted) => {
      void queryClient.invalidateQueries({ queryKey: dataPlatformQueryKeys.runs.all() });
      notify({
        message: accepted.reused ? "已有等价 Run，已返回既有运行。" : "自动化 Run 已受理。",
        variant: "success",
      });
    },
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看自动化政策。</LoginRequiredState>;
  }

  const policy = policyQuery.data;

  return (
    <DataPlatformWorkspaceFrame
      actions={
        <Button asChild size="sm" variant="outline">
          <Link href="/data/automations">返回自动化目录</Link>
        </Button>
      }
      description="查看版本化政策定义、触发事实和服务端允许的恢复动作。"
      title={policy?.name ?? policyKey}
    >
      {policyQuery.isPending ? <LoadingState>正在加载自动化政策…</LoadingState> : null}
      {policyQuery.isError ? (
        <DataPlatformErrorState error={policyQuery.error} onRetry={() => policyQuery.refetch()} />
      ) : null}
      {policy ? (
        <>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card>
              <CardHeader>
                <CardTitle>政策状态</CardTitle>
                <CardDescription>
                  {policy.policy_key} r{policy.revision}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col items-start gap-2">
                <DataPlatformStatus status={policy.status} />
                <p className="text-sm">资产：{policy.asset_key}</p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>触发</CardTitle>
              </CardHeader>
              <CardContent>
                <p>{policy.trigger_type}</p>
                <JsonEvidence value={policy.trigger_config} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>范围与目标</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-2 text-sm">
                <p>选择模式：{policy.selection_mode}</p>
                <p>执行目标：{policy.run_target}</p>
                <JsonEvidence value={policy.scope_template} />
              </CardContent>
            </Card>
          </div>
          <Card>
            <CardHeader>
              <CardTitle>服务端动作</CardTitle>
              <CardDescription>
                只呈现 `allowed_actions` 返回的动作；状态转移由后端校验。
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              {(updateMutation.isError || triggerMutation.isError) ? (
                <DataPlatformErrorState
                  error={updateMutation.error ?? triggerMutation.error}
                />
              ) : null}
              <Field>
                <FieldLabel htmlFor="automation-action-reason">操作原因</FieldLabel>
                <Input
                  id="automation-action-reason"
                  onChange={(event) => setReason(event.target.value)}
                  value={reason}
                />
              </Field>
              <div className="flex flex-wrap gap-2">
                {policy.allowed_actions.includes("enable") ? (
                  <Button
                    disabled={!reason.trim() || updateMutation.isPending}
                    onClick={() => updateMutation.mutate("enabled")}
                    type="button"
                  >
                    启用
                  </Button>
                ) : null}
                {policy.allowed_actions.includes("pause") ? (
                  <Button
                    disabled={!reason.trim() || updateMutation.isPending}
                    onClick={() => updateMutation.mutate("paused")}
                    type="button"
                    variant="outline"
                  >
                    暂停
                  </Button>
                ) : null}
                {policy.allowed_actions.includes("disable") ? (
                  <Button
                    disabled={!reason.trim() || updateMutation.isPending}
                    onClick={() => updateMutation.mutate("disabled")}
                    type="button"
                    variant="destructive"
                  >
                    禁用
                  </Button>
                ) : null}
                {policy.allowed_actions.includes("trigger") ? (
                  <Button
                    disabled={!reason.trim() || triggerMutation.isPending}
                    onClick={() => triggerMutation.mutate()}
                    type="button"
                    variant="secondary"
                  >
                    立即触发
                  </Button>
                ) : null}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>触发事实与审计</CardTitle>
              <CardDescription>
                最近触发：{formatDataPlatformDateTime(policy.last_fire_at)}；下次触发：
                {formatDataPlatformDateTime(policy.next_fire_at)}
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 lg:grid-cols-2">
              <JsonEvidence value={policy.recent_firings ?? []} />
              <JsonEvidence value={policy.recent_audits ?? []} />
            </CardContent>
          </Card>
        </>
      ) : null}
    </DataPlatformWorkspaceFrame>
  );
}
