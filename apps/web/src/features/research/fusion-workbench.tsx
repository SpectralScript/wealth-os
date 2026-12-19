"use client";

import { DetailFlow } from "@/components/layout/detail-flow";
import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  fetchFusionInputs, fetchFusionStudies, fetchFusionStudy, registerFusionCases, replayFusionStudy, sealFusionStudy,
  type FusionBatch, type FusionCase, type FusionDetail, type FusionReplay,
} from "@/lib/api/research-fusion";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { formatChinaDateTime } from "@/lib/time";

import { FusionCaseReview } from "./fusion-judgment";
import { fusionModes, FusionPlanForm } from "./fusion-plan";
import { FusionResults } from "./fusion-results";
import { downloadResearchJson } from "./research-download";
import type { JudgmentAccess } from "./research-evidence";
import { ResearchFactSelect } from "./research-fact-select";
import { ResearchJsonFields } from "./research-json-fields";

const studyKeys = (access: JudgmentAccess) => ["fusion-studies", access.owner, access.id];
const states = { awaiting: "待判断", late: "逾期", recorded: "已锁定", missing: "缺席" };

export function FusionWorkspace({ access }: { access: JudgmentAccess }) {
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [selected, setSelected] = useState("");
  const [creating, setCreating] = useState(false);
  const client = useQueryClient();
  const list = useQuery({ queryKey: [...studyKeys(access), cursor], retry: false,
    queryFn: ({ signal }) => fetchFusionStudies(access.token, access.id, cursor, signal) });
  return <ContentLayout spacing="compact">
    {!selected && access.canManage ? <Button type="button" className="w-fit" variant={creating ? "outline" : "default"}
      onClick={() => setCreating(!creating)}>{creating ? "取消登记" : "登记融合研究"}</Button> : null}
    {creating ? <FusionPlanForm access={access} onCreated={(row) => {
      setCreating(false);
      setCursor("");
      setSelected(row.id);
      void client.invalidateQueries({ queryKey: studyKeys(access) });
    }} /> : null}
    <DetailFlow level={3} title="融合研究详情" backLabel="返回融合研究列表" onBack={() => setSelected("")}
      detail={selected ? <StudyDetail key={selected} access={access} studyId={selected} /> : null}>
    {list.isPending ? <LoadingState>正在读取融合研究</LoadingState> : null}
    {list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} /> : null}
    {list.data?.items.length ? <ul className="divide-y">{list.data.items.map((row) => <li key={row.id}
      className="flex flex-wrap items-center justify-between gap-2 py-2">
      <InlineGroup>
        <span>{row.title}</span><Badge variant="outline">{strategyLabel(row.strategy)} · {fusionModes[row.mode]}</Badge>
        <span className="text-sm text-muted-foreground">{row.result_origin ? "已复算" : row.sealed_at ? "已封存" : "待审核"}</span>
      </InlineGroup>
      <Button type="button" size="sm" variant="outline" aria-pressed={selected === row.id}
        onClick={() => setSelected(row.id)}>查看研究</Button>
    </li>)}</ul> : list.data ? <EmptyState title="暂无融合研究">可基于已有假设登记历史盲测或前向纸面验证。</EmptyState> : null}
    {list.data && (cursor || list.data.next_cursor) ? <Pager label="融合研究" path={cursorPath} next={list.data.next_cursor} onChange={(value) => {
      setCursor(value);
      setSelected("");
    }} disabled={list.isFetching} /> : null}
    </DetailFlow>
  </ContentLayout>;
}

function StudyDetail({ access, studyId }: { access: JudgmentAccess; studyId: string }) {
  const id = useId();
  const client = useQueryClient();
  const queryKey = [...studyKeys(access), "study", studyId];
  const detail = useQuery({ queryKey, retry: false, queryFn: ({ signal }) => fetchFusionStudy(access.token, access.id, studyId, signal) });
  const [caseId, setCaseId] = useState("");
  const [adding, setAdding] = useState(false);
  const [confirmSeal, setConfirmSeal] = useState(false);
  function saved(row: FusionDetail) {
    client.setQueryData(queryKey, row);
    void client.invalidateQueries({ queryKey: studyKeys(access), exact: false, predicate: (item) => item.queryKey.length === 4 });
  }
  const seal = useMutation({
    mutationFn: () => sealFusionStudy(access.token, access.id, studyId),
    onSuccess: (row) => { setConfirmSeal(false); setAdding(false); saved(row); },
  });
  const readInput = useMutation({
    mutationFn: () => fetchFusionInputs(access.token, access.id, studyId),
    onSuccess: (packet) => downloadResearchJson("fusion-replay-input.json", packet),
  });

  if (detail.isPending) return <LoadingState>正在读取研究详情</LoadingState>;
  if (detail.isError) return <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} />;
  const study = detail.data;
  const item = study.cases.find((row) => row.case_id === caseId) as FusionCase | undefined;
  const reviewed = study.cases.filter((row) => row.judgment !== null).length;
  const viewBatch = access.canManage && !study.sealed_at && (study.mode === "forward" || !study.cases.length);
  return <section aria-label={study.title} className="flex min-w-0 flex-col gap-4 border-t pt-4">
    <h3 className="font-semibold">{study.title}</h3>
    <p className="text-sm text-muted-foreground">
      {strategyLabel(study.strategy)} · {fusionModes[study.mode]} · {study.horizon} 个交易日
      {study.mode === "forward" || study.sealed_at ? ` · ${study.start} 至 ${study.end}` : ""}
      {study.sealed_at ? ` · 封存于 ${formatChinaDateTime(study.sealed_at)}` : ""}
    </p>
    <InlineGroup align="stretch">
      {study.mode === "forward" || study.sealed_at ? <Button asChild variant="outline" size="sm">
        <Link href={`/research/projects/${access.id}?hypothesis=${study.hypothesis_id}#hypotheses`}>{study.hypothesis_title}</Link>
      </Button> : null}
      <Button type="button" variant="outline" size="sm" onClick={() => void detail.refetch()} disabled={detail.isFetching}>刷新研究</Button>
      {viewBatch ? <Button type="button" variant="outline" size="sm" aria-expanded={adding}
        onClick={() => setAdding(!adding)}>{adding ? "收起观察导入" : "登记观察"}</Button> : null}
    </InlineGroup>
    {study.sources_available ? null : <Alert><AlertDescription>部分冻结资料当前不可用。可回读原记录，新增判断请核对来源。</AlertDescription></Alert>}
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">冻结研究口径</summary>
      <FactGrid columns={2} className="mt-2 gap-2">
        {([
          ["可投母集", study.universe], ["量化基线", study.quant_rule], ["独立主观研究", study.human_protocol], ["模拟资金、成交与成本", study.execution_costs],
        ] as const).filter(([, value]) => value != null).map(([label, value]) => <div key={label}>
          <dt className="text-muted-foreground">{label}</dt><dd className="whitespace-pre-wrap break-words">{value}</dd>
        </div>)}
      </FactGrid>
    </details>
    {viewBatch && adding ? <CohortImport access={access} study={study} onSaved={(row) => { setAdding(false); saved(row); }} /> : null}
    {study.cases.length ? <>
      <p className="text-sm tabular-nums text-muted-foreground">已锁定 {reviewed} 项，共 {study.cases.length} 项观察。</p>
      <Field><FieldLabel htmlFor={id}>审查观察</FieldLabel>
        <Select value={caseId} onValueChange={setCaseId}>
          <SelectTrigger id={id} className="w-full sm:max-w-lg"><SelectValue placeholder="选择一项观察" /></SelectTrigger>
          <SelectContent><SelectGroup>{study.cases.map((row) => <SelectItem key={row.case_id} value={row.case_id}>
            {row.title} · {states[row.state]}
          </SelectItem>)}</SelectGroup></SelectContent>
        </Select>
      </Field>
      {item ? <FusionCaseReview key={item.case_id} study={study} item={item} access={access} onSaved={saved} /> : null}
    </> : null}
    {access.canManage && !study.sealed_at && study.cases.length ? <ContentLayout spacing="tight">
      {confirmSeal ? <>
        <Alert><AlertDescription>封存后开放量化基线和收益复算，主观判断保持锁定。</AlertDescription></Alert>
        <InlineGroup align="stretch">
          <Button type="button" size="sm" onClick={() => seal.mutate()} disabled={seal.isPending}>确认封存</Button>
          <Button type="button" size="sm" variant="outline" onClick={() => setConfirmSeal(false)} disabled={seal.isPending}>取消</Button>
        </InlineGroup>
      </> : <Button type="button" size="sm" variant="outline" className="w-fit"
        onClick={() => setConfirmSeal(true)} disabled={study.mode === "blind" && reviewed !== study.cases.length}>封存判断</Button>}
      {seal.isError ? <ApiErrorAlert error={seal.error} /> : null}
    </ContentLayout> : null}
    {study.report ? <>
      <FusionResults report={study.report} origin={study.result_origin} />
      <InlineGroup align="stretch">
        {study.result_evidence_id ? <Button asChild variant="outline" size="sm">
          <Link href={`/research/projects/${access.id}?evidence=${study.result_evidence_id}#evidence`}>核对结果来源</Link>
        </Button> : null}
        <Button type="button" variant="outline" size="sm" disabled={readInput.isPending} onClick={() => readInput.mutate()}>下载冻结复算资料</Button>
      </InlineGroup>
      {readInput.isError ? <ApiErrorAlert error={readInput.error} /> : null}
      <p className="break-all text-sm text-muted-foreground">研究指纹 {study.fingerprint}</p>
    </> : study.sealed_at && access.canManage ? <ReplayImport access={access} study={study} onSaved={saved} /> : null}
  </section>;
}

const cohortTemplate = {
  cases: [{ case_id: "sample-01", title: "观察样本", formed_at: "", decision_until: "", quant_known_at: "",
    quant_selected: false, risk_veto: false, risk_veto_reason: null, evidence_ids: [] }],
};

function CohortImport({ access, study, onSaved }: {
  access: JudgmentAccess; study: FusionDetail; onSaved: (data: FusionDetail) => void;
}) {
  const id = useId();
  const [source, setSource] = useState("");
  const [batch, setBatch] = useState<FusionBatch["cases"]>([]);
  const [fileName, setFileName] = useState("");
  const [error, setError] = useState("");
  const [reading, setReading] = useState(false);
  const save = useMutation({
    mutationFn: (input: FusionBatch) => registerFusionCases(access.token, access.id, study.id, input), onSuccess: onSaved,
  });
  async function read(file: File | undefined) {
    setBatch([]);
    setFileName("");
    setError("");
    if (!file) return;
    if (file.size > 2_000_000) { setError("上传文件上限为 2 MB。"); return; }
    setReading(true);
    try {
      const data = JSON.parse(await file.text());
      if (!Array.isArray(data?.cases) || data.cases.length < 1 || data.cases.length > 200) throw new TypeError();
      setBatch(data.cases);
      setFileName(file.name);
    } catch {
      setError("请上传包含 1 至 200 项观察的 JSON 文件。");
    } finally {
      setReading(false);
    }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (source && batch.length) save.mutate({ source_id: source, cases: batch });
  }
  return <form onSubmit={submit} className="flex flex-col gap-3">
    <FieldGroup className="gap-3">
      <ResearchFactSelect access={access} value={source} change={setSource} disabled={save.isPending} label="母集与量化快照来源" />
      <Field data-invalid={Boolean(error)}><FieldLabel htmlFor={id}>冻结观察文件（JSON）</FieldLabel>
        <Input id={id} aria-describedby={`${id}-help`} type="file" accept=".json,application/json" disabled={save.isPending || reading}
          onChange={(event) => void read(event.target.files?.[0])} />
        <FieldDescription id={`${id}-help`}>同时保留量化入选及未入选观察。历史盲测一次性导入匿名母集，使用形成时已可知的证据。导入时显示文件名和条数。</FieldDescription>
        {reading ? <LoadingState inline>正在读取文件</LoadingState> : null}
        {fileName ? <p className="break-all text-sm text-muted-foreground" role="status">{fileName} · {batch.length} 项观察</p> : null}
        {error ? <FieldError>{error}</FieldError> : null}
      </Field>
    </FieldGroup>
    {save.isError ? <ApiErrorAlert error={save.error} /> : null}
    <InlineGroup align="stretch">
      <Button type="button" size="sm" variant="outline" onClick={() => downloadResearchJson("fusion-cohort-template.json", cohortTemplate)}>下载观察模板</Button>
      <Button type="submit" size="sm" disabled={reading || save.isPending || !source || !batch.length}>{save.isPending ? "正在登记" : "冻结观察"}</Button>
    </InlineGroup>
  </form>;
}

const resultTemplate = {
  as_of: "", outcomes: [{ case_id: "sample-01", known_at: null, if_selected_net_return: null, attempted_arms: null }],
  ledger: [{ day: "", known_at: "", q: null, qh: null, h: null }],
};

function ReplayImport({ access, study, onSaved }: {
  access: JudgmentAccess; study: FusionDetail; onSaved: (data: FusionDetail) => void;
}) {
  const id = useId();
  const [source, setSource] = useState("");
  const [raw, setRaw] = useState("");
  const [error, setError] = useState("");
  const [origin, setOrigin] = useState<FusionReplay["origin"]>("project_evidence");
  const save = useMutation({
    mutationFn: (packet: FusionReplay) => replayFusionStudy(access.token, access.id, study.id, packet), onSuccess: onSaved,
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const data = JSON.parse(raw);
      if (!data?.as_of || !Array.isArray(data.outcomes) || !Array.isArray(data.ledger)) throw new TypeError();
      save.mutate({ ...data, evidence_id: source, origin });
    } catch {
      setError("请填写复算截止、观察收益及账户日收益数组。");
    }
  }
  return <form onSubmit={submit} className="flex min-w-0 flex-col gap-3">
    <FieldGroup layout="pair">
      <ResearchFactSelect access={access} value={source} change={setSource} disabled={save.isPending} label="纸面复算资料来源" />
      <Field><FieldLabel htmlFor={id}>样本性质</FieldLabel>
        <Select value={origin} onValueChange={(value) => setOrigin(value === "synthetic" ? "synthetic" : "project_evidence")} disabled={save.isPending}>
          <SelectTrigger id={id} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup><SelectItem value="project_evidence">项目来源样本</SelectItem>
            <SelectItem value="synthetic">合成样本</SelectItem></SelectGroup></SelectContent>
        </Select>
      </Field>
    </FieldGroup>
    <ResearchJsonFields label="复算资料（JSON）" value={raw} error={error} onError={setError} disabled={save.isPending}
      onChange={(value) => { setRaw(value); setError(""); }} maxMb={2}
      help="登记每项观察同一假设交易的成本后结果和实际模拟尝试组，以及三个同起始资金账户的逐日净收益。未知值留空。" />
    {save.isError ? <ApiErrorAlert error={save.error} /> : null}
    <InlineGroup align="stretch">
      <Button type="button" variant="outline" size="sm" disabled={Boolean(raw) || save.isPending}
        onClick={() => setRaw(JSON.stringify(resultTemplate, null, 2))}>填入字段模板</Button>
      <Button type="submit" size="sm" disabled={save.isPending || !source || !raw.trim()}>{save.isPending ? "正在复算" : "复算并冻结结果"}</Button>
    </InlineGroup>
  </form>;
}
