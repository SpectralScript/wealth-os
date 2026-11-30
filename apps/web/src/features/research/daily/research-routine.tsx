"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { familyLabels } from "@/features/strategies/strategy-evidence-labels";
import { marketV5Label } from "@/features/market/market-mechanisms";
import { createRequestId } from "@/lib/api/core";
import { readRoutineHistory, recordRoutine, type ResearchDesk, type RoutinePhase } from "@/lib/api/research-opportunities";
import { formatChinaDateTime } from "@/lib/time";

import { routingExplanation, routingStatuses, type DailyAccess } from "./opportunity-labels";

const phases = {
  pre_open: { label: "盘前", task: "核对公告、已有假设和重大风险，记录是否出现新证伪。",
    links: [["查看研究事件", "/research/events"], ["核对现有假设", "/research/hypotheses"], ["查看市场风险", "/market/overview#market-risk-title"]] },
  intraday: { label: "盘中", task: "观察主线、异常波动和已有纸面头寸反馈，沿用已固定的规则。",
    links: [["查看盘中观察", "/market/overview#intraday"], ["查看持有队列", "#opportunity-queue"]] },
  post_close: { label: "盘后", task: "核对收盘状态和行业排名，记录待确认的机会或继续保持现金观察的理由。",
    links: [["查看策略路由", "/quant/routing"], ["查看机会队列", "#opportunity-queue"]] },
  weekly: { label: "每周", task: "复查产业逻辑、持有结果和优势健康度，记录规则纪律与异常衰减。",
    links: [["查看产业研究", "/research/projects"], ["查看估值与绩效", "/portfolio/performance"]] },
  monthly: { label: "每月", task: "更新财务和产业证据，安排独立的样本外、成本和参数实验。",
    links: [["查看研究证据", "/research/evidence"], ["查看实验与回测", "/quant/experiments"]] },
  quarterly: { label: "每季", task: "复核冻结策略版本和认证材料，登记需要验证的规则修改。",
    links: [["查看策略认证", "/quant/strategies"], ["查看决策复盘", "/reviews/decisions"]] },
} satisfies Record<RoutinePhase, { label: string; task: string; links: [string, string][] }>;

export function ResearchRoutine({ desk, access }: { desk: ResearchDesk; access: DailyAccess }) {
  const [tab, setTab] = useState<RoutinePhase>("post_close");
  const routine = desk.routine.find((row) => row.phase === tab);
  return <Card>
    <CardHeader><CardTitle asChild><h2>研究节奏</h2></CardTitle></CardHeader>
    <CardContent>
      <Tabs value={tab} onValueChange={(value) => setTab(value as RoutinePhase)}>
        <TabsList className="h-auto flex-wrap justify-start" aria-label="研究阶段">
          {Object.entries(phases).map(([phase, info]) => <TabsTrigger key={phase} value={phase}>{info.label}</TabsTrigger>)}
        </TabsList>
        <TabsContent value={tab} className="pt-3" key={tab}>
          <CardDescription>{phases[tab].task}</CardDescription>
          <div className="mt-3 flex flex-wrap gap-2">
            {phases[tab].links.map(([label, url]) => <Button key={url} asChild variant="outline" size="sm"><Link href={url}>{label}</Link></Button>)}
          </div>
          <RoutineNotes phase={tab} access={access} routine={routine} />
        </TabsContent>
      </Tabs>
    </CardContent>
  </Card>;
}

function RoutineNotes({ phase, access, routine }: {
  phase: RoutinePhase; access: DailyAccess; routine: ResearchDesk["routine"][number] | undefined;
}) {
  const client = useQueryClient();
  const [note, setNote] = useState("");
  const [requestId, setRequestId] = useState(createRequestId);
  const [history, setHistory] = useState(false);
  const [cursor, setCursor] = useState("");
  const key = ["research-routine", access.owner, phase];
  const results = useQuery({
    queryKey: [...key, cursor],
    queryFn: ({ signal }) => readRoutineHistory(access.token, phase, cursor, signal),
    enabled: history, retry: false,
  });
  const mutation = useMutation({
    mutationFn: () => recordRoutine(access.token, { phase, note: note.trim() }, requestId),
    onSuccess: () => {
      setNote("");
      setRequestId(createRequestId());
      void client.invalidateQueries({ queryKey: ["research-desk", access.owner] });
      void client.invalidateQueries({ queryKey: key });
    },
  });
  const latest = routine?.last_entry;
  return <div className="mt-4 flex flex-col gap-3">
    {latest ? <RoutineEntry item={latest} /> : <p className="text-sm text-muted-foreground">本周期尚无记录。</p>}
    {access.canManage && <form className="flex flex-col gap-3" onSubmit={(event) => {
      event.preventDefault();
      if (note.trim() && !mutation.isPending) mutation.mutate();
    }}>
      <FieldGroup><Field>
        <FieldLabel htmlFor={`research-routine-${phase}`}>本阶段记录</FieldLabel>
        <Textarea id={`research-routine-${phase}`} value={note} rows={2} maxLength={1000}
          disabled={mutation.isPending} onChange={(event) => { setNote(event.target.value); setRequestId(createRequestId()); }} />
      </Field></FieldGroup>
      <div><Button type="submit" size="sm" disabled={!note.trim() || mutation.isPending}>
        {mutation.isPending ? "正在保存…" : "记录当时结论"}
      </Button></div>
      {mutation.isError && <ApiErrorAlert error={mutation.error} />}
    </form>}
    <div><Button type="button" size="sm" variant="outline" aria-expanded={history}
      onClick={() => setHistory(!history)}>{history ? "收起历史" : "查看历史"}</Button></div>
    {history && <>
      {results.isPending && <LoadingState>正在读取本阶段记录</LoadingState>}
      {results.isError && <ApiErrorAlert error={results.error} onRetry={() => void results.refetch()} />}
      {results.data && results.data.items.length === 0 && <EmptyState title="暂无本阶段历史">已保存的记录会按时间显示。</EmptyState>}
      {results.data && <ul className="grid gap-3 text-sm">
        {results.data.items.map((item) => <li key={item.id}>
          <RoutineEntry item={item} />
        </li>)}
      </ul>}
      {results.data && (cursor || results.data.next_cursor) && <Pager cursor={cursor}
        next={results.data.next_cursor ?? null} onChange={setCursor} disabled={results.isFetching} />}
    </>}
  </div>;
}

function RoutineEntry({ item }: { item: NonNullable<ResearchDesk["routine"][number]["last_entry"]> }) {
  return <div className="flex flex-col gap-1 text-sm">
    <p className="text-muted-foreground">{formatChinaDateTime(item.recorded_at)} · {item.decision === "cash" ? "现金观察" : "继续研究"}</p>
    <p className="whitespace-pre-wrap break-words">{item.note}</p>
    <details>
      <summary className="w-fit cursor-pointer text-muted-foreground">当时的市场依据</summary>
      <p className="mt-1 text-muted-foreground">{item.market.trade_date ?? "待取得行情"} · {
        marketV5Label(item.market.environment)
      }</p>
      {item.reason && <p className="text-muted-foreground">{routingExplanation[item.reason]}</p>}
      {!!item.families?.length && <ul className="mt-2 grid gap-1 sm:grid-cols-2">
        {item.families.map((row) => <li key={row.family}>{familyLabels[row.family]} · {routingStatuses[row.status]}</li>)}
      </ul>}
    </details>
  </div>;
}
