"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { type FormEvent, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { DatePicker } from "@/components/ui/date-picker";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { createRequestId } from "@/lib/api/core";
import { addResearchEvidence, fetchResearchEvidence, fetchResearchEvidencePage, type EvidenceInput, type ResearchEvidence as Evidence } from "@/lib/api/research-judgments";
import { fetchResearchReferences } from "@/lib/api/research-projects";
import { formatChinaDateTime } from "@/lib/time";

import { ReferenceLink } from "./research-references";

export type JudgmentAccess = { id: string; token: string; owner: string; canManage: boolean };
export const evidenceKey = ({ id, owner }: JudgmentAccess) => ["research-evidence", owner, id];
const directions = { support: "支持", oppose: "反对" };
export const evidenceCategories = { fact: "事实", inference: "推测", opinion: "观点", question: "待验证问题" };
const sourceStates = { available: "来源可用", unverified: "来源待核对", unavailable: "来源不可用", withdrawn: "来源已撤回" };

export function ResearchEvidence({ access, focused }: { access: JudgmentAccess; focused?: string }) {
  const client = useQueryClient();
  const { id, token, canManage } = access;
  const [cursor, setCursor] = useState("");
  const [adding, setAdding] = useState(false);
  const [notice, setNotice] = useState("");
  const key = evidenceKey(access);
  const query = useQuery({
    queryKey: [...key, focused ? "single" : "page", focused ?? cursor],
    queryFn: async ({ signal }) => focused
      ? { items: [await fetchResearchEvidence(token, id, focused, signal)], next_cursor: null }
      : fetchResearchEvidencePage(token, id, cursor, signal),
    retry: false,
  });
  const page = query.isError ? undefined : query.data;

  return (
    <Card id="evidence" className="scroll-mt-32">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <CardTitle asChild><h2>研究证据</h2></CardTitle>
          </div>
          <div className="flex flex-wrap gap-2">
            {focused ? <Button asChild variant="outline"><Link href={`/research/projects/${id}#evidence`}>查看全部证据</Link></Button> : null}
            <Button variant="outline" disabled={query.isFetching} onClick={() => void query.refetch()}>刷新证据</Button>
            {canManage ? (
              <Dialog open={adding} onOpenChange={setAdding}>
                <DialogTrigger asChild><Button>登记证据</Button></DialogTrigger>
                <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
                  <DialogHeader>
                    <DialogTitle>登记研究证据</DialogTitle>
                    <DialogDescription>可得时间沿用来源记录。</DialogDescription>
                  </DialogHeader>
                  <EvidenceForm access={access} onSaved={(item) => {
                    setAdding(false);
                    setCursor("");
                    setNotice(`已登记「${item.title}」。`);
                    void client.invalidateQueries({ queryKey: key });
                  }} />
                </DialogContent>
              </Dialog>
            ) : null}
          </div>
        </div>
      </CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {notice ? <p role="status" className="text-sm">{notice}</p> : null}
        {query.isPending ? <LoadingState>正在读取研究证据</LoadingState> : null}
        {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
        {page && page.items.length === 0 ? <EmptyState title="暂无研究证据">从已核对的材料或固定量化结果登记证据。</EmptyState> : null}
        {page?.items.length ? (
          <div className="grid gap-5 lg:grid-cols-2">
            {(["support", "oppose", "question"] as const).map((kind) => {
              const items = page.items.filter((item) => kind === "question"
                ? item.category === "question"
                : item.category !== "question" && item.direction === kind);
              const title = kind === "question" ? "待验证问题" : `${directions[kind]}证据`;
              if (focused && !items.length) return null;
              return (
                <section key={kind} aria-label={title} className="min-w-0">
                  <h3 className="text-sm font-semibold">{title}</h3>
                  {items.length ? <ul className="divide-y">{items.map((item) => <EvidenceItem key={item.id} item={item} />)}</ul>
                    : <p className="py-2 text-sm text-muted-foreground">本页暂无{title}</p>}
                </section>
              );
            })}
          </div>
        ) : null}
        {page && !focused && (cursor || page.next_cursor) ? <Pager cursor={cursor} next={page.next_cursor} onChange={setCursor} disabled={query.isFetching} /> : null}
      </CardContent>
    </Card>
  );
}

function EvidenceItem({ item }: { item: Evidence }) {
  return (
    <li className="flex min-w-0 flex-col gap-2 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <h4 className="break-words font-medium">{item.title}</h4>
        <Badge variant="secondary">{evidenceCategories[item.category]}</Badge>
        <Badge variant={item.source.state === "available" ? "outline" : "destructive"}>{sourceStates[item.source.state]}</Badge>
      </div>
      <p className="whitespace-pre-wrap break-words text-sm">{item.statement}</p>
      <p className="break-words text-sm text-muted-foreground">
        来源：{item.source.title} · 可得于 {formatChinaDateTime(item.source.known_at)}
        {item.effective_on ? ` · 证据对应日期 ${item.effective_on}` : ""}
      </p>
      {item.source.state === "available" ? <div><ReferenceLink reference={item.source} /></div> : null}
      <details className="text-sm text-muted-foreground">
        <summary className="cursor-pointer">研究资料引用编号</summary>
        <code className="select-all break-all">{item.id}</code>
      </details>
    </li>
  );
}

function EvidenceForm({ access, onSaved }: { access: JudgmentAccess; onSaved: (item: Evidence) => void }) {
  const { id, token, owner } = access;
  const [cursor, setCursor] = useState("");
  const [reference, setReference] = useState("");
  const [effectiveOn, setEffectiveOn] = useState("");
  const [key] = useState(createRequestId);
  const source = useQuery({
    queryKey: ["research-references", owner, id, cursor],
    queryFn: ({ signal }) => fetchResearchReferences(token, id, cursor, signal),
    retry: false,
  });
  const command = useMutation({ mutationFn: (input: EvidenceInput) => addResearchEvidence(token, id, input, key), onSuccess: onSaved });
  const available = source.isError ? [] : source.data?.items.filter((item) => item.state === "available") ?? [];

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const direction = fields.get("direction");
    const category = fields.get("category");
    if (!available.some((item) => item.id === reference) || (direction !== "support" && direction !== "oppose")
      || (category !== "fact" && category !== "inference" && category !== "opinion" && category !== "question")) return;
    command.mutate({
      reference_id: reference, direction, category, title: String(fields.get("title") ?? ""),
      statement: String(fields.get("statement") ?? ""), effective_on: effectiveOn || null,
    });
  }

  return (
    <form onSubmit={submit} className="flex min-w-0 flex-col gap-4">
      <FieldGroup className="gap-4">
        <Field>
          <FieldLabel htmlFor="evidence-source">来源引用</FieldLabel>
          <Select value={reference} onValueChange={setReference} disabled={!available.length || command.isPending} required>
            <SelectTrigger id="evidence-source" className="w-full"><SelectValue placeholder="选择已核对的引用" /></SelectTrigger>
            <SelectContent><SelectGroup>{available.map((item) => <SelectItem value={item.id} key={item.id}>{item.title}</SelectItem>)}</SelectGroup></SelectContent>
          </Select>
          {source.isPending ? <p className="text-sm text-muted-foreground" role="status">正在读取引用</p> : null}
          {source.isError ? <ApiErrorAlert error={source.error} onRetry={() => void source.refetch()} /> : null}
          {source.data && !available.length ? <p className="text-sm text-muted-foreground">本页没有可用引用。可翻页或先到材料区核对引用。</p> : null}
          {source.data && (cursor || source.data.next_cursor) ? <Pager cursor={cursor} next={source.data.next_cursor} onChange={(value) => {
            setReference("");
            setCursor(value);
          }} disabled={command.isPending || source.isFetching} /> : null}
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field><FieldLabel htmlFor="evidence-direction">证据方向</FieldLabel>
            <Select name="direction" defaultValue="support" disabled={command.isPending}>
              <SelectTrigger id="evidence-direction" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup><SelectItem value="support">支持</SelectItem><SelectItem value="oppose">反对</SelectItem></SelectGroup></SelectContent>
            </Select>
          </Field>
          <Field><FieldLabel htmlFor="evidence-category">证据类型</FieldLabel>
            <Select name="category" defaultValue="fact" disabled={command.isPending}>
              <SelectTrigger id="evidence-category" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{Object.entries(evidenceCategories).map(([value, label]) =>
                <SelectItem key={value} value={value}>{label}</SelectItem>)}</SelectGroup></SelectContent>
            </Select>
          </Field>
        </div>
        <Field><FieldLabel htmlFor="evidence-title">证据标题</FieldLabel>
          <Input id="evidence-title" name="title" required maxLength={160} disabled={command.isPending} /></Field>
        <Field><FieldLabel htmlFor="evidence-statement">证据说明</FieldLabel>
          <Textarea id="evidence-statement" name="statement" required maxLength={1000} disabled={command.isPending} /></Field>
        <Field><FieldLabel htmlFor="evidence-effective">证据对应日期（可选）</FieldLabel>
          <DatePicker id="evidence-effective" aria-label="证据对应日期（可选）" value={effectiveOn} onChange={setEffectiveOn} disabled={command.isPending} />
        </Field>
      </FieldGroup>
      {command.isError ? <ApiErrorAlert error={command.error} /> : null}
      <Button type="submit" className="w-fit" disabled={command.isPending || !available.some((item) => item.id === reference)}>
        {command.isPending ? "正在保存" : "保存证据"}
      </Button>
    </form>
  );
}
