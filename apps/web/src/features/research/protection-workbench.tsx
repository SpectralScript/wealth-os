"use client";

import { DetailFlow } from "@/components/layout/detail-flow";
import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { HoldingDetail } from "@/lib/api/holding-research";
import { fetchProtectionInputs, fetchProtectionStudies, fetchProtectionStudy, runProtectionStudy,
  type ProtectionDetail, type ProtectionReplay } from "@/lib/api/protection-research";

import { ProtectionPlanForm } from "./protection-plan";
import { ProtectionResults } from "./protection-results";
import { downloadResearchJson } from "./research-download";
import type { JudgmentAccess } from "./research-evidence";
import { ResearchFactSelect } from "./research-fact-select";
import { ResearchJsonFields } from "./research-json-fields";

const listKey = (access: JudgmentAccess, holding: string) => ["exit-studies", access.owner, access.id, holding];

export function ProtectionWorkspace({ access, holding }: { access: JudgmentAccess; holding: HoldingDetail }) {
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [selected, setSelected] = useState("");
  const [adding, setAdding] = useState(false);
  const client = useQueryClient();
  const list = useQuery({ queryKey: [...listKey(access, holding.id), cursor], retry: false,
    queryFn: ({ signal }) => fetchProtectionStudies(access.token, access.id, holding.id, cursor, signal) });
  const hasEntry = holding.report?.cases.some((row) => row.entry?.filled_at);
  return <ContentLayout spacing="compact">
    {!selected && access.canManage && hasEntry ? <Button type="button" className="w-fit" variant={adding ? "outline" : "default"}
      onClick={() => setAdding((value) => !value)}>{adding ? "收起退出方案登记" : "登记退出与利润保护实验"}</Button> : null}
    {adding ? <ProtectionPlanForm access={access} holding={holding} done={(id) => {
      setAdding(false);
      setSelected(id);
      setCursor("");
      void client.invalidateQueries({ queryKey: listKey(access, holding.id) });
    }} /> : null}
    <DetailFlow level={3} title="退出实验详情" backLabel="返回退出实验列表" onBack={() => setSelected("")}
      detail={selected ? <Detail key={selected} studyId={selected} access={access} holdingId={holding.id}
      holdingFinal={Boolean(holding.evaluated_at)} /> : null}>
    {list.isPending ? <LoadingState>正在读取退出实验</LoadingState> : null}
    {list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} /> : null}
    {list.data?.items.length ? <ul className="divide-y">{list.data.items.map((row) => <li key={row.id}
      className="flex flex-wrap items-center justify-between gap-2 py-2">
      <span>{row.title} <span className="text-sm text-muted-foreground">· {row.evaluated_at ? "已复算" : "等待资料"}</span></span>
      <Button type="button" size="sm" variant="outline" aria-pressed={selected === row.id}
        onClick={() => setSelected(row.id)}>查看退出实验</Button>
    </li>)}</ul> : list.data ? <EmptyState title="暂无退出实验">
      {hasEntry ? "可以用本次回放的同一笔模拟成交，对照四类退出。" : "退出实验需要原持有研究中已有实际模拟成交。"}
    </EmptyState> : null}
    {list.data && (cursor || list.data.next_cursor) ? <Pager label="退出研究" path={cursorPath} next={list.data.next_cursor}
      onChange={(next) => { setCursor(next); setSelected(""); }} disabled={list.isFetching} /> : null}
    </DetailFlow>
  </ContentLayout>;
}

function Detail({ access, holdingId, studyId, holdingFinal }: {
  access: JudgmentAccess; holdingId: string; studyId: string; holdingFinal: boolean;
}) {
  const client = useQueryClient();
  const queryKey = [...listKey(access, holdingId), "detail", studyId];
  const query = useQuery({ queryKey, retry: false,
    queryFn: ({ signal }) => fetchProtectionStudy(access.token, access.id, holdingId, studyId, signal) });
  const input = useMutation({ mutationFn: () => fetchProtectionInputs(access.token, access.id, holdingId, studyId),
    onSuccess: (packet) => downloadResearchJson("protection-study-inputs.json", packet) });
  if (query.isPending) return <LoadingState>正在读取退出与动态保护</LoadingState>;
  if (query.isError) return <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  const study = query.data;
  return <section className="flex min-w-0 flex-col gap-3 border-t pt-3" aria-label={study.title}>
    <h4 className="font-medium">{study.title}</h4>
    <p className="whitespace-pre-wrap break-words text-sm">{study.objective}</p>
    <p className="text-sm text-muted-foreground">共同持有上限 {study.policy.horizon} 日 · Wilder ATR {study.policy.atr_period} 日 · 生存风险下界 -{study.policy.risk_limit_r}R</p>
    {study.source_available === false ? <Alert><AlertDescription>部分来源当前不可用，仍可查看冻结的退出结果。</AlertDescription></Alert> : null}
    {study.report ? <>
      <ProtectionResults study={study} access={access} onChange={() => void query.refetch()} />
      <InlineGroup align="stretch">
        {study.evidence_id ? <Button asChild variant="outline" size="sm"><Link href={`/research/projects/${access.id}?evidence=${study.evidence_id}#evidence`}>核对回放资料来源</Link></Button> : null}
        <Button type="button" size="sm" variant="outline" disabled={input.isPending} onClick={() => input.mutate()}>下载冻结退出资料</Button>
      </InlineGroup>
      {input.isError ? <ApiErrorAlert error={input.error} /> : null}
      <p className="break-all text-sm text-muted-foreground">研究指纹 {study.fingerprint}</p>
    </> : access.canManage && holdingFinal ? <ReplayForm study={study} access={access} done={(result) => {
      client.setQueryData(queryKey, result);
      void client.invalidateQueries({ queryKey: listKey(access, holdingId), predicate: (item) => item.queryKey.length === 5 });
    }} /> : <EmptyState title={holdingFinal ? "等待退出回放资料" : "等待最终持有回放"} />}
  </section>;
}

const template = {
  as_of: "",
  bars: [{ symbol: "600000.SH", day: "", known_at: "", high: "108", low: "97", close: "100", source_version: "", corporate_action: false }],
  signals: [{
    case_id: "sample-01", day: "", known_at: "", evidence_id: "",
    dimensions: { midterm: "positive", structure: "positive", relative: "unknown", breadth: "unknown", fundamental: "unknown", feedback: "weak" },
    premises: "unknown", hard_risks: [],
  }],
};

function ReplayForm({ study, access, done }: {
  study: ProtectionDetail; access: JudgmentAccess; done: (result: ProtectionDetail) => void;
}) {
  const id = useId();
  const [source, setSource] = useState("");
  const [origin, setOrigin] = useState<ProtectionReplay["origin"]>("project_evidence");
  const [data, setData] = useState("");
  const [error, setError] = useState("");
  const mutation = useMutation({ mutationFn: (packet: ProtectionReplay) =>
    runProtectionStudy(access.token, access.id, study.holding_id, study.id, packet), onSuccess: done });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const body = JSON.parse(data);
      if (!body?.as_of || !Array.isArray(body.bars)) throw new TypeError();
      mutation.mutate({ ...body, evidence_id: source, origin });
    } catch {
      setError("请添加回放截止和日线原价数组。");
    }
  }
  return <form className="flex min-w-0 flex-col gap-3" onSubmit={submit}>
    <FieldGroup layout="pair">
      <ResearchFactSelect access={access} value={source} change={setSource} disabled={mutation.isPending} label="退出回放资料来源" />
      <Field><FieldLabel htmlFor={id}>样本性质</FieldLabel>
        <Select value={origin} onValueChange={(value) => setOrigin(value === "synthetic" ? "synthetic" : "project_evidence")}
          disabled={mutation.isPending}>
          <SelectTrigger id={id} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup><SelectItem value="project_evidence">项目来源样本</SelectItem>
            <SelectItem value="synthetic">合成样本</SelectItem></SelectGroup></SelectContent>
        </Select></Field>
    </FieldGroup>
    <ResearchJsonFields label="退出证据与保护行情（JSON）" value={data} error={error} disabled={mutation.isPending}
      onChange={(value) => { setData(value); setError(""); }} onError={setError} maxMb={24}
      help="日线须与上游成交使用同一原价口径，可纳入固定日历内的预热数据。每天的六维判断和风险记录绑定当时可知的证据。盘中入场的首日峰值沿用上游成交后区间。" />
    {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
    <InlineGroup align="stretch">
      <Button type="button" size="sm" variant="outline" disabled={Boolean(data) || mutation.isPending}
        onClick={() => setData(JSON.stringify(template, null, 2))}>填入字段模板</Button>
      <Button type="submit" size="sm" disabled={!source || !data.trim() || mutation.isPending}>
        {mutation.isPending ? "正在复算" : "复算并冻结退出结果"}</Button>
    </InlineGroup>
  </form>;
}
