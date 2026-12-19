"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { fetchResearchReferences, setMaterialAvailability, withdrawResearchReference, type ResearchReference } from "@/lib/api/research-projects";
import { formatChinaDateTime } from "@/lib/time";

import { ResearchReferenceForm, researchOperationLabels } from "./research-reference-form";

const states: Record<ResearchReference["state"], string> = {
  unverified: "待人工核对", available: "可用", unavailable: "不可用", withdrawn: "已撤回",
};

export function ResearchReferences({ id, token, owner, canManage }: {
  id: string; token: string; owner: string; canManage: boolean;
}) {
  const client = useQueryClient();
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [adding, setAdding] = useState(false);
  const [withdrawing, setWithdrawing] = useState<ResearchReference>();
  const [status, setStatus] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const key = ["research-references", owner, id];
  const query = useQuery({
    queryKey: [...key, cursor],
    queryFn: ({ signal }) => fetchResearchReferences(token, id, cursor, signal),
    retry: false,
    gcTime: 0,
  });
  const change = useMutation({
    mutationFn: ({ reference, available }: { reference: ResearchReference; available?: boolean }) => (
      available === undefined ? withdrawResearchReference(token, id, reference.id)
        : setMaterialAvailability(token, id, reference.id, available)
    ),
    onSuccess: async (reference) => {
      setWithdrawing(undefined);
      setStatus(`已更新「${reference.title}」为${states[reference.state]}。`);
      await Promise.all([
        client.invalidateQueries({ queryKey: key }),
        client.invalidateQueries({ queryKey: ["research-evidence", owner, id] }),
      ]);
    },
  });
  const page = query.isError ? null : query.data;
  return (
    <Card id="references" className="scroll-mt-32">
      <CardHeader>
        <InlineGroup justify="between" spacing="default">
          <CardTitle asChild><h2 ref={heading} tabIndex={-1}>材料与量化引用</h2></CardTitle>
          <InlineGroup align="stretch">
            <Button type="button" variant="outline" disabled={query.isFetching} onClick={() => void query.refetch()}>
              刷新引用状态
            </Button>
            {canManage ? (
              <Button type="button" aria-expanded={adding} onClick={() => setAdding((value) => !value)}>
                {adding ? "关闭登记表单" : "登记引用"}
              </Button>
            ) : null}
          </InlineGroup>
        </InlineGroup>
      </CardHeader>
      <CardContent layout="stack">
        {adding && canManage ? <ResearchReferenceForm id={id} owner={owner} token={token} onSaved={() => {
          setAdding(false);
          setCursor("");
          setStatus("已登记研究引用。");
          void client.invalidateQueries({ queryKey: key });
        }} /> : null}
        {status ? <p className="text-sm" role="status">{status}</p> : null}
        {query.isPending ? <LoadingState>正在读取研究引用</LoadingState> : null}
        {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
        {change.isError && !withdrawing ? <ApiErrorAlert error={change.error} /> : null}
        {page && !page.items.length && !adding ? (
          <EmptyState title="暂无研究引用">{canManage ? "可登记外部定位链接或已保存的量化结果。" : "项目尚未登记材料或量化结果。"}</EmptyState>
        ) : null}
        {page?.items.length ? (
          <ul className="divide-y">
            {page.items.map((reference) => (
              <li key={reference.id} className="flex min-w-0 flex-col gap-2 py-4">
                <ReferenceSummary reference={reference} />
                <InlineGroup align="stretch">
                  <ReferenceLink reference={reference} />
                  {canManage && reference.state !== "withdrawn" ? <>
                    {reference.kind !== "quant" ? (
                      <Button type="button" size="sm" variant="outline" disabled={change.isPending} onClick={() => change.mutate({
                        reference, available: reference.state !== "available",
                      })}>
                        {reference.state === "available" ? "标记不可用" : "确认可用"}
                      </Button>
                    ) : null}
                    <Button type="button" size="sm" variant="outline" disabled={change.isPending} onClick={(event) => {
                      trigger.current = event.currentTarget;
                      change.reset();
                      setWithdrawing(reference);
                    }}>撤回引用</Button>
                  </> : null}
                </InlineGroup>
              </li>
            ))}
          </ul>
        ) : null}
        {page && (cursor || page.next_cursor) ? <Pager label="研究引用" path={cursorPath} next={page.next_cursor} onChange={setCursor} disabled={query.isFetching} /> : null}
      </CardContent>
      <Dialog open={Boolean(withdrawing)} onOpenChange={(open) => { if (!open && !change.isPending) setWithdrawing(undefined); }}>
        <DialogContent onCloseAutoFocus={(event) => {
          event.preventDefault();
          const previous = trigger.current;
          if (previous?.isConnected && !previous.disabled) previous.focus();
          else heading.current?.focus();
        }}>
          <DialogHeader>
            <DialogTitle>撤回研究引用</DialogTitle>
            <DialogDescription>「{withdrawing?.title}」将保留为已撤回记录，停止提供打开入口。</DialogDescription>
          </DialogHeader>
          {change.isError ? <ApiErrorAlert error={change.error} /> : null}
          <DialogFooter>
            <Button type="button" variant="outline" disabled={change.isPending} onClick={() => setWithdrawing(undefined)}>取消</Button>
            <Button type="button" variant="destructive" disabled={!withdrawing || change.isPending}
              onClick={() => withdrawing && change.mutate({ reference: withdrawing })}>确认撤回</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}

function ReferenceSummary({ reference }: { reference: ResearchReference }) {
  const typeLabel = reference.operation ? researchOperationLabels[reference.operation]
    : reference.kind === "zotero" ? "Zotero" : "Obsidian";
  return <>
    <InlineGroup>
      <h3 className="break-words font-semibold">{reference.title}</h3>
      <Badge variant={reference.state === "unavailable" ? "destructive" : "secondary"}>{states[reference.state]}</Badge>
    </InlineGroup>
    <p className="text-sm text-muted-foreground">{typeLabel} · 可得于 {formatChinaDateTime(reference.known_at)}</p>
    {reference.artifact_hash ? <p className="break-all text-xs text-muted-foreground">原生结果 {reference.artifact_hash}</p> : null}
    {reference.kind === "quant" && reference.state === "unavailable" ? <p className="text-sm">原量化结果或访问权限已变化。引用记录仍可追溯。</p> : null}
  </>;
}

export function ReferenceLink({ reference }: { reference: ResearchReference }) {
  if (reference.state === "withdrawn" || reference.state === "unavailable") return null;
  if (reference.uri) return <Button asChild variant="outline" size="sm"><a href={reference.uri}>打开原材料</a></Button>;
  if (!reference.run_id || !reference.operation) return null;
  const query = new URLSearchParams({ runId: reference.run_id, operation: reference.operation });
  return <Button asChild variant="outline" size="sm">
    <Link href={`/tasks/runs?${query}#run-detail`}>查看固定结果</Link>
  </Button>;
}
