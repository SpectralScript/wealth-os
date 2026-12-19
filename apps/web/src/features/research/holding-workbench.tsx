"use client";

import { DetailFlow } from "@/components/layout/detail-flow";
import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import dynamic from "next/dynamic";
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
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  fetchHoldingInputs, fetchHoldingStudies, fetchHoldingStudy, recordHoldingObservation, registerHoldingCohort, replayHoldingStudy,
  type HoldingCohort, type HoldingDetail, type HoldingReplay,
} from "@/lib/api/holding-research";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { formatChinaDateTime } from "@/lib/time";

import { HoldingPlanForm } from "./holding-plan";
import { HoldingResults } from "./holding-results";
import { downloadResearchJson } from "./research-download";
import type { JudgmentAccess } from "./research-evidence";
import { ResearchFactSelect } from "./research-fact-select";
import { ResearchJsonFields } from "./research-json-fields";

const listKey = (access: JudgmentAccess) => ["holding-studies", access.owner, access.id];
const ProtectionWorkspace = dynamic(() => import("./protection-workbench").then((module) => module.ProtectionWorkspace), {
  loading: () => <LoadingState>正在打开退出研究</LoadingState>,
});
const ProtectionPreview = dynamic(() => import("./protection-preview").then((module) => module.ProtectionPreview));

export function HoldingWorkspace({ access }: { access: JudgmentAccess }) {
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [selected, setSelected] = useState("");
  const [creating, setCreating] = useState(false);
  const client = useQueryClient();
  const list = useQuery({ queryKey: [...listKey(access), cursor], retry: false,
    queryFn: ({ signal }) => fetchHoldingStudies(access.token, access.id, cursor, signal) });
  return <ContentLayout spacing="compact">
    <ProtectionPreview access={access} />
    <Button asChild size="sm" variant="outline" className="self-start">
      <Link href={`/research/training?project=${access.id}`}>用固定回放建立训练案例</Link>
    </Button>
    {!selected && access.canManage ? <Button type="button" className="w-fit" variant={creating ? "outline" : "default"}
      onClick={() => setCreating((value) => !value)}>{creating ? "收起方案登记" : "登记持有研究"}</Button> : null}
    {creating ? <HoldingPlanForm access={access} onSaved={(row) => {
      setCreating(false);
      setCursor("");
      setSelected(row.id);
      void client.invalidateQueries({ queryKey: listKey(access) });
    }} /> : null}
    <DetailFlow level={3} title="持有研究详情" backLabel="返回持有研究列表" onBack={() => setSelected("")}
      detail={selected ? <StudyDetail key={selected} access={access} studyId={selected} /> : null}>
    {list.isPending ? <LoadingState>正在读取持有研究</LoadingState> : null}
    {list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} /> : null}
    {list.data?.items.length ? <ul className="divide-y">{list.data.items.map((row) => <li key={row.id}
      className="flex flex-wrap items-center justify-between gap-2 py-2">
      <InlineGroup><span>{row.title}</span><Badge variant="outline">{strategyLabel(row.strategy)}</Badge>
        <span className="text-sm text-muted-foreground">{row.evaluated_at ? "结果已冻结" : row.candidate_count ? "等待回放" : "等待候选"}</span>
      </InlineGroup>
      <Button type="button" size="sm" variant="outline" aria-pressed={selected === row.id}
        onClick={() => setSelected(row.id)}>查看研究</Button>
    </li>)}</ul> : list.data ? <EmptyState title="暂无持有研究">可先选择有效假设，并冻结确认和反馈窗口。</EmptyState> : null}
    {list.data && (cursor || list.data.next_cursor) ? <Pager label="持有研究" path={cursorPath} next={list.data.next_cursor}
      onChange={(value) => { setCursor(value); setSelected(""); }} disabled={list.isFetching} /> : null}
    </DetailFlow>
  </ContentLayout>;
}

function StudyDetail({ access, studyId }: { access: JudgmentAccess; studyId: string }) {
  const stockLabel = useStockLabel();
  const [exitOpen, setExitOpen] = useState(false);
  const client = useQueryClient();
  const key = ["holding-detail", access.owner, access.id, studyId];
  const detail = useQuery({ queryKey: key, retry: false, queryFn: ({ signal }) => fetchHoldingStudy(access.token, access.id, studyId, signal) });
  function saved(result: HoldingDetail) {
    client.setQueryData(key, result);
    void client.invalidateQueries({ queryKey: listKey(access) });
  }
  const download = useMutation({ mutationFn: () => fetchHoldingInputs(access.token, access.id, studyId),
    onSuccess: (value) => downloadResearchJson("holding-study-inputs.json", value) });
  if (detail.isPending) return <LoadingState>正在读取三个研究时钟</LoadingState>;
  if (detail.isError) return <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} />;
  const study = detail.data;
  const policy = study.policy;
  return <section aria-label={study.title} className="flex min-w-0 flex-col gap-3 border-t pt-3">
    <h3 className="font-semibold">{study.title}</h3>
    <p className="text-sm text-muted-foreground">
      {strategyLabel(study.strategy)} · {study.design === "prospective" ? "前向登记" : "历史对照"} · 反馈 {policy.feedback_windows.join("、")} 日 · 持有上限 {policy.holding_windows.join("、")} 日
    </p>
    <InlineGroup align="stretch">
      <Button asChild size="sm" variant="outline"><Link href={`/research/projects/${access.id}?hypothesis=${study.hypothesis_id}#hypotheses`}>{study.hypothesis_title}</Link></Button>
      {study.cohort_evidence_id ? <Button asChild size="sm" variant="outline">
        <Link href={`/research/projects/${access.id}?evidence=${study.cohort_evidence_id}#evidence`}>候选来源</Link>
      </Button> : null}
      {study.result_evidence_id ? <Button asChild size="sm" variant="outline">
        <Link href={`/research/projects/${access.id}?evidence=${study.result_evidence_id}#evidence`}>回放来源</Link>
      </Button> : null}
      {study.cohort ? <Button type="button" size="sm" variant="outline" disabled={download.isPending}
        onClick={() => download.mutate()}>下载冻结资料</Button> : null}
    </InlineGroup>
    {download.isError ? <ApiErrorAlert error={download.error} /> : null}
    {study.source_available === false ? <Alert><AlertDescription>部分来源当前不可用。下方保留冻结的研究记录。</AlertDescription></Alert> : null}
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">确认、持有与费用口径</summary>
      <FactGrid columns={2} className="mt-2 gap-2">
        {[
          ["确认条件", study.confirmation_rule], ["持有依据及失效条件", study.holding_hypothesis],
          ["确认期限 / 时间复核日", `${policy.confirmation_limit} / ${policy.review_after} 个交易日`],
          ["价格 / 残差阈值", `${policy.price_floor_r ?? 0} R / ${policy.residual_floor ?? 0}`],
          ["单事件本金 / 计划份额", `${study.cost?.initial_cash} 元 / ${study.cost?.quantity} 份`],
          ["佣金 / 最低佣金 / 滑点", `${study.cost?.broker_bps} 基点 / ${study.cost?.min_commission} 元 / ${study.cost?.slippage_bps} 基点`],
        ].map(([label, value]) => <div key={label}><dt className="text-muted-foreground">{label}</dt>
          <dd className="whitespace-pre-wrap break-words">{value}</dd></div>)}
      </FactGrid>
    </details>
    {study.report ? <>
      <InlineGroup>
        <Badge variant="outline">{study.origin === "synthetic" ? "合成样本" : "项目来源样本"}</Badge>
        {study.observation_revision && <Badge variant="secondary">
          第 {study.observation_revision} 次持有观察 · {formatChinaDateTime(study.observed_through)}
        </Badge>}
        <span className="text-sm text-muted-foreground">候选母集 {study.candidate_count} 项</span>
      </InlineGroup>
      <HoldingResults report={study.report} windows={policy.holding_windows} project={access.id} />
      <p className="break-all text-sm text-muted-foreground">研究指纹 {study.fingerprint}</p>
      <section id="exit-protection" aria-label="退出机制与动态利润保护" className="flex flex-col gap-3 border-t pt-4">
        <InlineGroup justify="between">
          <h4 className="font-semibold">退出机制与动态利润保护</h4>
          <Button type="button" variant="outline" size="sm" aria-expanded={exitOpen}
            onClick={() => setExitOpen((value) => !value)}>{exitOpen ? "收起退出研究" : "打开退出研究"}</Button>
        </InlineGroup>
        {exitOpen ? <ProtectionWorkspace access={access} holding={study} /> : null}
      </section>
    </> : <>
      {study.cohort ? <details className="text-sm"><summary className="cursor-pointer font-medium">
        {study.candidate_count} 项冻结候选
      </summary><ul className="flex flex-col gap-1 py-2">{study.cohort.candidates.map((item) => <li key={item.case_id}>
        {stockLabel(item.symbol)} · {item.case_id} · {formatChinaDateTime(item.discovered_at)}
      </li>)}</ul></details> : null}
      {!access.canManage && <EmptyState title="等待固定资料" />}
    </>}
    {access.canManage && !study.evaluated_at && <ImportStudy key={study.cohort ? "replay" : "cohort"} access={access} study={study} onSaved={saved} />}
  </section>;
}

const templateCohort = {
  as_of: "", calendar: [],
  candidates: [{ case_id: "sample-01", symbol: "600000.SH", mode: "stock_open", discovered_at: "", risk_price: "95" }],
};
const templateReplay = {
  as_of: "",
  confirmations: [{ case_id: "sample-01", evidence_id: "", observed_at: "", known_at: "", decision: "passed", reason: "" }],
  feedback: [{ case_id: "sample-01", day: "", range_start: "", known_at: "", high: "108", low: "97", close: "100", source_version: "",
    corporate_action: false, residual: null, residual_start: null, model_known_at: null, model_version: null }],
  instruments: [{ symbol: "600000.SH", exchange: "SSE", board: "main", risk_warning: false, known_at: "" }],
  daily: [{ symbol: "600000.SH", day: "", open_known_at: "", close_known_at: "", opening: "100", close: "100", upper: "110",
    lower: "90", volume_basis: 100000, volume_known_at: "", suspended: false, corporate_action: false, source_version: "" }],
  quotes: [], marks: [], queues: [],
};

function ImportStudy({ access, study, onSaved }: {
  access: JudgmentAccess; study: HoldingDetail; onSaved: (data: HoldingDetail) => void;
}) {
  const id = useId();
  const [source, setSource] = useState("");
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [origin, setOrigin] = useState<HoldingReplay["origin"]>("project_evidence");
  const replay = Boolean(study.cohort);
  const prospective = study.design === "prospective";
  const previous = useMutation({
    mutationFn: () => fetchHoldingInputs(access.token, access.id, study.id),
    onSuccess: ({ replay: input }) => {
      if (input) {
        setText(JSON.stringify(input, null, 2));
        setSource(input.evidence_id);
        setError("");
      }
    },
  });
  const mutation = useMutation({
    mutationFn: ({ value, observe }: { value: HoldingCohort | HoldingReplay; observe: boolean }) => "origin" in value
      ? (observe ? recordHoldingObservation : replayHoldingStudy)(access.token, access.id, study.id, value)
      : registerHoldingCohort(access.token, access.id, study.id, value),
    onSuccess: (value) => { onSaved(value); setText(""); },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const values = JSON.parse(text);
      if (!values?.as_of || (replay ? !Array.isArray(values.confirmations) : !Array.isArray(values.candidates) || !Array.isArray(values.calendar))) throw new TypeError();
      const packet = { ...values, evidence_id: source };
      const submitter = (event.nativeEvent as SubmitEvent).submitter;
      const observe = submitter instanceof HTMLButtonElement && submitter.value === "observe";
      mutation.mutate({ observe, value: replay ? { ...packet, origin: observe || study.observation_revision ? "project_evidence" : origin }
        : { as_of: packet.as_of, calendar: packet.calendar, candidates: packet.candidates, evidence_id: source } });
    } catch {
      setError(replay ? "请填写复算截止和确认数组。" : "请填写候选截止、完整交易日历和候选数组。");
    }
  }
  return <form onSubmit={submit} className="flex min-w-0 flex-col gap-3">
    <FieldGroup layout="pair">
      <ResearchFactSelect access={access} value={source} change={setSource} disabled={mutation.isPending}
        label={replay ? "回放资料来源" : "候选母集来源"} />
      {replay && !study.observation_revision ? <Field><FieldLabel htmlFor={id}>样本性质</FieldLabel>
        <Select value={origin} onValueChange={(value) => setOrigin(value === "synthetic" ? "synthetic" : "project_evidence")} disabled={mutation.isPending}>
          <SelectTrigger id={id} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup><SelectItem value="project_evidence">项目来源样本</SelectItem>
            <SelectItem value="synthetic">合成样本</SelectItem></SelectGroup></SelectContent>
        </Select></Field> : null}
    </FieldGroup>
    <ResearchJsonFields label={replay ? "确认与回放资料（JSON）" : "候选与日历（JSON）"} value={text} disabled={mutation.isPending}
      error={error} onChange={(value) => { setText(value); setError(""); }} onError={setError} maxMb={32}
      help={replay ? "确认逐项填写事实编号。开盘模式填写时点原价和容量，09:31 模式另附分钟盘口与结算。反馈区间注明开始时刻和来源，残差注明模型冻结时点。"
        : "保留所有发现的候选和历史交易日历，填写冻结的风险参考价格与执行方式。确认与收益将在下一阶段复算。"} />
    {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
    {previous.isError && <ApiErrorAlert error={previous.error} />}
    <InlineGroup align="stretch">
      <Button type="button" size="sm" variant="outline" disabled={Boolean(text) || mutation.isPending}
        onClick={() => setText(JSON.stringify(replay ? templateReplay : templateCohort, null, 2))}>填入字段模板</Button>
      {study.observation_revision && <Button type="button" size="sm" variant="outline"
        disabled={previous.isPending || mutation.isPending || Boolean(text)} onClick={() => previous.mutate()}>载入上次观察资料</Button>}
      {replay && prospective && <Button type="submit" value="observe" size="sm"
        disabled={!source || !text.trim() || origin === "synthetic" || mutation.isPending}>追加持有观察</Button>}
      <Button type="submit" size="sm" disabled={!source || !text.trim() || mutation.isPending}>
        {mutation.isPending ? "正在保存" : replay ? prospective ? "冻结最终回放" : "复算并冻结结果" : "冻结候选母集"}
      </Button>
    </InlineGroup>
  </form>;
}
