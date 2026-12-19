"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { SelectField } from "@/components/ui/select-field";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { downloadResearchJson } from "@/features/research/research-download";
import { ResearchJsonFields } from "@/features/research/research-json-fields";
import { boardPath, strategyLabel } from "@/features/strategies/strategy-board-config";
import {
  fetchPolicyCapitalCatalog, fetchPolicyCapitalSnapshot, fetchPolicyCapitalSnapshots, savePolicyCapitalSnapshot,
  type PolicyCapitalDetail, type PolicyCapitalInput, type PolicyCapitalMode, type PolicyCapitalReport,
} from "@/lib/api/policy-capital";
import { formatChinaDateTime } from "@/lib/time";

import { CapitalEvidence, CapitalFlows, CapitalHoldings, CapitalOverview, CapitalStudy, styles } from "./policy-capital-results";

const modes = { intraday: "盘中", after_close: "盘后" } as const;
const researchViews = {
  flows: { label: "ETF 资金与异动", content: CapitalFlows },
  holdings: { label: "持仓与区间", content: CapitalHoldings },
  evidence: { label: "公告与来源", content: CapitalEvidence },
  study: { label: "修复事件研究", content: CapitalStudy },
} as const;
const researchOptions = Object.entries(researchViews).map(([value, { label }]) => ({ value, label }));
type ResearchView = keyof typeof researchViews;

function PolicyCapitalResearchDetails({ report, initialView }: {
  report: PolicyCapitalReport; initialView: ResearchView;
}) {
  const [view, setView] = useState(initialView);
  const Content = researchViews[view].content;
  return <ContentLayout layout="grid" spacing="compact">
    <FieldGroup className="sm:w-64">
      <SelectField label="政策资金研究视图" value={view} options={researchOptions}
        onChange={(value) => setView(value as ResearchView)} />
    </FieldGroup>
    <Content report={report} />
  </ContentLayout>;
}

export function PolicyCapitalWorkspace() {
  const session = useSession();
  if (session.status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!session.accessToken || !session.user) return <LoginRequiredState>登录后查看政策资金研究截面。</LoginRequiredState>;
  const { id, roles } = session.user;
  return <PolicyCapitalPage key={id} owner={id} token={session.accessToken}
    canSave={roles.some((role) => role === "researcher" || role === "admin")} />;
}

function PolicyCapitalPage({ token, owner, canSave }: { token: string; owner: string; canSave: boolean }) {
  const stockLabel = useStockLabel();
  const client = useQueryClient();
  const id = useId();
  const [mode, setMode] = useState<PolicyCapitalMode | "all">("all");
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [selected, setSelected] = useState("public");
  const catalog = useQuery({
    queryKey: ["policy-capital-catalog", owner], staleTime: 5 * 60_000,
    queryFn: ({ signal }) => fetchPolicyCapitalCatalog(token, signal),
  });
  const list = useQuery({
    queryKey: ["policy-capital-snapshots", owner, mode, cursor],
    queryFn: ({ signal }) => fetchPolicyCapitalSnapshots(token, mode, cursor, signal),
  });
  const detailKey = (snapshot: string) => ["policy-capital-snapshot", owner, snapshot];
  const detail = useQuery({
    queryKey: detailKey(selected), enabled: selected !== "public",
    queryFn: ({ signal }) => fetchPolicyCapitalSnapshot(token, selected, signal),
  });
  const report = selected === "public" ? catalog.data?.example_report : detail.data?.report;
  const packet = selected === "public" ? catalog.data?.example : detail.data?.packet;
  return <ContentLayout layout="grid">
    <Card>
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
        <div className="min-w-0"><CardTitle asChild><h2>历史研究截面</h2></CardTitle>
          <CardDescription>查看已保存的研究和固定披露样本，核对原始材料与计算版本。</CardDescription></div>
        <InlineGroup align="stretch">
        {canSave && catalog.data?.import_enabled ? <ImportCapital token={token} example={catalog.data.example ?? undefined}
          selectedPacket={selected !== "public" ? detail.data?.packet : undefined}
          onSaved={(saved) => {
            client.setQueryData(detailKey(saved.snapshot.id), saved);
            setMode("all");
            setCursor("");
            setSelected(saved.snapshot.id);
            void client.invalidateQueries({ queryKey: ["policy-capital-snapshots", owner] });
          }} /> : null}
        {canSave && catalog.data && !catalog.data.import_enabled ? <Button asChild size="sm" variant="outline">
          <Link href="/data/sources?connector=research_file_import">配置资料导入来源</Link>
        </Button> : null}
        {packet && report ? <Button size="sm" variant="outline" onClick={() =>
          downloadResearchJson(`政策资金-${report.day}-${report.mode}.json`, detail.data && selected !== "public" ?
            detail.data : { packet, report })}>下载截面</Button> : null}
        </InlineGroup>
      </CardHeader>
      <CardContent layout="stack" spacing="compact">
        <FieldGroup className="grid gap-3 sm:grid-cols-[10rem_minmax(0,1fr)]">
          <Field><FieldLabel htmlFor={`${id}-mode`}>时段</FieldLabel>
            <Select value={mode} onValueChange={(value) => {
              setMode(value as PolicyCapitalMode | "all");
              setCursor("");
              setSelected("public");
            }}><SelectTrigger id={`${id}-mode`} className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>
                <SelectItem value="all">全部截面</SelectItem>
                <SelectItem value="intraday">盘中</SelectItem>
                <SelectItem value="after_close">盘后</SelectItem>
              </SelectGroup></SelectContent>
            </Select>
          </Field>
          <Field><FieldLabel htmlFor={`${id}-saved`}>选择截面</FieldLabel>
            <Select value={selected} onValueChange={setSelected}>
              <SelectTrigger id={`${id}-saved`} className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>
                <SelectItem value="public">公开披露样本 · 510300 年报与中报</SelectItem>
                {list.data?.items.map((item) => <SelectItem value={item.id} key={item.id}>
                  {item.title} · {modes[item.mode]} · {formatChinaDateTime(item.as_of)}
                </SelectItem>)}
              </SelectGroup></SelectContent>
            </Select>
          </Field>
        </FieldGroup>
        {list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} /> : null}
        {list.isSuccess && !list.data.items.length ? <p className="text-sm text-muted-foreground">此时段暂无个人截面。</p> : null}
        {list.data && (cursor || list.data.next_cursor) ? <Pager label="政策资金快照" path={cursorPath} next={list.data.next_cursor}
          onChange={(value) => { setCursor(value); setSelected("public"); }} disabled={list.isFetching} /> : null}
        {detail.data && selected !== "public" ? <p className="break-all text-sm text-muted-foreground">版本 {detail.data.snapshot.model_version} · 指纹 {detail.data.snapshot.fingerprint}</p> : null}
      </CardContent>
    </Card>
    {catalog.isError ? <ApiErrorAlert error={catalog.error} onRetry={() => void catalog.refetch()} /> : null}
    {selected !== "public" && detail.isError ? <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} /> : null}
    {!report && (catalog.isPending || selected !== "public" && detail.isPending) ? <LoadingState>正在读取研究截面</LoadingState> : null}
    {selected === "public" && catalog.isSuccess && !report ? <EmptyState title="公开披露来源尚未启用"
      actionItems={[{ href: "/data/sources?connector=policy_public_disclosure", label: "查看数据源" }]} /> : null}
    {report ? <>
      <CapitalOverview report={report} sample={selected === "public"} />
      <PolicyCapitalResearchDetails key={selected} report={report} initialView={selected === "public" ? "holdings" : "flows"} />
    </> : null}
    {catalog.data ? <Card>
      <CardHeading level={2} title="监测口径" />
      <CardContent className="flex flex-col gap-3 text-sm">
        <details><summary className="cursor-pointer font-medium">建议宽基观察池</summary>
          <dl className="mt-3 grid gap-3 sm:grid-cols-2">{catalog.data.baskets.map((row) => <div key={row.index}>
            <dt className="font-medium">{row.index} · {styles[row.style] ?? row.style}</dt>
            <dd className="break-words text-muted-foreground">{row.symbols.map((code) => stockLabel(code)).join("、")}</dd>
          </div>)}</dl>
        </details>
        <details><summary className="cursor-pointer font-medium">已登记的主体与账户</summary>
          <ul className="mt-3 flex flex-col gap-1 text-muted-foreground">{catalog.data.entities.map((row) =>
            <li key={row.id}>{row.name} · {row.tier === "stabilization" ? "核心稳市主体" : row.tier === "capital_operator" ? "国资运营主体" : "长期配置主体"}</li>)}</ul>
        </details>
        <InlineGroup align="stretch">
          {([
            ["B1", "比较大小盘与宽基流向"], ["C1", "核对权重与市场广度"],
            ["D1", "复核市场修复"], ["F1", "对照短线情绪"],
          ] as const).map(([code, purpose]) => <Button asChild key={code} size="sm" variant="outline">
            <Link href={boardPath(code)} title={purpose}>{strategyLabel(code)}</Link>
          </Button>)}
        </InlineGroup>
      </CardContent>
    </Card> : null}
  </ContentLayout>;
}

function readPacket(text: string): PolicyCapitalInput {
  const raw = JSON.parse(text);
  const data = raw?.packet ?? raw;
  if (!data || typeof data.title !== "string" || !data.title.trim() || typeof data.as_of !== "string"
      || typeof data.day !== "string" || !["intraday", "after_close"].includes(data.mode)
      || !Array.isArray(data.calendar)) throw Error("请填写标题、研判日、含时区的截止时间、运行模式与交易日历。");
  return data as PolicyCapitalInput;
}

function ImportCapital({ token, example, selectedPacket, onSaved }: {
  token: string; example?: PolicyCapitalInput; selectedPacket?: PolicyCapitalInput; onSaved: (detail: PolicyCapitalDetail) => void;
}) {
  const [open, setOpen] = useState(false);
  const [packet, setPacket] = useState("");
  const [error, setError] = useState("");
  const save = useMutation({ mutationFn: (input: PolicyCapitalInput) => savePolicyCapitalSnapshot(token, input),
    onSuccess: (detail) => { onSaved(detail); setOpen(false); setPacket(""); },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try { save.mutate(readPacket(packet)); }
    catch (reason) { setError(reason instanceof SyntaxError ? "JSON 格式有误，请核对后重试。" : (reason as Error).message); }
  }
  return <Dialog open={open} onOpenChange={setOpen}>
    <DialogTrigger asChild><Button size="sm">导入资料</Button></DialogTrigger>
    <DialogContent size="form">
      <DialogHeader><DialogTitle>导入政策资金资料</DialogTitle>
        <DialogDescription>计算后保存原始资料、模型版本和结果，可重开同一截面复核。</DialogDescription></DialogHeader>
      <form onSubmit={submit} className="flex min-w-0 flex-col gap-3">
        <ResearchJsonFields label="截面资料（JSON）" help="以原始份额、单位净值、人民币元和北京时间登记。每条观察须包含来源及可知时点。阅读样本可核对持仓与上下限字段。"
          value={packet} onChange={(text) => { setPacket(text); setError(""); save.reset(); }}
          onError={setError} error={error} maxMb={12} disabled={save.isPending} />
        {save.isError ? <ApiErrorAlert error={save.error} /> : null}
        <InlineGroup align="stretch">
          {example ? <Button type="button" size="sm" variant="outline" disabled={save.isPending} onClick={() => {
            setPacket(JSON.stringify(example, null, 2)); setError(""); save.reset();
          }}>填入公开样本</Button> : null}
          {selectedPacket ? <Button type="button" size="sm" variant="outline" disabled={save.isPending} onClick={() => {
            setPacket(JSON.stringify(selectedPacket, null, 2)); setError(""); save.reset();
          }}>载入当前截面</Button> : null}
          <Button type="button" size="sm" variant="outline" onClick={() => downloadResearchJson("政策资金资料模板.json", {
            title: "", day: "", as_of: "", mode: "after_close", minute: "10:00:00", calendar: [],
            funds: [{ symbol: "", name: "", index: "", style: "large", effective_on: "", role: "monitor" }],
            sources: [{ id: "", title: "", url: "", kind: "exchange", published_at: "", available_at: "", location: "" }],
            daily: [{ symbol: "", day: "", known_at: "", source_id: "", shares: null, nav: null, units_status: "unknown" }],
            intraday: [{ symbol: "", observed_at: "", known_at: "", source_id: "", turnover: "", price: null, iopv: null, iopv_at: null }],
            market: [{ day: "", observed_at: "", known_at: "", source_id: "", market_return: null, large_return: null,
              stock_median: null, breadth: null, new_low_ratio: null, drawdown60: null, opening: null, close: null, low: null }],
            holdings: [{ holder: "", symbol: "", report_on: "", known_at: "", source_id: "", scope: "listed_etf",
              purpose: "unknown", units: "", total_units: null, price: null, industry: null, comparable_with_previous: false,
              valuation_basis: null }],
            caps: [{ symbol: "", earlier_on: "", report_on: "", known_at: "", source_id: "", entity_ids: [],
              institutional_units: "", total_units: "", excludes_link_fund: true, includes_all_target_accounts: false, same_share_basis: false }],
            events: [{ id: "", title: "", occurred_at: "", known_at: "", source_id: "", kind: "intention", entity_id: null, symbol: null }],
            cohort_start: null, benchmark_symbol: "000300.SH", round_trip_bps: 30,
          })}>下载资料模板</Button>
          <Button type="submit" size="sm" disabled={!packet.trim() || save.isPending}>{save.isPending ? "正在计算" : "计算并保存"}</Button>
        </InlineGroup>
      </form>
    </DialogContent>
  </Dialog>;
}
