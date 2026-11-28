"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Pager } from "@/components/ui/cursor-pager";
import { DatePicker } from "@/components/ui/date-picker";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { createRequestId } from "@/lib/api/core";
import { fetchResearchEvidencePage, fetchResearchHypotheses } from "@/lib/api/research-judgments";
import { addConclusion, addEvent, type Conclusion, type EventInput } from "@/lib/api/research-synthesis";

import { evidenceKey, type JudgmentAccess } from "./research-evidence";
import { evidenceLevelLabels, evidenceLevelScope, type ResearchEvidenceLevel } from "./research-evidence-levels";

export const eventTypes: Record<EventInput["event_type"], string> = {
  EARNINGS: "业绩", ORDER_DEMAND: "订单与需求", CAPEX: "资本开支",
  PRODUCT_TECH: "产品与技术", POLICY_REGULATION: "政策与监管",
  FINANCING_MA: "融资与并购", GOVERNANCE: "公司治理", LEGAL_RISK: "法律风险", SUPPLY_CHAIN: "供应链",
};

function EvidencePicker({ access, facts, chosen, setChosen, disabled }: {
  access: JudgmentAccess; facts?: boolean; chosen: string[]; setChosen: (value: string[]) => void; disabled: boolean;
}) {
  const [cursor, setCursor] = useState("");
  const limit = facts ? 6 : 8;
  const query = useQuery({
    queryKey: [...evidenceKey(access), "page", cursor],
    queryFn: ({ signal }) => fetchResearchEvidencePage(access.token, access.id, cursor, signal),
    retry: false,
  });
  const entries = query.isError ? [] : query.data?.items.filter((item) => !facts || item.category === "fact") ?? [];
  return (
    <FieldSet className="min-w-0 gap-2">
      <FieldLegend variant="label">{facts ? "来源事实" : "正反证据"}</FieldLegend>
      <p className="text-sm text-muted-foreground">
        {facts ? "选择已登记为事实的证据。" : "至少选择一条支持和一条反对证据。"} 已选 {chosen.length}/{limit}。
      </p>
      {query.isPending ? <LoadingState>正在读取证据</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.data && !entries.length ? <p className="text-sm text-muted-foreground">本页暂无可选证据。</p> : null}
      {entries.map((item) => {
        const checked = chosen.includes(item.id);
        return (
          <Field key={item.id} orientation="horizontal" className="items-start gap-2">
            <Checkbox id={`synthesis-proof-${item.id}`} checked={checked}
              disabled={disabled || (!checked && chosen.length >= limit)}
              onCheckedChange={(value) => setChosen(value === true ? [...chosen, item.id] : chosen.filter((id) => id !== item.id))}
            />
            <FieldLabel htmlFor={`synthesis-proof-${item.id}`} className="block min-w-0 break-words">
              {facts ? "" : item.direction === "support" ? "支持 · " : "反对 · "}
              {item.title}{item.source.state === "available" ? "" : "（来源不可用）"}
            </FieldLabel>
          </Field>
        );
      })}
      {query.data && (cursor || query.data.next_cursor) ? <Pager cursor={cursor} next={query.data.next_cursor} onChange={setCursor} disabled={disabled || query.isFetching} /> : null}
    </FieldSet>
  );
}

function HypothesisPicker({ access, selected, onSelect, disabled }: {
  access: JudgmentAccess; selected: string; onSelect: (value: string) => void; disabled: boolean;
}) {
  const [cursor, setCursor] = useState("");
  const query = useQuery({
    queryKey: ["research-hypotheses", access.owner, access.id, "page", cursor],
    queryFn: ({ signal }) => fetchResearchHypotheses(access.token, access.id, cursor, signal),
    retry: false,
  });
  const items = query.isError ? [] : query.data?.items ?? [];
  return (
    <Field>
      <FieldLabel htmlFor="conclusion-hypothesis">假设版本</FieldLabel>
      <Select value={selected} onValueChange={onSelect} disabled={disabled || !items.length}>
        <SelectTrigger id="conclusion-hypothesis" className="w-full"><SelectValue placeholder="选择项目中的假设版本" /></SelectTrigger>
        <SelectContent><SelectGroup>{items.map((item) => (
          <SelectItem value={item.id} key={item.id}>{item.title} · 第 {item.version} 版{item.status === "active" ? "" : "（已失效）"}</SelectItem>
        ))}</SelectGroup></SelectContent>
      </Select>
      {query.isPending ? <LoadingState>正在读取假设版本</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.data && !items.length ? <p className="text-sm text-muted-foreground">先在项目的研究假设区登记一个版本。</p> : null}
      {query.data && (cursor || query.data.next_cursor) ? <Pager cursor={cursor} next={query.data.next_cursor} disabled={disabled || query.isFetching} onChange={(next) => {
        onSelect("");
        setCursor(next);
      }} /> : null}
    </Field>
  );
}

export function DraftConclusion({ access, previous, onSaved }: {
  access: JudgmentAccess; previous?: Conclusion; onSaved: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button variant={previous ? "outline" : "default"}>{previous ? "起草后继版本" : "起草结论"}</Button></DialogTrigger>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{previous ? "起草后继版本" : "起草研究结论"}</DialogTitle>
          <DialogDescription>后继版本获批后才取代前次获批版本。</DialogDescription>
        </DialogHeader>
        <ConclusionForm access={access} previous={previous} onSaved={(id) => { setOpen(false); onSaved(id); }} />
      </DialogContent>
    </Dialog>
  );
}

function ConclusionForm({ access, previous, onSaved }: {
  access: JudgmentAccess; previous?: Conclusion; onSaved: (id: string) => void;
}) {
  const [hypothesis, setHypothesis] = useState("");
  const [proof, setProof] = useState<string[]>(previous?.evidence_ids ?? []);
  const [level, setLevel] = useState<ResearchEvidenceLevel | "">(previous?.evidence_level ?? "");
  const [key] = useState(createRequestId);
  const mutation = useMutation({
    mutationFn: (values: FormData) => addConclusion(access.token, access.id, {
      title: String(values.get("title")), summary: String(values.get("summary")), scope: String(values.get("scope")),
      invalidation_condition: String(values.get("condition")), predecessor_id: previous?.id,
      hypothesis_id: hypothesis, evidence_ids: proof,
      ...(level ? { evidence_level: level } : {}),
    }, key),
    onSuccess: (value) => onSaved(value.id),
  });
  const disabled = mutation.isPending;
  const ready = Boolean(level && hypothesis) && proof.length >= 2;
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (ready) mutation.mutate(new FormData(event.currentTarget));
  }
  return (
    <form className="flex flex-col gap-4" onSubmit={submit}>
      <FieldGroup className="gap-4">
        <Field><FieldLabel htmlFor="conclusion-title">结论标题</FieldLabel>
          <Input id="conclusion-title" name="title" required maxLength={160} disabled={disabled} defaultValue={previous?.title} /></Field>
        <Field>
          <FieldLabel htmlFor="conclusion-evidence-level">证据层次</FieldLabel>
          <Select value={level || "none"} disabled={disabled} onValueChange={(value) => setLevel(value === "none" ? "" : value as ResearchEvidenceLevel)}>
            <SelectTrigger id="conclusion-evidence-level" aria-describedby="conclusion-level-help" className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              <SelectItem value="none">选择证据层次</SelectItem>
              {Object.entries(evidenceLevelLabels).map(([value, label]) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
          <FieldDescription id="conclusion-level-help">{level ? evidenceLevelScope[level] : "请按证据实际覆盖的研究阶段选择。"}</FieldDescription>
        </Field>
        <Field><FieldLabel htmlFor="conclusion-summary">结论陈述</FieldLabel>
          <Textarea id="conclusion-summary" name="summary" required maxLength={1000} disabled={disabled} defaultValue={previous?.summary} /></Field>
        <Field><FieldLabel htmlFor="conclusion-scope">适用范围</FieldLabel>
          <Textarea id="conclusion-scope" name="scope" required maxLength={1000} disabled={disabled} defaultValue={previous?.scope} /></Field>
        <Field><FieldLabel htmlFor="conclusion-condition">失效条件</FieldLabel>
          <Textarea id="conclusion-condition" name="condition" required maxLength={1000} disabled={disabled} defaultValue={previous?.invalidation_condition} /></Field>
        <HypothesisPicker access={access} selected={hypothesis} onSelect={setHypothesis} disabled={disabled} />
        <EvidencePicker access={access} chosen={proof} setChosen={setProof} disabled={disabled} />
      </FieldGroup>
      {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
      <Button className="w-fit" type="submit" disabled={disabled || !ready}>{disabled ? "保存中" : "保存待复核结论"}</Button>
    </form>
  );
}

export function DraftEvent({ access, onSaved }: { access: JudgmentAccess; onSaved: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button>登记事件候选</Button></DialogTrigger>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <DialogHeader><DialogTitle>登记事件候选</DialogTitle>
          <DialogDescription>登记后等待人工复核。</DialogDescription></DialogHeader>
        <EventForm access={access} onSaved={(id) => { setOpen(false); onSaved(id); }} />
      </DialogContent>
    </Dialog>
  );
}

function EventForm({ access, onSaved }: { access: JudgmentAccess; onSaved: (id: string) => void }) {
  const [type, setType] = useState<EventInput["event_type"] | "">("");
  const [published, setPublished] = useState("");
  const [facts, setFacts] = useState<string[]>([]);
  const [key] = useState(createRequestId);
  const mutation = useMutation({
    mutationFn: (input: EventInput) => addEvent(access.token, access.id, input, key),
    onSuccess: (value) => onSaved(value.id),
  });
  const disabled = mutation.isPending;
  const ready = Boolean(type && published && facts.length);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || !type) return;
    const fields = new FormData(event.currentTarget);
    mutation.mutate({
      title: String(fields.get("title")), event_type: type,
      entities: String(fields.get("entities")).split(/[、，,]/).map((value) => value.trim()).filter(Boolean),
      published_on: published, fact_ids: facts, assessment: String(fields.get("assessment")).trim() || null,
    });
  }
  return (
    <form className="flex flex-col gap-4" onSubmit={submit}>
      <FieldGroup className="gap-4">
        <Field><FieldLabel htmlFor="event-title">事件标题</FieldLabel>
          <Input id="event-title" name="title" required maxLength={160} disabled={disabled} /></Field>
        <Field><FieldLabel htmlFor="event-type">事件类型</FieldLabel>
          <Select value={type} onValueChange={(value) => setType(value as EventInput["event_type"])} disabled={disabled}>
            <SelectTrigger id="event-type" className="w-full"><SelectValue placeholder="选择事件类型" /></SelectTrigger>
            <SelectContent><SelectGroup>{Object.entries(eventTypes).map(([value, name]) => <SelectItem key={value} value={value}>{name}</SelectItem>)}</SelectGroup></SelectContent>
          </Select>
        </Field>
        <Field><FieldLabel htmlFor="event-entities">涉及对象（多个对象用逗号分隔）</FieldLabel>
          <Input id="event-entities" name="entities" required maxLength={400} disabled={disabled} /></Field>
        <Field><FieldLabel htmlFor="event-published">来源发布日期（北京时间）</FieldLabel>
          <DatePicker id="event-published" aria-label="来源发布日期（北京时间）" value={published} onChange={setPublished} disabled={disabled} /></Field>
        <EvidencePicker access={access} facts chosen={facts} setChosen={setFacts} disabled={disabled} />
        <Field><FieldLabel htmlFor="event-assessment">人工研判（可选）</FieldLabel>
          <Textarea id="event-assessment" name="assessment" maxLength={1000} disabled={disabled} /></Field>
      </FieldGroup>
      {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
      <Button type="submit" className="w-fit" disabled={disabled || !ready}>{disabled ? "保存中" : "保存待复核事件"}</Button>
    </form>
  );
}

export function ResearchReviewDialog({ label, save, onSaved, disabled }: {
  label: string; save: (reason: string) => Promise<unknown>; onSaved: () => void; disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const mutation = useMutation({
    mutationFn: save,
    onSuccess: () => {
      setOpen(false);
      onSaved();
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    mutation.mutate(String(new FormData(event.currentTarget).get("reason")));
  }
  return (
    <Dialog open={open} onOpenChange={(next) => {
      if (!mutation.isPending) {
        setOpen(next);
        if (next) mutation.reset();
      }
    }}>
      <DialogTrigger asChild><Button variant="outline" disabled={disabled}>{label}</Button></DialogTrigger>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <DialogHeader><DialogTitle>{label}</DialogTitle><DialogDescription>说明理由，保存本次人工处置。</DialogDescription></DialogHeader>
        <form className="flex flex-col gap-4" onSubmit={submit}>
          <FieldGroup><Field><FieldLabel htmlFor="synthesis-review-reason">处置理由</FieldLabel>
            <Textarea id="synthesis-review-reason" name="reason" required maxLength={1000} disabled={mutation.isPending} /></Field></FieldGroup>
          {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
          <Button type="submit" className="w-fit" disabled={mutation.isPending}>确认处置</Button>
        </form>
      </DialogContent>
    </Dialog>
  );
}
