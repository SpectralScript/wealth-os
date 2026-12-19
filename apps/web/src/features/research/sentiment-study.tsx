import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import { fetchResearchEvidencePage, fetchSentimentStudy, replaySentimentStudy, type SentimentReplayInput, type SentimentReview, type SentimentStudyDetail } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { evidenceKey, type JudgmentAccess } from "./research-evidence";
import { downloadResearchJson } from "./research-download";
import { ResearchJsonFields } from "./research-json-fields";
import { boards, sentimentModules, sentimentNames } from "./sentiment-plan-fields";
import { sentimentCycleLabel, phases, SentimentCandidates, SentimentMeasures, SentimentReplayTables, SentimentTimeline, sentimentVariantLabel } from "./sentiment-results";

const reviewStates = { cash: "现金观察", observe: "条件观察", research: "研究候选", source_unavailable: "来源当前不可用" };

export function SentimentStudy({ access, versionId, review }: { access: JudgmentAccess; versionId: string; review: SentimentReview }) {
  const [open, setOpen] = useState(false);
  const query = useQuery({ queryKey: ["sentiment-events-study", access.owner, access.id, versionId], enabled: open, retry: false,
    queryFn: ({ signal }) => fetchSentimentStudy(access.token, access.id, versionId, signal) });
  const current = query.data?.review ?? review;
  const unavailable = current.state === "source_unavailable" || review.state === "source_unavailable";
  const detail = query.data;
  return <section aria-label="短线情绪研究" className="flex min-w-0 flex-col gap-3 border-t border-border pt-3 text-sm">
    <InlineGroup>
      <h4 className="font-semibold">{strategyDisplayCode(current.scope)} · {sentimentNames[current.scope]}</h4>
      <Badge variant={unavailable ? "destructive" : "outline"}>{unavailable ? reviewStates.source_unavailable : reviewStates[current.state]}</Badge>
      <span className="text-muted-foreground">{current.formed_on} · {current.cycle_state ? sentimentCycleLabel(current.cycle_state) : current.phase ? phases[current.phase] : "阶段待齐"}
        {current.cycle_score != null ? ` · SES ${current.cycle_score.toFixed(1)}` : ""} · {unavailable ? 0 : current.candidate_count} 个候选</span>
    </InlineGroup>
    {current.module_counts && !unavailable ? <ul className="flex flex-wrap gap-x-4 gap-y-1 text-muted-foreground">
      {(Object.keys(current.module_counts) as (keyof typeof sentimentModules)[]).map((code) =>
        <li key={code}>{strategyDisplayCode(code)} · {sentimentModules[code]} {current.module_counts?.[code]} 只</li>)}
    </ul> : null}
    <InlineGroup align="stretch">
      <Button type="button" size="sm" variant="outline" aria-expanded={open} onClick={() => setOpen((previous) => !previous)}>
        {open ? "收起短线研究" : "查看短线研究"}
      </Button>
      <Button asChild size="sm" variant="outline"><Link href={`/research/projects/${access.id}?evidence=${current.evidence_id}#evidence`}>核对历史截面</Link></Button>
      {open && detail ? <Button type="button" size="sm" variant="outline" onClick={() =>
        downloadResearchJson(`短线截面-${strategyDisplayCode(current.scope)}-${current.formed_on}.json`, detail)}>下载冻结截面</Button> : null}
    </InlineGroup>
    {open ? <>
      {query.isPending ? <LoadingState>正在读取冻结的情绪研究</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {detail ? <>
        {unavailable ? <Alert><AlertDescription>来源当前不可用。可以查阅冻结的历史记录。</AlertDescription></Alert> : null}
        <p className="text-muted-foreground">
          {boards[detail.result.segment.board]} · {detail.result.segment.band}% 档 · {detail.result.segment.rule_period} · {formatChinaDateTime(detail.result.as_of)}（北京时间） · {detail.result.engine_version}
        </p>
        <SentimentMeasures result={detail.result} />
        {current.scope === "F2" || detail.plan.snapshot.events?.length ? <SentimentTimeline
          result={detail.result} events={detail.plan.snapshot.events ?? []} project={access.id} /> : null}
        <SentimentCandidates result={detail.result} />
        {access.canManage && !unavailable ? <SentimentReplay access={access} versionId={versionId} detail={detail} /> : null}
      </> : null}
    </> : null}
  </section>;
}

function readReplay(value: string): SentimentReplayInput | undefined {
  try {
    const raw = JSON.parse(value);
    const data = raw?.input ?? raw;
    if (data?.as_of && ["sessions", "quotes", "marks", "instruments"].every((key) => Array.isArray(data[key]))) return data;
  } catch {
    return undefined;
  }
}

function SentimentReplay({ access, versionId, detail }: { access: JudgmentAccess; versionId: string; detail: SentimentStudyDetail }) {
  const id = useId();
  const [opened, setOpened] = useState(false);
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [sourceId, setSourceId] = useState(detail.plan.evidence_id);
  const evidence = useQuery({
    queryKey: [...evidenceKey(access), "page", cursor],
    queryFn: ({ signal }) => fetchResearchEvidencePage(access.token, access.id, cursor, signal),
    enabled: opened, retry: false,
  });
  const eligible = evidence.data?.items.filter((item) => item.category === "fact" &&
    item.source.state === "available" && item.id !== detail.plan.evidence_id) ?? [];
  const [value, setValue] = useState("");
  const [error, setError] = useState("");
  const [horizon, setHorizon] = useState("1");
  const [variant, setVariant] = useState("");
  const core = detail.result.engine_version === "sentiment-events-v2";
  const confirmationTime = detail.plan.policy?.confirmation_time ?? "10:00";
  const command = useMutation({ mutationFn: (input: SentimentReplayInput) => replaySentimentStudy(access.token, access.id, versionId, input) });
  const choices = command.data?.comparisons.filter((row) => row.horizon === Number(horizon)).map((row) => row.variant) ?? [];
  const selected = choices.includes(variant) ? variant : choices[1] && core ? choices[2] ?? choices[1] : choices.at(-1) ?? "";
  const patch = (value: string) => { setValue(value); setError(""); };
  function run(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const packet = readReplay(value);
    if (!packet) { setError("请提供回放截止、交易会话、分钟盘口及每日结算数组。"); return; }
    setError("");
    command.mutate({ ...packet, evidence_id: sourceId });
  }
  return <details className="border-t border-border pt-3" onToggle={(event) => setOpened(event.currentTarget.open)}>
    <summary className="cursor-pointer font-medium">分钟盘口与隔夜回放</summary>
    <form className="mt-3 flex min-w-0 flex-col gap-3" onSubmit={run}>
      <Field>
        <FieldLabel htmlFor={`${id}-source`}>回放资料来源</FieldLabel>
        <Select value={sourceId} onValueChange={setSourceId} disabled={command.isPending}>
          <SelectTrigger id={`${id}-source`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>
            <SelectItem value={detail.plan.evidence_id}>沿用冻结资料来源</SelectItem>
            {eligible.map((item) => <SelectItem key={item.id} value={item.id}>{item.title}</SelectItem>)}
          </SelectGroup></SelectContent>
        </Select>
        {evidence.data && (cursor || evidence.data.next_cursor) ? <Pager label="研究证据" path={cursorPath} next={evidence.data.next_cursor}
          onChange={(value) => { setSourceId(detail.plan.evidence_id); setCursor(value); }} disabled={evidence.isFetching || command.isPending} /> : null}
        {evidence.isError ? <ApiErrorAlert error={evidence.error} onRetry={() => void evidence.refetch()} /> : null}
      </Field>
      <ResearchJsonFields maxMb={32} label="盘口、队列及后续反馈（JSON）" value={value} disabled={command.isPending} error={error}
        onChange={patch} onError={setError} help={core
          ? `次交易日 ${confirmationTime} 确认，下一分钟按当时的盘口、价格笼子、权益状态及历史交易制度模拟。逐日收盘资料用于后续跟踪与退出。`
          : "模拟在次交易日 09:31 查找已知盘口。提供逐日原价结算及历史交易制度，限价排队另附下单后的同价成交与撤单记录。"} />
      <InlineGroup align="stretch">
        <Button type="button" size="sm" variant="outline" disabled={Boolean(value) || command.isPending} onClick={() => patch(JSON.stringify({
          as_of: "",
          sessions: detail.plan.snapshot.calendar.filter((day) => day > detail.result.formed_on),
          observations: [], themes: [], events: [], instruments: [{ symbol: "", exchange: "SSE", board: detail.result.segment.board,
            risk_warning: false, known_at: "" }],
          quotes: [{ symbol: "", at: "", known_at: "", bid: null, ask: null, bid_shares: 0, ask_shares: 0,
            upper: "", lower: "", suspended: false, source_version: "",
            ...(core ? { buy_ceiling: "", sell_floor: "", corporate_action: null } : {}) }],
          marks: [{ symbol: "", day: "", known_at: "", opening: "", close: "", upper: "", lower: "",
            corporate_action: false, source_version: "" }],
          queues: [],
          ...(core ? { confirmations: [{ symbol: "", theme: "", at: "", known_at: "", opening: "", price: "", vwap: "",
            turnover: "", median_turnover: "", theme_excess: "", strong_feedback: "",
            stop: "", target: "", risk_veto: null, source_version: "" }] } : {}),
        }, null, 2))}>填入字段模板</Button>
        <Button type="submit" size="sm" disabled={!value.trim() || command.isPending}>{command.isPending ? "正在回放" : "运行回放"}</Button>
      </InlineGroup>
    </form>
    {command.isError ? <ApiErrorAlert error={command.error} /> : null}
    {command.data ? <div className="mt-4 flex min-w-0 flex-col gap-3" aria-live="polite">
      <FieldGroup layout="pair">
        <Field><FieldLabel htmlFor={`${id}-horizon`}>持有窗口</FieldLabel>
          <Select value={horizon} onValueChange={setHorizon}><SelectTrigger id={`${id}-horizon`} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>{detail.result.holding_windows.map((days) =>
              <SelectItem key={days} value={String(days)}>{days} 个交易日</SelectItem>)}</SelectGroup></SelectContent>
          </Select>
        </Field>
        <Field><FieldLabel htmlFor={`${id}-variant`}>订单明细方案</FieldLabel>
          <Select value={selected} onValueChange={setVariant}><SelectTrigger id={`${id}-variant`} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>{choices.map((choice) =>
              <SelectItem key={choice} value={choice}>{sentimentVariantLabel(choice)}</SelectItem>)}</SelectGroup></SelectContent>
          </Select>
        </Field>
      </FieldGroup>
      <SentimentReplayTables result={command.data} horizon={Number(horizon)} variant={selected} />
      <Button type="button" size="sm" variant="outline" className="w-fit" onClick={() =>
        downloadResearchJson(`短线回放-${strategyDisplayCode(detail.result.scope)}-${detail.result.formed_on}.json`, {
          plan: detail.plan, input: command.variables, result: command.data,
        })}>下载模拟回放</Button>
      <details><summary className="cursor-pointer font-medium">后续情绪反馈</summary>
        <SentimentMeasures result={command.data.updated} />
      </details>
      {command.data.events.length ? <details><summary className="cursor-pointer font-medium">后续公开事件与修订</summary>
        <SentimentTimeline result={command.data.updated} events={command.data.events} project={access.id} />
      </details> : null}
      <p className="break-all text-muted-foreground">回放指纹 {command.data.input_fingerprint}</p>
    </div> : null}
  </details>;
}
