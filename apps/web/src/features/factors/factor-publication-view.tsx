"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { SelectField } from "@/components/ui/select-field";
import { useSession } from "@/features/auth/session-context";
import { fetchFactorPublication, fetchFactorPublications } from "@/lib/api/factor-catalog";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { factorObjectLabels } from "./factor-catalog-query";
import { FactorReadError } from "./factor-read-error";

type Report = OpenApiSchemas["FactorPublicationDetail"];
type Kind = OpenApiSchemas["FactorPublicationSummary"]["kind"];
const chineseTime = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai", dateStyle: "medium", timeStyle: "short",
});

export function FactorPublicationView({ kind, definition, emptyTitle, label, children }: {
  kind: Kind;
  definition?: string;
  emptyTitle: string;
  label: string;
  children: (report: Report) => ReactNode;
}) {
  const { accessToken, user } = useSession();
  const [selected, setSelected] = useState("");
  const list = useQuery({
    queryKey: ["factor-publications", user?.id, kind, definition],
    queryFn: ({ signal }) => fetchFactorPublications(accessToken!, kind, definition, signal),
    enabled: Boolean(user && accessToken), retry: false, staleTime: 60_000,
  });
  const reports = list.data ?? [];
  const id = reports.find((report) => report.id === selected)?.id ?? reports[0]?.id;
  const result = useQuery({
    queryKey: ["factor-publication", user?.id, kind, id],
    queryFn: ({ signal }) => fetchFactorPublication(accessToken!, kind, id!, signal),
    enabled: Boolean(id && accessToken && user), retry: false, staleTime: 60_000,
  });
  if (list.isError) return <FactorReadError error={list.error} retry={() => void list.refetch()} />;
  if (list.isPending) return <LoadingState>正在读取发布目录</LoadingState>;
  const refresh = <Button type="button" size="sm" variant="outline" disabled={list.isFetching}
    onClick={() => void list.refetch()}>刷新发布</Button>;
  if (!id && kind === "monitoring") return <div className="flex flex-wrap items-center justify-between gap-2">
    <span className="text-sm text-muted-foreground">{emptyTitle}</span>{refresh}
  </div>;
  if (!id) return <EmptyState title={emptyTitle} action={refresh}>当前授权范围内尚无 Wealth Quant 发布记录。</EmptyState>;
  return <ContentLayout layout="grid">
    <Card variant="flat" density="compact"><CardContent className="flex flex-wrap items-end gap-2">
      <SelectField className="min-w-0 flex-1 sm:max-w-xl" label={label} value={id} onChange={setSelected}
        options={reports.map(({ id, scope, created_at }) => ({
          value: id,
          label: [
            factorObjectLabels[scope.object_type], `${scope.start} 至 ${scope.end}`,
            scope.horizon ? `${scope.horizon} 个交易日` : null, chineseTime.format(new Date(created_at)),
          ].filter(Boolean).join(" · "),
        }))} />
      {refresh}
    </CardContent></Card>
    {result.isError ? <FactorReadError error={result.error} retry={() => void result.refetch()} />
      : result.data ? children(result.data) : <LoadingState>正在读取已发布结果</LoadingState>}
  </ContentLayout>;
}
