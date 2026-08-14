"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { FormEvent, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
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
import type { AutomationPolicyCreate } from "@/types/data-platform";

type AutomationFormState = {
  assetKey: string;
  name: string;
  policyKey: string;
  reason: string;
  runTarget: string;
  scopeTemplate: string;
  selectionMode: string;
  triggerConfig: string;
  triggerType: string;
};

const initialForm: AutomationFormState = {
  assetKey: "cn_a_daily_bars",
  name: "",
  policyKey: "",
  reason: "",
  runTarget: "end_to_end",
  scopeTemplate: JSON.stringify(
    { time_range: { end: "2026-07-30", start: "2026-07-29" } },
    null,
    2,
  ),
  selectionMode: "range",
  triggerConfig: JSON.stringify(
    { expression: "0 18 * * 1-5", timezone: "Asia/Shanghai" },
    null,
    2,
  ),
  triggerType: "cron",
};

export function DataAutomationsWorkspace() {
  const { notify } = useNotifications();
  const queryClient = useQueryClient();
  const { client, isAuthenticated } = useDataPlatformClient();
  const [form, setForm] = useState(initialForm);
  const [formError, setFormError] = useState<string | null>(null);
  const automationsQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listAutomations({ limit: 100 }, signal),
    queryKey: dataPlatformQueryKeys.automations.list({ limit: 100 }),
  });
  const createMutation = useMutation({
    mutationFn: (payload: AutomationPolicyCreate) => client!.createAutomation(payload),
    onSuccess: (created) => {
      queryClient.setQueryData(
        dataPlatformQueryKeys.automations.detail(created.policy_key),
        created,
      );
      void queryClient.invalidateQueries({
        queryKey: dataPlatformQueryKeys.automations.all(),
      });
      setForm(initialForm);
      notify({ message: "数据资产自动化草稿已创建。", variant: "success" });
    },
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能管理数据资产自动化。</LoginRequiredState>;
  }

  function submitCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      setFormError(null);
      createMutation.mutate({
        asset_key: form.assetKey.trim(),
        name: form.name.trim(),
        policy_key: form.policyKey.trim(),
        reason: form.reason.trim(),
        run_target: form.runTarget,
        scope_template: parseJsonObject(form.scopeTemplate, "范围模板"),
        selection_mode: form.selectionMode,
        trigger_config: parseJsonObject(form.triggerConfig, "触发配置"),
        trigger_type: form.triggerType,
      });
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "自动化表单无效。");
    }
  }

  return (
    <DataPlatformWorkspaceFrame
      description="这里为数据资产设置手动、定时、周期、交易日历或上游发布触发。每次运行冻结目标、范围和定义版本，并按层级依赖物化、检查或发布。"
      title="数据资产自动化"
    >
      <Card>
        <CardHeader>
          <CardTitle>触发方式</CardTitle>
          <CardDescription>
            只有 L1 任务可以访问外部来源；传输正文仅在许可与审计策略允许时保存为 RawObject 证据，不属于四层业务数据。
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-3">
          <PullMode title="手动触发">在计划详情中点击“立即运行”，按冻结范围执行一次。</PullMode>
          <PullMode title="定时或交易日历">在指定时刻或交易日事件后执行，适合日频资产。</PullMode>
          <PullMode title="周期或上游发布">按固定间隔或上游资产发布事件执行。</PullMode>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>数据资产自动化计划</CardTitle>
          <CardDescription>
            在这里查看计划是否启用、何时触发、目标资产和执行范围；可用操作以系统当前状态为准。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {automationsQuery.isPending ? <LoadingState>正在加载数据资产自动化计划…</LoadingState> : null}
          {automationsQuery.isError ? (
            <DataPlatformErrorState
              error={automationsQuery.error}
              onRetry={() => void automationsQuery.refetch()}
            />
          ) : null}
          {automationsQuery.data?.items.length === 0 ? (
            <DataPlatformEmptyState title="尚无数据资产自动化计划">
              可在下方创建草稿，检查配置无误后再启用。
            </DataPlatformEmptyState>
          ) : null}
          {automationsQuery.data && automationsQuery.data.items.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>计划</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead>触发方式</TableHead>
                  <TableHead>选择范围</TableHead>
                  <TableHead>执行目标</TableHead>
                  <TableHead>下次触发</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {automationsQuery.data.items.map((policy) => (
                  <TableRow key={policy.id}>
                    <TableCell>
                      <Button asChild className="h-auto justify-start p-0" variant="link">
                        <Link href={`/data/automations/${encodeURIComponent(policy.policy_key)}`}>
                          {policy.name}
                        </Link>
                      </Button>
                      <p className="font-mono text-xs text-muted-foreground">
                        {policy.policy_key} r{policy.revision}
                      </p>
                    </TableCell>
                    <TableCell>
                      <DataPlatformStatus status={policy.status} />
                    </TableCell>
                    <TableCell>
                      <p>{dataPlatformValueLabel(policy.trigger_type)}</p>
                      <JsonEvidence value={policy.trigger_config} />
                    </TableCell>
                    <TableCell>
                      <p>{dataPlatformValueLabel(policy.selection_mode)}</p>
                      <JsonEvidence value={policy.scope_template} />
                    </TableCell>
                    <TableCell>{dataPlatformValueLabel(policy.run_target)}</TableCell>
                    <TableCell>{formatDataPlatformDateTime(policy.next_fire_at)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : null}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>创建数据资产自动化计划</CardTitle>
          <CardDescription>
            计划由目标数据资产发起。高级 JSON 只描述触发条件和数据范围，不应填写代码或凭证。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {formError ? (
            <Alert variant="destructive">
              <AlertTitle>表单校验失败</AlertTitle>
              <AlertDescription>{formError}</AlertDescription>
            </Alert>
          ) : null}
          {createMutation.isError ? (
            <DataPlatformErrorState error={createMutation.error} />
          ) : null}
          <form className="mt-4" onSubmit={submitCreate}>
            <FieldGroup>
              <div className="grid gap-4 md:grid-cols-2">
                <TextField
                  id="automation-key"
                  label="计划标识"
                  onChange={(policyKey) => setForm((current) => ({ ...current, policyKey }))}
                  value={form.policyKey}
                />
                <TextField
                  id="automation-name"
                  label="名称"
                  onChange={(name) => setForm((current) => ({ ...current, name }))}
                  value={form.name}
                />
                <TextField
                  id="automation-asset"
                  label="目标数据资产标识"
                  onChange={(assetKey) => setForm((current) => ({ ...current, assetKey }))}
                  value={form.assetKey}
                />
                <TextField
                  id="automation-reason"
                  label="创建原因"
                  onChange={(reason) => setForm((current) => ({ ...current, reason }))}
                  value={form.reason}
                />
              </div>
              <div className="grid gap-4 lg:grid-cols-3">
                <PolicySelect
                  id="automation-trigger"
                  label="触发方式"
                  onChange={(triggerType) =>
                    setForm((current) => ({ ...current, triggerType }))
                  }
                  options={["once", "cron", "interval", "market_calendar", "asset_release"]}
                  value={form.triggerType}
                />
                <PolicySelect
                  id="automation-selection"
                  label="范围选择模式"
                  onChange={(selectionMode) =>
                    setForm((current) => ({ ...current, selectionMode }))
                  }
                  options={["incremental", "range", "partitions", "replay"]}
                  value={form.selectionMode}
                />
                <PolicySelect
                  id="automation-target"
                  label="执行目标"
                  onChange={(runTarget) =>
                    setForm((current) => ({ ...current, runTarget }))
                  }
                  options={[
                    "end_to_end",
                    "materialize_only",
                    "check_only",
                    "publish_existing",
                  ]}
                  value={form.runTarget}
                />
              </div>
              <Field>
                <FieldLabel htmlFor="automation-trigger-config">触发配置 JSON</FieldLabel>
                <FieldDescription>内容随触发方式变化，提交时由系统做最终校验。</FieldDescription>
                <Textarea
                  id="automation-trigger-config"
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      triggerConfig: event.target.value,
                    }))
                  }
                  rows={5}
                  value={form.triggerConfig}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="automation-scope">数据范围 JSON</FieldLabel>
                <FieldDescription>
                  只填写要处理的数据范围，不要混入触发方式或执行目标。
                </FieldDescription>
                <Textarea
                  id="automation-scope"
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      scopeTemplate: event.target.value,
                    }))
                  }
                  rows={5}
                  value={form.scopeTemplate}
                />
              </Field>
              <Button disabled={createMutation.isPending} type="submit">
                {createMutation.isPending ? "正在创建" : "创建草稿"}
              </Button>
            </FieldGroup>
          </form>
        </CardContent>
      </Card>
    </DataPlatformWorkspaceFrame>
  );
}

function PullMode({ children, title }: { children: string; title: string }) {
  return (
    <div className="rounded-lg border bg-muted/20 p-4">
      <p className="font-medium">{title}</p>
      <p className="mt-1 text-sm text-muted-foreground">{children}</p>
    </div>
  );
}

function TextField({
  id,
  label,
  onChange,
  value,
}: {
  id: string;
  label: string;
  onChange: (value: string) => void;
  value: string;
}) {
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Input id={id} onChange={(event) => onChange(event.target.value)} required value={value} />
    </Field>
  );
}

function PolicySelect({
  id,
  label,
  onChange,
  options,
  value,
}: {
  id: string;
  label: string;
  onChange: (value: string) => void;
  options: string[];
  value: string;
}) {
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Select onValueChange={onChange} value={value}>
        <SelectTrigger id={id}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            {options.map((option) => (
              <SelectItem key={option} value={option}>
                {dataPlatformValueLabel(option)}
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
    </Field>
  );
}

function parseJsonObject(value: string, label: string): Record<string, unknown> {
  const parsed = JSON.parse(value) as unknown;
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error(`${label}必须是 JSON 对象。`);
  }
  return parsed as Record<string, unknown>;
}
