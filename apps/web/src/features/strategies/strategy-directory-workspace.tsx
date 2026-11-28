"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { ApiClientError } from "@/lib/api/core";
import { fetchStrategyDirectory, registerStrategyVersion, setStrategyAvailability, type StrategyVersion } from "@/lib/api/strategy-versions";

import { AutomationPlansPanel } from "./automation-plans-panel";
import { ModelDecisionPanel } from "./model-decision-panel";
import { StrategyApplicationHistory } from "./strategy-application-history";
import { StrategyEvidencePanel } from "./strategy-evidence-panel";
import { StrategyExecutionPanel } from "./strategy-execution-panel";
import { TradingEdgeSimulator } from "./trading-edge-simulator";

export function StrategyDirectoryWorkspace({ focusPlan, showAutomation = false }: {
  focusPlan?: string; showAutomation?: boolean;
}) {
  const { accessToken, user } = useSession();
  const openPlans = showAutomation || Boolean(focusPlan);
  return (
    <PageStack>
      <PageHeader title="策略目录与版本" actions={accessToken && user ? <>
        <Button asChild variant="outline"><Link href="/quant/strategy-boards">策略看板</Link></Button>
        <Button asChild variant="outline"><Link href="/quant/routing">策略路由</Link></Button>
        <Button asChild variant="outline"><Link href="/research/projects">交易优势研究</Link></Button>
        <TradingEdgeSimulator key={user.id} token={accessToken} owner={user.id} />
      </> : null} />
      {accessToken && user ? <>
        {openPlans && <AutomationPlansPanel key={`${user.id}:${focusPlan ?? ""}`}
          token={accessToken} owner={user.id}
          canManage={user.roles.some((role) => ["admin", "operator", "researcher"].includes(role))}
          initiallyExpanded focusPlan={focusPlan} />}
        <Directory key={user.id} token={accessToken} owner={user.id} showPlans={!openPlans} />
      </> : (
        <LoginRequiredState>登录后查看本人策略版本。</LoginRequiredState>
      )}
    </PageStack>
  );
}

function Directory({ token, owner, showPlans }: { token: string; owner: string; showPlans: boolean }) {
  const client = useQueryClient();
  const [offset, setOffset] = useState(0);
  const [editing, setEditing] = useState("");
  const [modelVersion, selectModelVersion] = useState("");
  const [selected, setSelected] = useState("");
  const [notice, setNotice] = useState("");
  const key = ["strategy-directory", owner];
  const query = useQuery({
    queryKey: [...key, offset],
    queryFn: ({ signal }) => fetchStrategyDirectory(token, offset, signal),
    staleTime: 0,
    gcTime: 0,
    retry: false,
  });
  const command = useMutation({
    mutationFn: (action: { artifact: string } | { version: StrategyVersion }) => (
      "artifact" in action
        ? registerStrategyVersion(token, action.artifact)
        : setStrategyAvailability(token, action.version)
    ),
    onSuccess: async (result, action) => {
      if ("artifact" in action) {
        setSelected("");
        setOffset(0);
        setNotice("已登记固定策略版本。");
      } else {
        setNotice(result.enabled ? "已启用策略版本。" : "已禁用策略版本。");
      }
      await client.invalidateQueries({ queryKey: key });
    },
    onError: async (error) => {
      if (error instanceof ApiClientError && error.status === 409) {
        await client.invalidateQueries({ queryKey: key });
      }
    },
  });
  if (query.isPending) return <LoadingState>正在读取策略目录</LoadingState>;
  if (query.isError) return <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  const directory = query.data;
  const model = directory.items.find((item) => item.id === modelVersion);
  const choice = directory.packages.find((item) => item.artifact_id === selected);
  const active = directory.can_manage ? directory.items.find((item) => item.id === editing && item.available) : undefined;

  return (
    <>
      {directory.catalog_issue || directory.rejected_packages ? (
        <Alert>
          <AlertTitle>部分策略制品不可用</AlertTitle>
          <AlertDescription>
            <p>{directory.catalog_issue ?? `${directory.rejected_packages} 个制品未通过摘要或源码环境校验。`}</p>
            <Button variant="outline" size="sm" disabled={query.isFetching} onClick={() => void query.refetch()}>重新核对制品</Button>
          </AlertDescription>
        </Alert>
      ) : null}
      {directory.can_manage ? (
        <Card>
          <CardHeader><CardTitle>登记策略版本</CardTitle></CardHeader>
          <CardContent>
            {directory.packages.length ? (
              <form className="flex min-w-0 flex-col gap-4" onSubmit={(event) => {
                event.preventDefault();
                if (choice && !command.isPending) {
                  setNotice("");
                  command.mutate({ artifact: choice.artifact_id });
                }
              }}>
                <FieldGroup className="max-w-xl">
                  <Field>
                    <FieldLabel htmlFor="managed-strategy-artifact">受管策略制品</FieldLabel>
                    <Select value={choice?.artifact_id ?? ""} onValueChange={setSelected} disabled={command.isPending}>
                      <SelectTrigger id="managed-strategy-artifact" className="w-full"><SelectValue placeholder="选择已验真的制品" /></SelectTrigger>
                      <SelectContent><SelectGroup>{directory.packages.map((item) => (
                        <SelectItem key={item.artifact_id} value={item.artifact_id}>
                          {item.receipt.package.title} · {item.receipt.package.version} · {item.artifact_id.slice(7, 15)}
                        </SelectItem>
                      ))}</SelectGroup></SelectContent>
                    </Select>
                  </Field>
                </FieldGroup>
                {choice ? <StrategyIdentity version={choice} /> : null}
                <Button type="submit" className="w-fit" disabled={!choice || command.isPending}>登记所选版本</Button>
              </form>
            ) : (
              <EmptyState title="暂无可登记的制品" action={<Button variant="outline" disabled={query.isFetching} onClick={() => void query.refetch()}>刷新受管制品</Button>}>
                {directory.catalog_configured ? "请由管理员核对受管目录或安装策略制品。" : "请由管理员配置受管目录并安装策略制品。"}
              </EmptyState>
            )}
          </CardContent>
        </Card>
      ) : <Alert><AlertTitle>当前账号仅可查看本人版本</AlertTitle><AlertDescription>登记与启停需要研究员、操作员或管理员权限。</AlertDescription></Alert>}
      {notice ? <p role="status" className="text-sm text-muted-foreground">{notice}</p> : null}
      {command.isError ? <ApiErrorAlert error={command.error} /> : null}
      <section aria-label="我的策略版本" className="flex min-w-0 flex-col gap-3">
        <h2 className="text-lg font-semibold">我的策略版本</h2>
        {!directory.items.length ? <EmptyState title="暂无本人策略版本">有权限时可从受管制品登记固定版本。</EmptyState> : null}
        <div className="grid min-w-0 gap-4 xl:grid-cols-2">
          {directory.items.map((item) => (
            <Card className="min-w-0" key={item.id}>
              <CardHeader className="flex flex-wrap items-start justify-between gap-2">
                <CardTitle className="break-words">{item.receipt.package.title} · {item.receipt.package.version}</CardTitle>
                <Badge variant={item.available ? "default" : "secondary"}>
                  {!item.enabled ? "已禁用" : item.available ? "可用" : "制品不可用"}
                </Badge>
              </CardHeader>
              <CardContent className="flex min-w-0 flex-col gap-4">
                <StrategyIdentity version={item} />
                {item.enabled && !item.available ? <p className="text-sm text-muted-foreground">请核对受管制品与源码环境。</p> : null}
                {directory.can_manage && item.available ? (
                  <Button type="button" className="w-fit" id={`apply-strategy-${item.id}`}
                    aria-label={`配置执行 ${item.receipt.package.name} ${item.receipt.package.version}`}
                    aria-expanded={active?.id === item.id}
                    onClick={() => setEditing(item.id)}>
                    配置执行
                  </Button>
                ) : null}
                <Button type="button" variant="outline" className="w-fit"
                  id={`model-strategy-${item.id}`}
                  aria-label={`管理模型 ${item.receipt.package.name} ${item.receipt.package.version}`}
                  aria-expanded={model?.id === item.id} onClick={() => selectModelVersion(item.id)}>
                  管理模型
                </Button>
                <StrategyEvidencePanel token={token} owner={owner} version={{ id: item.id, ...item.receipt.package }} />
                {directory.can_manage ? (
                  <Button type="button" variant="outline" className="w-fit" disabled={command.isPending}
                    aria-label={`${item.enabled ? "禁用" : "启用"} ${item.receipt.package.name} ${item.receipt.package.version}`}
                    onClick={() => { setNotice(""); command.mutate({ version: item }); }}>
                    {item.enabled ? "禁用版本" : "启用版本"}
                  </Button>
                ) : null}
              </CardContent>
            </Card>
          ))}
        </div>
        {offset || directory.next_offset !== null ? (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" disabled={!offset} onClick={() => setOffset(0)}>返回首页</Button>
            <Button variant="outline" disabled={directory.next_offset === null} onClick={() => setOffset(directory.next_offset ?? 0)}>下一页</Button>
          </div>
        ) : null}
      </section>
      {model ? (
        <ModelDecisionPanel key={model.id} token={token} owner={owner} id={model.id}
          title={model.receipt.package.title} canManage={directory.can_manage} onClose={() => {
            selectModelVersion("");
            document.getElementById(`model-strategy-${model.id}`)?.focus();
          }} />
      ) : null}
      {active ? (
        <StrategyExecutionPanel key={`${active.id}:${active.revision}`} token={token} owner={owner}
          version={active} onClose={() => {
            setEditing("");
            document.getElementById(`apply-strategy-${active.id}`)?.focus();
          }} />
      ) : null}
      <StrategyApplicationHistory token={token} owner={owner} canDispatch={directory.can_manage} />
      {showPlans && <AutomationPlansPanel token={token} owner={owner} canManage={directory.can_manage} />}
    </>
  );
}

function StrategyIdentity({ version }: { version: Pick<StrategyVersion, "artifact_id" | "receipt"> }) {
  const { package: metadata, reference, source_identity: environment } = version.receipt;
  const params = Object.entries(metadata.parameter_defaults);
  return (
    <dl className="grid min-w-0 gap-3 text-sm sm:grid-cols-2">
      <Fact label="策略标识">{metadata.name}</Fact>
      <Fact label="入口函数">{metadata.entry}</Fact>
      <Fact label="Dataset 名称">{metadata.dataset_names.join("、")}</Fact>
      <Fact label="参数默认值">{params.length ? params.map(([key, value]) => `${key} = ${JSON.stringify(value)}`).join("，") : "无参数"}</Fact>
      <Fact label="代码摘要">{metadata.source_hash}</Fact>
      <Fact label="运行环境">{environment}</Fact>
      <Fact label="制品编号">{version.artifact_id}</Fact>
      <Fact label="技术引用摘要">{reference.reference_hash}</Fact>
    </dl>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="min-w-0"><dt className="text-muted-foreground">{label}</dt><dd className="break-all">{children}</dd></div>;
}
