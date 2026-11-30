"use client";

import { useInfiniteQuery, useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { revenueLabels } from "@/features/strategies/strategy-evidence-labels";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { createRequestId } from "@/lib/api/core";
import { fetchResearchHypotheses } from "@/lib/api/research-judgments";
import { createOpportunity, type OpportunityCreate, type ResearchDesk } from "@/lib/api/research-opportunities";
import { fetchResearchProjects } from "@/lib/api/research-projects";

import { Choice } from "./opportunity-choice";
import type { DailyAccess } from "./opportunity-labels";

export function NewOpportunity({ access, desk, project: initial, onSaved }: {
  access: DailyAccess; desk: ResearchDesk; project: string; onSaved: (id: string) => void;
}) {
  const field = useId();
  const [project, setProject] = useState(initial);
  const [hypothesis, setHypothesis] = useState("");
  const [strategy, setStrategy] = useState("");
  const [mechanism, setMechanism] = useState("");
  const [auxiliary, setAuxiliary] = useState<OpportunityCreate["primary"][]>([]);
  const [key, setKey] = useState(createRequestId);
  const projects = useInfiniteQuery({
    queryKey: ["daily-projects", access.owner], initialPageParam: "",
    queryFn: ({ pageParam, signal }) => fetchResearchProjects(access.token, pageParam, signal),
    getNextPageParam: (page) => page.next_cursor ?? undefined, retry: false,
  });
  const hypotheses = useInfiniteQuery({
    queryKey: ["daily-hypotheses", access.owner, project], initialPageParam: "",
    queryFn: ({ pageParam, signal }) => fetchResearchHypotheses(access.token, project, pageParam, signal),
    getNextPageParam: (page) => page.next_cursor ?? undefined, enabled: Boolean(project), retry: false,
  });
  const projectOptions = projects.data?.pages.flatMap((page) => page.items.map((item) => ({ id: item.id, label: item.title }))) ?? [];
  if (initial && !projectOptions.some((item) => item.id === initial)) projectOptions.unshift({ id: initial, label: "当前研究项目" });
  const activeHypotheses = hypotheses.data?.pages.flatMap((page) => page.items).filter((item) => item.status === "active") ?? [];
  const chosenHypothesis = activeHypotheses.find((item) => item.id === hypothesis);
  const chosen = desk.definitions.find((item) => item.code === strategy);
  let mechanisms = chosen ? desk.revenue_sources_by_family[chosen.family] : [];
  if (chosen?.code === "A1") mechanisms = ["information_repricing"];
  if (chosen?.code === "A2") mechanisms = ["enterprise_value_growth"];
  const save = useMutation({
    mutationFn: (command: OpportunityCreate) => createOpportunity(access.token, command, key),
    onSuccess: (result) => onSaved(result.id),
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!project || !chosenHypothesis || !chosen || !mechanisms.some((item) => item === mechanism) || save.isPending) return;
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) ?? "").trim();
    save.mutate({
      project_id: project, hypothesis_id: hypothesis, symbol: text("symbol").toUpperCase(),
      primary: chosen.code, auxiliary, revenue_source: mechanism as OpportunityCreate["revenue_source"],
      headline: text("headline"), confirmation_rule: text("confirmation"), counterargument: text("counterargument"),
      risk_price: text("risk"), feedback_sessions: Number(text("feedback")), holding_sessions: Number(text("holding")),
      exit_rule: text("exit"), planned_protection_arm: text("protection") || null,
    });
  }
  return <form className="flex flex-col gap-4" onSubmit={submit} onChange={() => setKey(createRequestId())}>
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      <Field><FieldLabel htmlFor={`${field}-project`}>研究项目</FieldLabel>
        <Choice id={`${field}-project`} value={project} placeholder="选择本人研究项目" options={projectOptions}
          onChange={(value) => { setProject(value); setHypothesis(""); setKey(createRequestId()); }} disabled={save.isPending} />
      </Field>
      <Field><FieldLabel htmlFor={`${field}-hypothesis`}>原始假设版本</FieldLabel>
        <Choice id={`${field}-hypothesis`} value={hypothesis} placeholder="选择仍有效的研究假设" disabled={!project || save.isPending}
          options={activeHypotheses.map((item) => ({ id: item.id, label: `${item.title} · 第 ${item.version} 版` }))}
          onChange={(value) => { setHypothesis(value); setKey(createRequestId()); }} />
      </Field>
      {chosenHypothesis && <p className="text-sm text-muted-foreground sm:col-span-2">
        证伪条件 · {chosenHypothesis.falsification}
      </p>}
      <Field><FieldLabel htmlFor={`${field}-symbol`}>证券代码</FieldLabel>
        <Input id={`${field}-symbol`} aria-describedby={`${field}-symbol-help`} name="symbol"
          placeholder="600000.SH" pattern="[0-9]{6}\.(SH|SZ|BJ|sh|sz|bj)" required disabled={save.isPending} />
        <FieldDescription id={`${field}-symbol-help`}>使用证券交易所后缀。</FieldDescription>
      </Field>
      <Field><FieldLabel htmlFor={`${field}-headline`}>机会名称</FieldLabel>
        <Input id={`${field}-headline`} name="headline" required maxLength={160} disabled={save.isPending} />
      </Field>
      <Field><FieldLabel htmlFor={`${field}-primary`}>主策略</FieldLabel>
        <Choice id={`${field}-primary`} value={strategy} placeholder="选择唯一主策略"
          options={desk.definitions.map((item) => ({ id: item.code, label: strategyLabel(item.code, item.title) }))}
          disabled={save.isPending} onChange={(value) => {
            setStrategy(value); setMechanism(""); setAuxiliary(auxiliary.filter((item) => item !== value)); setKey(createRequestId());
          }} />
      </Field>
      <Field><FieldLabel htmlFor={`${field}-mechanism`}>主要盈利机制</FieldLabel>
        <Choice id={`${field}-mechanism`} value={mechanism} placeholder="选择对应收益来源"
          options={mechanisms.map((item) => ({ id: item, label: revenueLabels[item] }))}
          onChange={(value) => { setMechanism(value); setKey(createRequestId()); }} disabled={!strategy || save.isPending} />
      </Field>
    </FieldGroup>
    {projects.isPending && <LoadingState>正在读取研究项目</LoadingState>}
    {project && hypotheses.isPending && <LoadingState>正在读取有效假设</LoadingState>}
    {projects.isError && <ApiErrorAlert error={projects.error} onRetry={() => void projects.refetch()} />}
    {hypotheses.isError && <ApiErrorAlert error={hypotheses.error} onRetry={() => void hypotheses.refetch()} />}
    {(projects.hasNextPage || hypotheses.hasNextPage || (project && hypotheses.data && !activeHypotheses.length)) && <div className="flex flex-wrap gap-2">
      {projects.hasNextPage && <Button type="button" size="sm" variant="outline" onClick={() => void projects.fetchNextPage()}>更多项目</Button>}
      {hypotheses.hasNextPage && <Button type="button" size="sm" variant="outline" onClick={() => void hypotheses.fetchNextPage()}>更多假设</Button>}
      {project && hypotheses.data && !activeHypotheses.length && <Button asChild size="sm" variant="outline">
        <Link href={`/research/projects/${project}#hypotheses`}>到项目登记假设</Link>
      </Button>}
    </div>}
    {strategy && <details>
      <summary className="cursor-pointer text-sm font-medium">辅助策略标签</summary>
      <FieldGroup className="mt-2 grid gap-2 sm:grid-cols-2">
        {desk.definitions.filter((item) => item.code !== strategy).map((item) => <Field key={item.code} orientation="horizontal" className="items-center">
          <Checkbox id={`${field}-aux-${item.code}`} checked={auxiliary.includes(item.code)}
            disabled={save.isPending} onCheckedChange={(checked) => {
              setAuxiliary(checked ? [...auxiliary, item.code] : auxiliary.filter((code) => code !== item.code));
              setKey(createRequestId());
            }} />
          <FieldLabel htmlFor={`${field}-aux-${item.code}`}>{strategyLabel(item.code, item.title)}</FieldLabel>
        </Field>)}
      </FieldGroup>
    </details>}
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      <Field><FieldLabel htmlFor={`${field}-confirmation`}>预设右侧确认规则</FieldLabel>
        <Textarea id={`${field}-confirmation`} name="confirmation" rows={2} required maxLength={1000} disabled={save.isPending} />
      </Field>
      <Field><FieldLabel htmlFor={`${field}-counterargument`}>反方解释</FieldLabel>
        <Textarea id={`${field}-counterargument`} name="counterargument" rows={2} required maxLength={1000} disabled={save.isPending} />
      </Field>
      <Field><FieldLabel htmlFor={`${field}-risk`}>初始风险参考价</FieldLabel>
        <Input id={`${field}-risk`} name="risk" type="number" min="0.0001" max="1000000" step="0.0001" required disabled={save.isPending} />
      </Field>
      <Field><FieldLabel htmlFor={`${field}-feedback`}>初期反馈窗口（交易日）</FieldLabel>
        <Input id={`${field}-feedback`} name="feedback" type="number" min={1} max={60} required disabled={save.isPending} />
      </Field>
      <Field><FieldLabel htmlFor={`${field}-holding`}>基准持有窗口（交易日）</FieldLabel>
        <Input id={`${field}-holding`} name="holding" type="number" min={1} max={500} required disabled={save.isPending} />
      </Field>
      <Field><FieldLabel htmlFor={`${field}-protection`}>预设退出组编码（可选）</FieldLabel>
        <Input id={`${field}-protection`} name="protection" maxLength={64} disabled={save.isPending} />
      </Field>
      <Field className="sm:col-span-2"><FieldLabel htmlFor={`${field}-exit`}>持有与退出规则</FieldLabel>
        <Textarea id={`${field}-exit`} name="exit" rows={2} required maxLength={1000} disabled={save.isPending} />
      </Field>
    </FieldGroup>
    {save.isError && <ApiErrorAlert error={save.error} />}
    <div><Button type="submit" disabled={!project || !hypothesis || !chosen || !mechanism || save.isPending}>
      {save.isPending ? "正在冻结…" : "登记并冻结证据卡"}
    </Button></div>
  </form>;
}
