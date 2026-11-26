"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { type FormEvent, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { DatePicker } from "@/components/ui/date-picker";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { createRequestId } from "@/lib/api/core";
import {
  createResearchHypothesis, falsifyResearchHypothesis, fetchResearchEvidencePage, fetchResearchHypotheses,
  fetchResearchHypothesis, supersedeResearchHypothesis, type ResearchHypothesis,
} from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { evidenceKey, type JudgmentAccess } from "./research-evidence";

const statuses = { active: "有效", expired: "已到期", falsified: "已证伪", superseded: "已取代" };
const actionLabels = { create: "新建假设", supersede: "取代此版本", falsify: "证伪此版本" };
const hypothesisKey = ({ owner, id }: JudgmentAccess) => ["research-hypotheses", owner, id];
const descriptions = {
  create: "填写可检验的陈述、期限与证伪条件。",
  supersede: "新版本将独立保存，原版本保留陈述、依据和处置历史。",
  falsify: "登记触发证伪的证据和理由，原版本将保留在历史中。",
};
type Action = { kind: "create" } | { kind: "supersede" | "falsify"; version: ResearchHypothesis };

export function ResearchHypotheses({ access, focused }: { access: JudgmentAccess; focused?: string }) {
  const { id, token, canManage } = access;
  const [cursor, setCursor] = useState("");
  const [notice, setNotice] = useState("");
  const query = useQuery({
    queryKey: [...hypothesisKey(access), focused ? "single" : "page", focused ?? cursor],
    queryFn: async ({ signal }) => focused
      ? { items: [await fetchResearchHypothesis(token, id, focused, signal)], next_cursor: null }
      : fetchResearchHypotheses(token, id, cursor, signal),
    retry: false,
  });
  const page = query.isError ? undefined : query.data;
  function saved(item: ResearchHypothesis) {
    setNotice(`「${item.title}」第 ${item.version} 版已保存。`);
  }

  return (
    <Card id="hypotheses" className="scroll-mt-32">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <CardTitle asChild><h2>研究假设</h2></CardTitle>
            <CardDescription>记录检验期限、证伪条件和每次判断的依据。</CardDescription>
          </div>
          <div className="flex flex-wrap gap-2">
            {focused ? <Button asChild variant="outline"><Link href={`/research/projects/${id}#hypotheses`}>查看全部假设</Link></Button> : null}
            <Button variant="outline" disabled={query.isFetching} onClick={() => void query.refetch()}>刷新假设</Button>
            {canManage ? <HypothesisDialog access={access} action={{ kind: "create" }} onSaved={(item) => {
              setCursor("");
              saved(item);
            }} /> : null}
          </div>
        </div>
      </CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {notice ? <p role="status" className="text-sm">{notice}</p> : null}
        {query.isPending ? <LoadingState>正在读取研究假设</LoadingState> : null}
        {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
        {page && !page.items.length ? <EmptyState title="暂无研究假设">可以先记录假设，再补充检验依据。</EmptyState> : null}
        {page?.items.length ? <ul className="divide-y">{page.items.map((item) => (
          <HypothesisItem key={item.id} access={access} item={item} onSaved={saved} />
        ))}</ul> : null}
        {page && !focused && (cursor || page.next_cursor) ? <Pager cursor={cursor} next={page.next_cursor} onChange={setCursor} disabled={query.isFetching} /> : null}
      </CardContent>
    </Card>
  );
}

function HypothesisItem({ access, item, onSaved }: {
  access: JudgmentAccess; item: ResearchHypothesis; onSaved: (item: ResearchHypothesis) => void;
}) {
  const base = `/research/projects/${access.id}`;
  const canDispose = access.canManage && (item.status === "active" || item.status === "expired");
  return (
    <li className="flex min-w-0 flex-col gap-3 py-4">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="break-words font-semibold">{item.title}</h3>
        <Badge variant="outline">第 {item.version} 版</Badge>
        <Badge variant={item.status === "falsified" ? "destructive" : "secondary"}>{statuses[item.status]}</Badge>
      </div>
      <p className="whitespace-pre-wrap break-words text-sm">{item.statement}</p>
      <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
        <div className="min-w-0"><dt className="text-muted-foreground">证伪条件</dt><dd className="whitespace-pre-wrap break-words">{item.falsification}</dd></div>
        <div><dt className="text-muted-foreground">检验期限</dt><dd>{item.expires_on} 日末（北京时间）</dd>
          {item.expired_at ? <dd>到期于 {formatChinaDateTime(item.expired_at)}</dd> : null}</div>
        {item.disposal_reason ? <div className="min-w-0 sm:col-span-2">
          <dt className="text-muted-foreground">处置原因 · {formatChinaDateTime(item.disposed_at)}</dt>
          <dd className="whitespace-pre-wrap break-words">{item.disposal_reason}</dd>
        </div> : null}
      </dl>
      <div className="flex flex-wrap gap-2">
        {item.basis_evidence_id ? <Button asChild size="sm" variant="outline"><Link href={`${base}?evidence=${item.basis_evidence_id}#evidence`}>查看版本依据</Link></Button> : null}
        {item.disposal_evidence_id ? <Button asChild size="sm" variant="outline"><Link href={`${base}?evidence=${item.disposal_evidence_id}#evidence`}>查看处置依据</Link></Button> : null}
        {item.predecessor_id ? <Button asChild size="sm" variant="outline"><Link href={`${base}?hypothesis=${item.predecessor_id}#hypotheses`}>查看上一版</Link></Button> : null}
        {item.successor_id ? <Button asChild size="sm" variant="outline"><Link href={`${base}?hypothesis=${item.successor_id}#hypotheses`}>查看后继版</Link></Button> : null}
        {canDispose ? <>
          <HypothesisDialog access={access} action={{ kind: "supersede", version: item }} onSaved={onSaved} />
          <HypothesisDialog access={access} action={{ kind: "falsify", version: item }} onSaved={onSaved} />
        </> : null}
      </div>
    </li>
  );
}

function HypothesisDialog({ access, action, onSaved }: {
  access: JudgmentAccess; action: Action; onSaved: (item: ResearchHypothesis) => void;
}) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const label = actionLabels[action.kind];
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size={action.kind === "create" ? "default" : "sm"} variant={action.kind === "create" ? "default" : "outline"}>{label}</Button>
      </DialogTrigger>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <DialogHeader><DialogTitle>{label}</DialogTitle><DialogDescription>{descriptions[action.kind]}</DialogDescription></DialogHeader>
        <HypothesisForm access={access} action={action} onSaved={(item) => {
          setOpen(false);
          onSaved(item);
          void client.invalidateQueries({ queryKey: hypothesisKey(access) });
        }} />
      </DialogContent>
    </Dialog>
  );
}

function HypothesisForm({ access, action, onSaved }: {
  access: JudgmentAccess; action: Action; onSaved: (item: ResearchHypothesis) => void;
}) {
  const { id, token } = access;
  const previous = action.kind !== "create" ? action.version : undefined;
  const [deadline, setDeadline] = useState("");
  const [evidence, setEvidence] = useState("");
  const [cursor, setCursor] = useState("");
  const [key] = useState(createRequestId);
  const source = useQuery({
    queryKey: [...evidenceKey(access), "page", cursor],
    queryFn: ({ signal }) => fetchResearchEvidencePage(token, id, cursor, signal),
    retry: false,
  });
  const available = source.isError ? [] : source.data?.items.filter((item) => item.source.state === "available") ?? [];
  const evidenceId = available.some((item) => item.id === evidence) ? evidence : null;
  const changesDefinition = action.kind !== "falsify";
  const canSave = (!changesDefinition || Boolean(deadline)) && (action.kind === "create" || Boolean(evidenceId));
  const command = useMutation({
    mutationFn: (fields: FormData) => {
      const reason = String(fields.get("reason") ?? "");
      if (action.kind === "falsify" && evidenceId) {
        return falsifyResearchHypothesis(token, id, action.version.id, { reason, evidence_id: evidenceId });
      }
      const definition = {
        title: String(fields.get("title") ?? ""),
        statement: String(fields.get("statement") ?? ""),
        falsification: String(fields.get("falsification") ?? ""),
        expires_on: deadline,
        basis_evidence_id: evidenceId,
      };
      if (action.kind === "supersede" && evidenceId) {
        return supersedeResearchHypothesis(token, id, action.version.id, { ...definition, reason, basis_evidence_id: evidenceId }, key);
      }
      return createResearchHypothesis(token, id, definition, key);
    },
    onSuccess: onSaved,
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (canSave) command.mutate(new FormData(event.currentTarget));
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <FieldGroup className="gap-4">
        {changesDefinition ? <>
          <Field><FieldLabel htmlFor="hypothesis-title">假设标题</FieldLabel>
            <Input id="hypothesis-title" name="title" defaultValue={previous?.title} required maxLength={160} disabled={command.isPending} /></Field>
          <Field><FieldLabel htmlFor="hypothesis-statement">假设陈述</FieldLabel>
            <Textarea id="hypothesis-statement" name="statement" defaultValue={previous?.statement} required maxLength={1000} disabled={command.isPending} /></Field>
          <Field><FieldLabel htmlFor="hypothesis-condition">证伪条件</FieldLabel>
            <Textarea id="hypothesis-condition" name="falsification" defaultValue={previous?.falsification} required maxLength={1000} disabled={command.isPending} /></Field>
          <Field><FieldLabel htmlFor="hypothesis-end">检验期限（北京时间日末）</FieldLabel>
            <DatePicker id="hypothesis-end" aria-label="检验期限（北京时间日末）" value={deadline} onChange={setDeadline} disabled={command.isPending} /></Field>
        </> : null}
        <Field>
          <FieldLabel htmlFor="hypothesis-evidence">{action.kind === "create" ? "版本依据（可选）" : "处置依据"}</FieldLabel>
          <Select value={evidence} onValueChange={setEvidence} disabled={!available.length || command.isPending} required={action.kind !== "create"}>
            <SelectTrigger id="hypothesis-evidence" className="w-full"><SelectValue placeholder="选择来源可用的证据" /></SelectTrigger>
            <SelectContent><SelectGroup>
              {action.kind === "create" ? <SelectItem value="none">暂不登记依据</SelectItem> : null}
              {available.map((item) => <SelectItem value={item.id} key={item.id}>{item.direction === "support" ? "支持" : "反对"} · {item.title}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
          {source.isPending ? <p className="text-sm text-muted-foreground" role="status">正在读取证据</p> : null}
          {source.isError ? <ApiErrorAlert error={source.error} onRetry={() => void source.refetch()} /> : null}
          {source.data && !available.length ? <p className="text-sm text-muted-foreground">本页没有来源可用的证据。可以翻页或先登记证据。</p> : null}
          {source.data && (cursor || source.data.next_cursor) ? <Pager cursor={cursor} next={source.data.next_cursor} onChange={(value) => {
            setEvidence("");
            setCursor(value);
          }} disabled={command.isPending || source.isFetching} /> : null}
        </Field>
        {action.kind !== "create" ? <Field><FieldLabel htmlFor="hypothesis-reason">处置原因</FieldLabel>
          <Textarea id="hypothesis-reason" name="reason" required maxLength={1000} disabled={command.isPending} /></Field> : null}
      </FieldGroup>
      {command.isError ? <ApiErrorAlert error={command.error} /> : null}
      <Button type="submit" variant={action.kind === "falsify" ? "destructive" : "default"} className="w-fit" disabled={command.isPending || !canSave}>
        {command.isPending ? "正在保存" : action.kind === "falsify" ? "确认已证伪" : "保存假设"}
      </Button>
    </form>
  );
}
