"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { DataPlatformClient } from "@/lib/api/data-platform";

import { FactorEvaluationPanel } from "./factor-evaluation-panel";
import { FactorReadError } from "./factor-read-error";
import { FactorValuesPanel } from "./factor-values-panel";

export const factorInputsUrl = "/data/assets?item=cn_a_daily_bars&feature=inputs";
const editors = new Set(["admin", "operator", "researcher"]);
const readers = new Set([...editors, "viewer", "trader"]);

export function FactorDatasetWorkspace({ factor }: { factor: string }) {
  const { accessToken, user } = useSession();
  if (!accessToken || !user?.roles?.some((role) => readers.has(role))) return null;
  return (
    <FactorDatasetTabs
      key={JSON.stringify([user.id, factor])}
      token={accessToken}
      owner={user.id}
      factor={factor}
      canSubmit={user.roles.some((role) => editors.has(role))}
    />
  );
}

function FactorDatasetTabs({ token, owner, factor, canSubmit }: {
  token: string; owner: string; factor: string; canSubmit: boolean;
}) {
  const [configuration, setConfiguration] = useState("");
  const [tab, setTab] = useState("values");
  const configurations = useInfiniteQuery({
    queryKey: ["factor-evaluation-configurations", owner],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) => new DataPlatformClient(token).listInputConfigurations(pageParam, signal),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    staleTime: 0,
    retry: false,
  });
  const detail = useQuery({
    queryKey: ["factor-configuration-chart-fields", owner, configuration],
    queryFn: ({ signal }) => new DataPlatformClient(token).getInputConfiguration(configuration, signal),
    enabled: Boolean(configuration) && tab === "values",
    retry: false,
  });
  const items = configurations.data?.pages.flatMap((page) => page.items) ?? [];
  return (
    <Card className="min-w-0">
      <CardHeader><CardTitle>固定因子样本</CardTitle></CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-5">
        {configurations.isFetching && !configurations.isFetchingNextPage ? <LoadingState>正在读取冻结配置</LoadingState> : null}
        {configurations.isError ? <FactorReadError error={configurations.error} retry={() => void configurations.refetch()} /> : null}
        {configurations.isSuccess && !items.length ? (
          <EmptyState title="暂无冻结配置">在输入配置中选择当前因子并保存锁定的数据集。</EmptyState>
        ) : null}
        <FieldGroup>
          <Field className="min-w-0">
            <FieldLabel htmlFor="factor-configuration">冻结输入配置</FieldLabel>
            <Select value={configuration} onValueChange={setConfiguration} disabled={!items.length || configurations.isFetching || configurations.isError}>
              <SelectTrigger id="factor-configuration" className="w-full sm:max-w-md">
                <SelectValue placeholder="选择已保存的输入配置" />
              </SelectTrigger>
              <SelectContent><SelectGroup>{items.map((item) => (
                <SelectItem key={item.id} value={item.id}>{item.name} · {item.configuration_hash.slice(7, 15)}</SelectItem>
              ))}</SelectGroup></SelectContent>
            </Select>
            <div className="flex flex-wrap gap-2">
              <Button asChild variant="link" className="h-auto px-0"><Link href={factorInputsUrl}>管理冻结输入</Link></Button>
              {configurations.hasNextPage ? (
                <Button type="button" variant="link" className="h-auto" onClick={() => void configurations.fetchNextPage()} disabled={configurations.isFetchingNextPage}>加载更多配置</Button>
              ) : null}
            </div>
          </Field>
        </FieldGroup>
        <Tabs value={tab} onValueChange={setTab}>
          <TabsList aria-label="固定因子样本视图">
            <TabsTrigger value="values">因子值与覆盖</TabsTrigger>
            <TabsTrigger value="evaluate">固定评估</TabsTrigger>
          </TabsList>
          <TabsContent value="values">
            {configuration && !configurations.isError ? (
              <FactorValuesPanel key={configuration} token={token} owner={owner} configuration={configuration} factor={factor}
                availableFactors={detail.data?.dataset?.features ?? detail.data?.snapshot.selection.features ?? undefined} />
            ) : null}
          </TabsContent>
          <TabsContent value="evaluate" forceMount className="data-[state=inactive]:hidden">
            {canSubmit ? (
              <FactorEvaluationPanel active={tab === "evaluate"} token={token} owner={owner} configuration={configuration} factor={factor} />
            ) : (
              <p className="text-sm text-muted-foreground">当前账号仅可查看，提交评估需要研究或运行权限。</p>
            )}
          </TabsContent>
        </Tabs>
      </CardContent>
    </Card>
  );
}
