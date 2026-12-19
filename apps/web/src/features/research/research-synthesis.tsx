"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState, type ReactNode } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  fetchConclusion, fetchConclusions, fetchEvent, fetchEvents, invalidateConclusion, reviewConclusion, reviewEvent,
  type Conclusion, type ConclusionDetail, type EventDetail, type EvidenceLevelFilter, type EvidenceLocator,
} from "@/lib/api/research-synthesis";
import { formatChinaDateTime } from "@/lib/time";

import type { JudgmentAccess } from "./research-evidence";
import { evidenceLevelLabels } from "./research-evidence-levels";
import { DraftConclusion, DraftEvent, eventTypes, ResearchReviewDialog } from "./research-synthesis-forms";
import { ValidationPlanSummary } from "./research-validation-plan";

const statuses = { pending: "待人工复核", approved: "已批准", rejected: "已拒绝", superseded: "已取代", invalidated: "已失效" };
const states: Record<EvidenceLocator["source_state"], string> = {
  available: "来源可用", unverified: "来源待核对", unavailable: "来源不可用", withdrawn: "来源已撤回",
};
const base = (id: string) => `/research/projects/${id}`;
const conclusionLink = (id: string, item: string) => `${base(id)}?conclusion=${item}#conclusions`;
const eventLink = (id: string, item: string) => `${base(id)}?event=${item}#events`;

export function ResearchConclusions({ access, focused }: { access: JudgmentAccess; focused?: string }) {
  const { id, owner, token, canManage } = access;
  const filterId = useId();
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [level, setLevel] = useState<EvidenceLevelFilter | undefined>();
  const router = useRouter();
  const client = useQueryClient();
  const key = ["research-conclusions", owner, id];
  const list = useQuery({
    queryKey: [...key, "page", cursor, level],
    queryFn: ({ signal }) => fetchConclusions(token, id, cursor, signal, level), enabled: !focused, retry: false,
  });
  const selected = useQuery({
    queryKey: [...key, "detail", focused],
    queryFn: ({ signal }) => fetchConclusion(token, id, focused ?? "", signal), enabled: Boolean(focused), retry: false, gcTime: 0,
  });
  const current = focused ? selected : list;
  const refresh = () => void client.invalidateQueries({ queryKey: key });
  const open = (item: string) => { refresh(); router.push(conclusionLink(id, item)); };
  const page = !focused && !list.isError ? list.data : undefined;
  const detail = focused && !selected.isError ? selected.data : undefined;
  return (
    <SynthesisCard id="conclusions" title="研究结论" description="按版本查看正反证据、适用范围与人工复核记录。"
      actions={<>
        {focused ? <Button asChild variant="outline"><Link href={`${base(id)}#conclusions`}>查看全部结论</Link></Button> : null}
        <Button variant="outline" disabled={current.isFetching} onClick={() => void current.refetch()}>刷新结论</Button>
        {canManage && !focused ? <DraftConclusion access={access} onSaved={open} /> : null}
      </>}>
      {!focused ? <Field className="max-w-xs">
        <FieldLabel htmlFor={filterId}>证据层次筛选</FieldLabel>
        <Select value={level ?? "all"} onValueChange={(value) => {
          setLevel(value === "all" ? undefined : value as EvidenceLevelFilter);
          setCursor("");
        }}>
          <SelectTrigger id={filterId} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>
            <SelectItem value="all">全部层次</SelectItem>
            {Object.entries(evidenceLevelLabels).map(([value, label]) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
            <SelectItem value="unclassified">待分级</SelectItem>
          </SelectGroup></SelectContent>
        </Select>
      </Field> : null}
      {current.isPending ? <LoadingState>正在读取结论</LoadingState> : null}
      {current.isError ? <ApiErrorAlert error={current.error} onRetry={() => void current.refetch()} /> : null}
      {page && !page.items.length ? <EmptyState title={level ? "该层次暂无结论" : "暂无研究结论"}>
        {level ? "可切换筛选查看其他层次。" : "先登记假设版本与正反证据，再起草结论。"}
      </EmptyState> : null}
      {page?.items.length ? <ul className="divide-y">{page.items.map((item) => (
        <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
          <ConclusionHeading item={item} />
          <Button asChild size="sm" variant="outline"><Link href={conclusionLink(id, item.id)}>查看结论</Link></Button>
        </li>
      ))}</ul> : null}
      {page && (cursor || page.next_cursor) ? <Pager label="研究结论" path={cursorPath} next={page.next_cursor} onChange={setCursor} disabled={list.isFetching} /> : null}
      {detail ? <ConclusionRead access={access} item={detail} refresh={refresh} open={open} /> : null}
    </SynthesisCard>
  );
}

function ConclusionHeading({ item }: { item: Conclusion }) {
  return <InlineGroup>
    <h3 className="break-words font-semibold">{item.title}</h3>
    <Badge variant="outline">第 {item.version} 版</Badge>
    <Badge variant="outline">{item.evidence_level ? evidenceLevelLabels[item.evidence_level] : "待分级"}</Badge>
    <Badge variant="secondary">{statuses[item.status]}</Badge>
  </InlineGroup>;
}

function ConclusionRead({ access, item, refresh, open }: {
  access: JudgmentAccess; item: ConclusionDetail; refresh: () => void; open: (id: string) => void;
}) {
  const { id, token, canManage } = access;
  return (
    <ContentLayout>
      <ConclusionHeading item={item} />
      <p className="whitespace-pre-wrap break-words text-sm">{item.summary}</p>
      <FactGrid columns={2} className="gap-3 text-sm">
        <div className="min-w-0"><dt className="text-muted-foreground">适用范围</dt><dd className="whitespace-pre-wrap break-words">{item.scope}</dd></div>
        <div className="min-w-0"><dt className="text-muted-foreground">失效条件</dt><dd className="whitespace-pre-wrap break-words">{item.invalidation_condition}</dd></div>
      </FactGrid>
      {item.validation_plan ? <ValidationPlanSummary plan={item.validation_plan} /> : null}
      <InlineGroup align="stretch">
        <Button asChild size="sm" variant="outline"><Link href={`${base(id)}?hypothesis=${item.hypothesis_id}#hypotheses`}>查看假设版本</Link></Button>
        {item.predecessor_id ? <Button asChild size="sm" variant="outline"><Link href={conclusionLink(id, item.predecessor_id)}>查看上一版结论</Link></Button> : null}
        {item.successor_id ? <Button asChild size="sm" variant="outline"><Link href={conclusionLink(id, item.successor_id)}>查看后继结论</Link></Button> : null}
        {item.superseded_by_id && item.superseded_by_id !== item.successor_id ? <Button asChild size="sm" variant="outline"><Link href={conclusionLink(id, item.superseded_by_id)}>查看取代版本</Link></Button> : null}
      </InlineGroup>
      <EvidenceLocators id={id} entries={item.evidence} />
      <Blockers items={item.review_blockers} />
      <ReviewRecord review={item.review} />
      {item.invalidated_at ? <p className="whitespace-pre-wrap break-words text-sm">失效于 {formatChinaDateTime(item.invalidated_at)} · {item.invalidation_reason}</p> : null}
      {item.superseded_at ? <p className="text-sm">取代于 {formatChinaDateTime(item.superseded_at)}</p> : null}
      {canManage ? <InlineGroup align="stretch">
        {item.status === "pending" ? <>
          <ResearchReviewDialog label="批准结论" disabled={Boolean(item.review_blockers.length)}
            save={(reason) => reviewConclusion(token, id, item.id, { decision: "approved", reason })} onSaved={refresh} />
          <ResearchReviewDialog label="拒绝结论"
            save={(reason) => reviewConclusion(token, id, item.id, { decision: "rejected", reason })} onSaved={refresh} />
        </> : null}
        {item.status === "approved" ? <ResearchReviewDialog label="登记失效"
          save={(reason) => invalidateConclusion(token, id, item.id, reason)} onSaved={refresh} /> : null}
        {item.status !== "pending" && !item.successor_id ? <DraftConclusion access={access} previous={item} onSaved={open} /> : null}
      </InlineGroup> : null}
    </ContentLayout>
  );
}

export function ResearchEvents({ access, focused }: { access: JudgmentAccess; focused?: string }) {
  const { id, owner, token, canManage } = access;
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const router = useRouter();
  const client = useQueryClient();
  const key = ["research-events", owner, id];
  const list = useQuery({
    queryKey: [...key, "page", cursor], queryFn: ({ signal }) => fetchEvents(token, id, cursor, signal),
    enabled: !focused, retry: false,
  });
  const selected = useQuery({
    queryKey: [...key, "detail", focused], queryFn: ({ signal }) => fetchEvent(token, id, focused ?? "", signal),
    enabled: Boolean(focused), retry: false, gcTime: 0,
  });
  const current = focused ? selected : list;
  const refresh = () => void client.invalidateQueries({ queryKey: key });
  const page = !focused && !list.isError ? list.data : undefined;
  const detail = focused && !selected.isError ? selected.data : undefined;
  return (
    <SynthesisCard id="events" title="待研判事件" description="记录事件来源和研究判断，逐条复核。"
      actions={<>
        {focused ? <Button asChild variant="outline"><Link href={`${base(id)}#events`}>查看全部事件</Link></Button> : null}
        <Button variant="outline" disabled={current.isFetching} onClick={() => void current.refetch()}>刷新事件</Button>
        {canManage && !focused ? <DraftEvent access={access} onSaved={(item) => { refresh(); router.push(eventLink(id, item)); }} /> : null}
      </>}>
      {current.isPending ? <LoadingState>正在读取事件候选</LoadingState> : null}
      {current.isError ? <ApiErrorAlert error={current.error} onRetry={() => void current.refetch()} /> : null}
      {page && !page.items.length ? <EmptyState title="暂无事件候选">可从项目已登记的事实证据起草候选。</EmptyState> : null}
      {page?.items.length ? <ul className="divide-y">{page.items.map((item) => (
        <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
          <InlineGroup>
            <h3 className="break-words font-semibold">{item.title}</h3>
            <Badge variant="outline">{eventTypes[item.event_type]}</Badge><Badge variant="secondary">{statuses[item.status]}</Badge>
          </InlineGroup>
          <Button asChild size="sm" variant="outline"><Link href={eventLink(id, item.id)}>查看候选</Link></Button>
        </li>
      ))}</ul> : null}
      {page && (cursor || page.next_cursor) ? <Pager label="研究事件" path={cursorPath} next={page.next_cursor} onChange={setCursor} disabled={list.isFetching} /> : null}
      {detail ? <EventRead access={access} item={detail} refresh={refresh} /> : null}
    </SynthesisCard>
  );
}

function EventRead({ access, item, refresh }: { access: JudgmentAccess; item: EventDetail; refresh: () => void }) {
  const stockLabel = useStockLabel();
  return (
    <ContentLayout>
      <InlineGroup>
        <h3 className="break-words font-semibold">{item.title}</h3>
        <Badge variant="outline">{eventTypes[item.event_type]}</Badge><Badge variant="secondary">{statuses[item.status]}</Badge>
      </InlineGroup>
      <FactGrid columns={2} className="gap-3 text-sm">
        <div className="min-w-0"><dt className="text-muted-foreground">涉及对象</dt><dd className="break-words">{item.entities.map((code) => stockLabel(code)).join("、")}</dd></div>
        <div><dt className="text-muted-foreground">发布日期与可得时间</dt><dd>{item.published_on} 发布 · {formatChinaDateTime(item.available_at)} 可得</dd></div>
      </FactGrid>
      <EvidenceLocators id={access.id} entries={item.facts} facts />
      {item.assessment ? <div><h4 className="text-sm font-medium">人工研判</h4><p className="whitespace-pre-wrap break-words text-sm">{item.assessment}</p></div> : null}
      <Blockers items={item.review_blockers} />
      <ReviewRecord review={item.review} />
      {access.canManage && item.status === "pending" ? <InlineGroup align="stretch">
        <ResearchReviewDialog label="批准事件候选" disabled={Boolean(item.review_blockers.length)} onSaved={refresh}
          save={(reason) => reviewEvent(access.token, access.id, item.id, { decision: "approved", reason })} />
        <ResearchReviewDialog label="拒绝事件候选" onSaved={refresh}
          save={(reason) => reviewEvent(access.token, access.id, item.id, { decision: "rejected", reason })} />
      </InlineGroup> : null}
    </ContentLayout>
  );
}

function EvidenceLocators({ id, entries, facts }: { id: string; entries: EvidenceLocator[]; facts?: boolean }) {
  return <div className="min-w-0">
    <h4 className="text-sm font-medium">{facts ? "来源事实" : "正反证据"}</h4>
    <ul className="divide-y">{entries.map((entry) => (
      <li key={entry.id} className="flex min-w-0 flex-wrap items-center gap-2 py-2 text-sm">
        <Link className="min-w-0 break-words font-medium underline underline-offset-4"
          href={`${base(id)}?evidence=${entry.id}#evidence`}>
          {facts ? "" : entry.direction === "support" ? "支持 · " : "反对 · "}{entry.title}
        </Link>
        <Badge variant={entry.source_state === "available" ? "outline" : "destructive"}>{states[entry.source_state]}</Badge>
        <span className="text-muted-foreground">可得于 {formatChinaDateTime(entry.known_at)}</span>
        {entry.run_id ? <Link className="underline underline-offset-4"
          href={`/tasks/runs?runId=${entry.run_id}#run-detail`}>查看固定运行</Link> : null}
        {entry.backtest ? <p className="basis-full text-muted-foreground">
          {entry.backtest.market_policy === "archived_sse_main_v1" ? "真实归档行情回测" : "合成行情回测"} · {entry.backtest.start} 至 {entry.backtest.end}（不含）
        </p> : null}
        {facts ? <p className="basis-full whitespace-pre-wrap break-words">{entry.statement}</p> : null}
      </li>
    ))}</ul>
  </div>;
}

function Blockers({ items }: { items: string[] }) {
  return items.length ? <Alert variant="destructive">
    <AlertTitle>依据需复核</AlertTitle>
    <AlertDescription><ul className="list-disc pl-4">{items.map((item, index) => <li key={`${index}-${item}`} className="break-words">{item}</li>)}</ul></AlertDescription>
  </Alert> : null;
}

function ReviewRecord({ review }: { review: Conclusion["review"] }) {
  return review ? <p className="whitespace-pre-wrap break-words text-sm">
    人工{statuses[review.decision]} · {formatChinaDateTime(review.reviewed_at)} · {review.reason}
  </p> : null;
}

function SynthesisCard({ id, title, description, actions, children }: {
  id: string; title: string; description: string; actions: ReactNode; children: ReactNode;
}) {
  return <Card id={id} className="scroll-mt-32">
    <CardHeader>
      <InlineGroup justify="between" spacing="default">
        <div className="min-w-0"><CardTitle asChild><h2>{title}</h2></CardTitle><CardDescription>{description}</CardDescription></div>
        <InlineGroup align="stretch">{actions}</InlineGroup>
      </InlineGroup>
    </CardHeader>
    <CardContent layout="stack">{children}</CardContent>
  </Card>;
}
