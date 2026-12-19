"use client";

import { DetailFlow } from "@/components/layout/detail-flow";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { marketV5Label } from "@/features/market/market-mechanisms";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { fetchAdvantageInput, fetchAdvantageStudies, fetchAdvantageStudy, runAdvantageStudy, type AdvantageDetail, type AdvantageInputs, type AdvantageStudy } from "@/lib/api/advantage-research";
import { fetchResearchEvidencePage } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { AdvantagePlanForm } from "./advantage-plan-form";
import { AdvantageResults } from "./advantage-results";
import { evidenceKey, type JudgmentAccess } from "./research-evidence";
import { ResearchJsonFields } from "./research-json-fields";

const types = { factor: "因子检验", edge: "条件净收益" };
const key = (access: JudgmentAccess) => ["advantage-studies", access.owner, access.id];

export function AdvantageWorkbench({ access }: { access: JudgmentAccess }) {
  const [opened, setOpened] = useState(false);
  const [creating, setCreating] = useState(false);
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [selected, setSelected] = useState("");
  const client = useQueryClient();
  const query = useQuery({ queryKey: [...key(access), cursor], enabled: opened, retry: false,
    queryFn: ({ signal }) => fetchAdvantageStudies(access.token, access.id, cursor, signal) });

  function created(row: AdvantageStudy) {
    setCreating(false); setCursor(""); setSelected(row.id);
    void client.invalidateQueries({ queryKey: key(access) });
  }
  return <Card id="advantage-studies" className="scroll-mt-24">
    <CardHeader><InlineGroup justify="between" spacing="default">
      <CardTitle asChild><h2>因子与交易优势研究</h2></CardTitle>
      <InlineGroup align="stretch">
        <Button asChild variant="outline"><Link href="/quant/factors/research">因子研究卡片</Link></Button>
        <Button type="button" variant="outline" aria-expanded={opened} onClick={() => setOpened((previous) => !previous)}>
          {opened ? "收起工作台" : "打开工作台"}
        </Button>
        {opened && !selected && access.canManage ? <Button type="button" variant={creating ? "outline" : "default"} onClick={() => setCreating(!creating)}>
          {creating ? "取消" : "登记方案"}</Button> : null}
      </InlineGroup>
    </InlineGroup></CardHeader>
    {opened ? <CardContent layout="stack">
      {creating ? <AdvantagePlanForm access={access} onCreated={created} /> : null}
    <DetailFlow level={3} title="交易优势研究详情" backLabel="返回交易优势研究列表" onBack={() => setSelected("")}
      detail={selected ? <StudyDetail key={selected} access={access} id={selected} /> : null}>
      {query.isPending ? <LoadingState>正在读取冻结研究</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.data ? <>
        {query.data.items.length ? <ul className="divide-y">{query.data.items.map((row) => <li key={row.id}
          className="flex flex-wrap items-center justify-between gap-2 py-2">
          <InlineGroup><span>{row.title}</span><Badge variant="outline">{types[row.plan.kind]}</Badge>
            <span className="text-sm text-muted-foreground">{row.evaluated_at ? "结果已冻结" : "等待样本"}</span></InlineGroup>
          <Button type="button" size="sm" variant="outline" aria-pressed={selected === row.id}
            onClick={() => setSelected(row.id)}>查看研究</Button>
        </li>)}</ul> : <EmptyState title="暂无固定研究">登记检验范围后可导入时点样本。</EmptyState>}
        {cursor || query.data.next_cursor ? <Pager label="条件优势研究" path={cursorPath} next={query.data.next_cursor} onChange={(value) => {
          setCursor(value); setSelected("");
        }} disabled={query.isFetching} /> : null}
      </> : null}
      </DetailFlow>
    </CardContent> : null}
  </Card>;
}

function StudyDetail({ access, id }: { access: JudgmentAccess; id: string }) {
  const client = useQueryClient();
  const queryKey = ["advantage-study", access.owner, access.id, id];
  const query = useQuery({ queryKey, retry: false,
    queryFn: ({ signal }) => fetchAdvantageStudy(access.token, access.id, id, signal) });
  const input = useMutation({ mutationFn: () => fetchAdvantageInput(access.token, access.id, id),
    onSuccess: (payload) => {
      const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" }));
      const link = document.createElement("a");
      link.href = url; link.download = "advantage-study-input.json"; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 0);
    } });
  const detail = query.data;
  if (query.isPending) return <LoadingState>正在读取研究详情</LoadingState>;
  if (query.isError) return <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  if (!detail) return null;
  const plan = detail.plan;
  return <section className="flex min-w-0 flex-col gap-3 border-t pt-4" aria-label={detail.title}>
    <h3 className="font-semibold">{detail.title}</h3>
    <p className="text-sm text-muted-foreground">{types[plan.kind]} · {plan.factor ?? `${strategyLabel(plan.strategy)} / ${marketV5Label(plan.regime)}`} · {plan.horizon} 个交易日 · 基准 {plan.benchmark}</p>
    <p className="text-sm text-muted-foreground">
      参照期 {plan.start} 至验证期前 · 验证形成日 {plan.validation_start} 至 {plan.end} · {detail.design === "prospective" ? "前向登记" : "历史留出"} · 冻结于 {formatChinaDateTime(detail.created_at)}
    </p>
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">冻结方案口径</summary>
      <FactGrid columns={2} className="mt-2 gap-2">
        {[
          ["历史可投母集", plan.universe], ["信号与执行", plan.execution],
          ["成本与约束", plan.costs], ["参数说明", plan.parameters],
          ...(plan.conditions ?? []).map((row) => [row.code, `${row.lower ?? "无下界"} 至 ${row.upper ?? "无上界"}`]),
        ].map(([label, value]) => <div key={label}>
          <dt className="text-muted-foreground">{label}</dt><dd className="whitespace-pre-wrap break-words">{value}</dd>
        </div>)}
      </FactGrid>
    </details>
    {detail.source_available === false ? <Alert><AlertDescription>资料来源当前不可用，以下为历史冻结结果。</AlertDescription></Alert> : null}
    {detail.report ? <>
      <InlineGroup>
        <Badge variant="outline">{detail.origin === "synthetic" ? "合成样本" : "项目来源样本"}</Badge>
        <Badge variant="outline">待独立认证</Badge>
        {detail.evidence_id ? <Button asChild size="sm" variant="outline"><Link href={`/research/projects/${access.id}?evidence=${detail.evidence_id}#evidence`}>核对来源</Link></Button> : null}
        <Button type="button" size="sm" variant="outline" disabled={input.isPending} onClick={() => input.mutate()}>下载冻结样本</Button>
      </InlineGroup>
      {input.isError ? <ApiErrorAlert error={input.error} /> : null}
      {detail.edge_estimate ? <p className="text-sm text-muted-foreground">
        条件优势计算截止 {formatChinaDateTime(detail.edge_estimate.as_of)} · 计算版本 {detail.edge_estimate.calculation_version}
        {detail.edge_estimate.strategy_version === null ? " · 未绑定已登记的策略版本" : ""}
      </p> : null}
      <AdvantageResults report={detail.report} plan={detail.plan} />
      <p className="break-all text-sm text-muted-foreground">输入指纹 {detail.fingerprint}</p>
    </> : access.canManage ? <StudyRun access={access} detail={detail} onSaved={(row) => {
      client.setQueryData(queryKey, row);
      void client.invalidateQueries({ queryKey: key(access) });
    }} /> : <EmptyState title="等待研究样本" />}
  </section>;
}

function StudyRun({ access, detail, onSaved }: { access: JudgmentAccess; detail: AdvantageDetail; onSaved: (row: AdvantageDetail) => void }) {
  const uid = useId();
  const [data, setData] = useState("");
  const [error, setError] = useState("");
  const [source, setSource] = useState("");
  const [origin, setOrigin] = useState<AdvantageInputs["origin"]>("project_evidence");
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const facts = useQuery({ queryKey: [...evidenceKey(access), "page", cursor], retry: false,
    queryFn: ({ signal }) => fetchResearchEvidencePage(access.token, access.id, cursor, signal) });
  const sources = facts.data?.items.filter((item) => item.category === "fact" && item.source.state === "available") ?? [];
  const command = useMutation({
    mutationFn: (packet: AdvantageInputs) => runAdvantageStudy(access.token, access.id, detail.id, packet), onSuccess: onSaved,
  });
  const patch = (value: string) => { setData(value); setError(""); };
  function run(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    let packet: AdvantageInputs;
    try {
      packet = JSON.parse(data);
      if (!packet?.as_of || !Array.isArray(packet.calendar)) throw new TypeError();
    } catch {
      setError("请填写截止时间、完整交易日历和固定样本数组。");
      return;
    }
    if (sources.some((item) => item.id === source)) command.mutate({ ...packet, origin, evidence_id: source });
  }
  return <form onSubmit={run} className="flex min-w-0 flex-col gap-3">
    <Field><FieldLabel htmlFor={`${uid}-source`}>固定样本来源</FieldLabel>
      <Select value={source} onValueChange={setSource} disabled={command.isPending || facts.isPending}>
        <SelectTrigger id={`${uid}-source`} className="w-full"><SelectValue placeholder="选择本页可用事实" /></SelectTrigger>
        <SelectContent><SelectGroup>{sources.map((item) => <SelectItem key={item.id} value={item.id}>{item.title}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
      {facts.data && (cursor || facts.data.next_cursor) ? <Pager label="事实证据" path={cursorPath} next={facts.data.next_cursor}
        onChange={(value) => { setSource(""); setCursor(value); }} disabled={facts.isFetching || command.isPending} /> : null}
      {facts.isError ? <ApiErrorAlert error={facts.error} onRetry={() => void facts.refetch()} /> : null}
    </Field>
    <Field><FieldLabel htmlFor={`${uid}-origin`}>样本性质</FieldLabel>
      <Select value={origin} onValueChange={(value) => setOrigin(value as typeof origin)} disabled={command.isPending}>
        <SelectTrigger id={`${uid}-origin`} className="sm:max-w-xs"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup><SelectItem value="project_evidence">项目来源样本</SelectItem>
          <SelectItem value="synthetic">合成样本</SelectItem></SelectGroup></SelectContent>
      </Select>
    </Field>
    <ResearchJsonFields maxMb={32} label="研究样本（JSON）" value={data} disabled={command.isPending} error={error}
      onError={setError} onChange={patch}
      help="导入完整交易日历及各项证据可知时间。因子数据使用实际核对的多头净收益，优势事件另附主题和市场周期，缺失收益留空。冻结后可下载原始样本。" />
    <InlineGroup align="stretch">
      <Button type="button" size="sm" variant="outline" disabled={Boolean(data) || command.isPending} onClick={() => patch(JSON.stringify({
        as_of: "", calendar: [], ...(detail.plan.kind === "factor" ? { factors: [{
          security: "", at: "", feature_known_at: "", exit_on: "", label_known_at: null, regime: "M2", parameter: "base",
          value: null, gross_return: null, net_return: null, benchmark_return: null, industry: null, market_cap: null,
        }] } : { events: [{
          event: "", strategy: detail.plan.strategy, regime: detail.plan.regime,
          at: "", conditions_known_at: "", exit_on: "", outcome_known_at: null, theme: "", cycle: "", values: {},
          net_return: null, benchmark_return: null, occupied_sessions: null, cash: false,
        }], health: [], portfolio: [] }),
      }, null, 2))}>填入字段模板</Button>
      <Button size="sm" type="submit" disabled={command.isPending || !data.trim() || !source}>{command.isPending ? "正在复算" : "复算并冻结结果"}</Button>
    </InlineGroup>
    {command.isError ? <ApiErrorAlert error={command.error} /> : null}
  </form>;
}
