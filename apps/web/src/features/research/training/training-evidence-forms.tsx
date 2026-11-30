"use client";

import { useInfiniteQuery, useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { SelectField } from "@/components/ui/select-field";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { ResearchJsonFields } from "@/features/research/research-json-fields";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { fetchHoldingStudies } from "@/lib/api/holding-research";
import { fetchResearchProjects } from "@/lib/api/research-projects";
import {
  completeTrainingMilestone, importTrainingCases, readTrainingAttempts,
  type TrainingImport, type TrainingMilestone, type TrainingOverview, type TrainingStage, type TrainingTrack,
} from "@/lib/api/research-training";
import { formatChinaDateTime } from "@/lib/time";

import { TrainingText } from "./training-fields";
import { outcomes, origins, type TrainingAccess } from "./training-labels";

type Source = NonNullable<TrainingMilestone["study"]>;

export function ImportTrainingCases({ access, project, onSaved }: { access: TrainingAccess; project: string; onSaved: () => void }) {
  const [source, setSource] = useState<Source | null>(null);
  const [contexts, setContexts] = useState("");
  const [error, setError] = useState("");
  const save = useMutation({
    mutationFn: (command: TrainingImport) => importTrainingCases(access.token, command), onSuccess: onSaved,
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!source || save.isPending) return;
    let items: TrainingImport["contexts"];
    try {
      items = contexts.trim() ? JSON.parse(contexts) : [];
      if (!Array.isArray(items) || items.length > 80) throw new Error();
    } catch {
      setError("请填写最多 80 条匿名材料组成的 JSON 数组。");
      return;
    }
    save.mutate({ ...source, contexts: items });
  }
  return <form className="flex flex-col gap-3" onSubmit={submit}>
    <TrainingSourceFields access={access} design="historical" initial={project} onChange={setSource} disabled={save.isPending} />
    <details className="text-sm">
      <summary className="cursor-pointer">补充形成时的匿名行业或事件材料（可选）</summary>
      <div className="mt-2 flex flex-col gap-2">
        <ResearchJsonFields label="匿名材料（JSON）" value={contexts} disabled={save.isPending}
          error={error} onChange={(value) => { setContexts(value); setError(""); }} onError={setError}
          help="每条包含候选编号 case_id、项目证据编号 evidence_id 和匿名摘要 anonymous_excerpt。摘要仅使用形成时可知内容，并隐藏证券、日期与后续结果。" />
        <Button type="button" variant="outline" size="sm" className="self-start" disabled={Boolean(contexts) || save.isPending}
          onClick={() => setContexts(JSON.stringify([{ case_id: "", evidence_id: "", anonymous_excerpt: "" }], null, 2))}>填入字段模板</Button>
      </div>
    </details>
    <p className="text-sm text-muted-foreground">未成交、失败及结果待观察的候选一起入库。已入库案例保留原始材料。</p>
    {save.isError && <ApiErrorAlert error={save.error} />}
    {save.data && <Alert><AlertDescription role="status">
      母集 {save.data.cohort_count} 项，本次入库 {save.data.added} 项。形成时材料为空的候选 {save.data.missing_context} 项。
    </AlertDescription></Alert>}
    <Button type="submit" className="self-start" disabled={!source || save.isPending}>{save.isPending ? "正在导入" : "导入全部候选"}</Button>
  </form>;
}

export function MilestoneForm({ access, info, stage, track, onSaved }: {
  access: TrainingAccess; info: TrainingOverview; stage: TrainingStage; track: TrainingTrack; onSaved: () => void;
}) {
  const id = useId();
  const [source, setSource] = useState<Source | null>(null);
  const [linked, setLinked] = useState<string[]>([]);
  const requiresAttempts = stage.code === "T2" || stage.code === "T5";
  const requiresStudy = stage.code === "T4" || stage.code === "T6";
  const completed = useInfiniteQuery({
    queryKey: ["training-milestone-attempts", access.owner, track.code, stage.code],
    queryFn: ({ pageParam, signal }) => readTrainingAttempts(access.token, {
      cursor: pageParam, state: "reviewed", origin: stage.code === "T5" ? "historical" : undefined,
    }, signal),
    initialPageParam: "", enabled: requiresAttempts, retry: false,
    getNextPageParam: (page) => page.next_cursor ?? undefined,
  });
  const matches = completed.data?.pages.flatMap((page) => page.items.filter((item) => item.strategy?.startsWith(track.code))) ?? [];
  const save = useMutation({
    mutationFn: (command: TrainingMilestone) => completeTrainingMilestone(access.token, command), onSuccess: onSaved,
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (save.isPending || (requiresStudy && !source) || (requiresAttempts && !linked.length)) return;
    const values = new FormData(event.currentTarget);
    save.mutate({ track: track.code, stage: stage.code, study: source, attempts: linked,
      submission: String(values.get("submission") ?? "").trim(),
      self_review: String(values.get("assessment") ?? "").trim(),
    });
  }
  return <form className="flex flex-col gap-3" onSubmit={submit}>
    <p className="text-sm text-muted-foreground">{stage.criterion}</p>
    <FieldGroup>
      <TrainingText label={stage.code === "T1" ? "盈利机制及适用环境" : "阶段成果"} name="submission" disabled={save.isPending} />
      <TrainingText label={stage.code === "T1" ? "反方观点" : "自查与待改进项"} name="assessment" disabled={save.isPending} />
    </FieldGroup>
    {requiresStudy && <TrainingSourceFields access={access} design={stage.code === "T6" ? "prospective" : "historical"}
      strategyPrefix={track.code} onChange={setSource} disabled={save.isPending} />}
    {requiresAttempts && <FieldSet className="gap-2">
      <FieldLegend variant="label">关联已复盘案例 · {linked.length}/12</FieldLegend>
      {matches.length === 0 && <p className="text-sm text-muted-foreground">本页暂无符合方向和阶段的案例。</p>}
      {matches.map((item) => <Field key={item.id} className="flex-row items-center gap-2">
        <Checkbox id={`${id}-${item.id}`} checked={linked.includes(item.id)}
          disabled={save.isPending || (linked.length >= 12 && !linked.includes(item.id))}
          onCheckedChange={(checked) => setLinked((previous) => checked ? [...previous, item.id] : previous.filter((value) => value !== item.id))} />
        <FieldLabel htmlFor={`${id}-${item.id}`}>
          {info.definitions.find((row) => row.code === item.strategy)?.title} · {origins[item.origin]} · {item.outcome ? outcomes[item.outcome] : "—"} · {formatChinaDateTime(item.reviewed_at)}
        </FieldLabel>
      </Field>)}
      {completed.hasNextPage && <Button type="button" size="sm" variant="outline" className="self-start" disabled={completed.isFetchingNextPage}
        onClick={() => void completed.fetchNextPage()}>读取更多案例</Button>}
      {completed.isError && <ApiErrorAlert error={completed.error} onRetry={() => void completed.refetch()} />}
    </FieldSet>}
    {save.isError && <ApiErrorAlert error={save.error} />}
    <Button type="submit" className="self-start" disabled={save.isPending || (requiresStudy && !source) || (requiresAttempts && !linked.length)}>
      {save.isPending ? "正在保存" : "保存阶段成果"}
    </Button>
  </form>;
}

function TrainingSourceFields({ access, design, strategyPrefix, initial = "", onChange, disabled }: {
  access: TrainingAccess; design: "historical" | "prospective"; strategyPrefix?: string; initial?: string;
  onChange: (source: Source | null) => void; disabled: boolean;
}) {
  const [project, setProject] = useState(initial);
  const [study, setStudy] = useState("");
  const projects = useInfiniteQuery({
    queryKey: ["training-source-projects", access.owner],
    queryFn: ({ pageParam, signal }) => fetchResearchProjects(access.token, pageParam, signal),
    initialPageParam: "", retry: false, getNextPageParam: (page) => page.next_cursor ?? undefined,
  });
  const studies = useInfiniteQuery({
    queryKey: ["training-source-studies", access.owner, project],
    queryFn: ({ pageParam, signal }) => fetchHoldingStudies(access.token, project, pageParam, signal),
    initialPageParam: "", enabled: Boolean(project), retry: false, getNextPageParam: (page) => page.next_cursor ?? undefined,
  });
  const projectChoices = projects.data?.pages.flatMap((page) => page.items.map((item) => ({ value: item.id, label: item.title }))) ?? [];
  if (initial && !projectChoices.some((item) => item.value === initial)) projectChoices.unshift({ value: initial, label: "当前研究项目" });
  const studyChoices = studies.data?.pages.flatMap((page) => page.items.filter((item) =>
    (item.design ?? "historical") === design && item.evaluated_at && item.origin === "project_evidence"
    && (!strategyPrefix || item.strategy.startsWith(strategyPrefix)),
  ).map((item) => ({ value: item.id, label: `${strategyLabel(item.strategy)} · ${item.title}` }))) ?? [];
  return <div className="flex flex-col gap-2">
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      <SelectField placeholder="请选择" label="来源研究项目" value={project} options={projectChoices} disabled={disabled}
        onChange={(value) => { setProject(value); setStudy(""); onChange(null); }} />
      <SelectField label={design === "historical" ? "已冻结历史回放" : "已冻结前向回放"} value={study}
        options={studyChoices} disabled={!project || disabled || studies.isPending}
        placeholder={project && studies.isSuccess && !studyChoices.length ? "当前页暂无符合条件的回放" : "请选择回放"}
        onChange={(value) => { setStudy(value); onChange({ project_id: project, study_id: value }); }} />
    </FieldGroup>
    <div className="flex flex-wrap items-center gap-2 text-sm">
      {projects.hasNextPage && <Button type="button" size="sm" variant="outline" disabled={projects.isFetchingNextPage}
        onClick={() => void projects.fetchNextPage()}>读取更多项目</Button>}
      {studies.hasNextPage && <Button type="button" size="sm" variant="outline" disabled={studies.isFetchingNextPage}
        onClick={() => void studies.fetchNextPage()}>读取更多回放</Button>}
      {project && <Link href={`/research/projects/${project}#holding-studies`} className="underline underline-offset-4">核对项目持有研究</Link>}
    </div>
    {projects.isError && <ApiErrorAlert error={projects.error} onRetry={() => void projects.refetch()} />}
    {studies.isError && <ApiErrorAlert error={studies.error} onRetry={() => void studies.refetch()} />}
  </div>;
}
