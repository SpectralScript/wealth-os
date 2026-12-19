"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState } from "react";

import { DatePickerField } from "@/components/ui/date-picker-field";
import { TextareaField } from "@/components/ui/input-field";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { AccountSelect } from "@/features/portfolio/account-select";
import { ApiClientError, createRequestId } from "@/lib/api/core";
import { DataPlatformClient } from "@/lib/api/data-platform";
import { previewOutcome, recordOutcome, type OutcomeCreate, type OutcomeRead, type OutcomeSources, type ReviewTradeRef } from "@/lib/api/decision-outcomes";
import { fetchExternalFact, fetchExternalFacts } from "@/lib/api/external-facts";
import type { DecisionRead } from "@/lib/api/investment-decisions";
import { fetchValuations } from "@/lib/api/portfolio-valuations";
import { formatChinaDateTime } from "@/lib/time";

import { DecisionOutcomeEvidence, outcomeLabel } from "./decision-outcome-evidence";

const choices = ["completed", "partial", "not_executed", "deviated"] as const;
const none = "none";

type TradeChoice = ReviewTradeRef & { label: string };
type ActionFields = { key: string; description: string; due_on: string };

export function DecisionOutcomeForm({ token, owner, decision, replaces, onSaved, onCancel, onConflict, onUseLatest }: {
  token: string; owner: string; decision: DecisionRead; replaces?: string;
  onSaved: (record: OutcomeRead) => void;
  onCancel: () => void; onConflict: () => void; onUseLatest?: () => void;
}) {
  const { portfolio_id: portfolio, account_id: account } = decision.evidence;
  const [status, setStatus] = useState<OutcomeCreate["status"]>();
  const [selected, setSelected] = useState<TradeChoice[]>([]);
  const [valuation, setValuation] = useState("");
  const [benchmark, setBenchmark] = useState("");
  const [symbol, setSymbol] = useState("");
  const [assessment, setAssessment] = useState("");
  const [difference, setDifference] = useState("");
  const [review, setReview] = useState("");
  const [actions, setActions] = useState<ActionFields[]>([]);
  const request = useRef<{ body: string; key: string } | null>(null);
  const preview = useMutation({ mutationFn: (payload: OutcomeSources) => previewOutcome(token, payload) });
  const save = useMutation({
    mutationFn: (payload: OutcomeCreate) => {
      const body = JSON.stringify(payload);
      if (request.current?.body !== body) request.current = { body, key: createRequestId() };
      return recordOutcome(token, payload, request.current.key);
    },
    onSuccess: onSaved,
    onError: (error) => {
      if (error instanceof ApiClientError && error.status === 409) onConflict();
    },
  });
  const scope = { token, owner, portfolio, account };
  const busy = preview.isPending || save.isPending;
  const usesTrades = Boolean(status && status !== "not_executed");
  const retiredAt = preview.data?.evidence.decision_retired_at;
  const needsDeviation = Boolean(retiredAt && status !== "deviated" &&
    preview.data?.evidence.trades.some((row) => Date.parse(row.trade.traded_at) > Date.parse(retiredAt)));
  const needsDifference = status === "partial" || status === "deviated";
  const canPreview = Boolean(status) && (!usesTrades || selected.length > 0)
    && (!benchmark || /^[A-Z0-9][A-Z0-9._-]{0,39}$/i.test(symbol.trim()));
  const canSave = !onUseLatest && !needsDeviation && Boolean(status && assessment.trim() && review.trim())
    && (!needsDifference || Boolean(difference.trim())) && actions.every((item) => item.description.trim());
  function changed() {
    preview.reset();
    save.reset();
  }
  function selectTrades(next: TradeChoice[]) {
    changed();
    setSelected(next);
    setValuation("");
    setBenchmark("");
  }
  function requestPreview() {
    if (!canPreview || busy) return;
    save.reset();
    preview.mutate({
      portfolio_id: portfolio, account_id: account, decision_id: decision.id,
      decision_evidence_hash: decision.evidence_hash,
      trades: usesTrades ? selected.map(({ batch_id, posting_id, row_number }) => ({ batch_id, posting_id, row_number })) : [],
      actual_valuation_id: valuation || null,
      benchmark: benchmark ? { reference_id: benchmark, symbol: symbol.trim() } : null,
    });
  }
  function submit() {
    if (!canSave || !preview.data || !preview.variables || !status || busy) return;
    save.mutate({
      ...preview.variables, evidence_hash: preview.data.evidence_hash, replaces_id: replaces, status,
      assessment: assessment.trim(), difference: difference.trim() || null, review: review.trim(),
      actions: actions.map((item) => ({ description: item.description.trim(), due_on: item.due_on || null })),
    });
  }
  function updateAction(key: string, update: Partial<ActionFields>) {
    setActions((rows) => rows.map((row) => row.key === key ? { ...row, ...update } : row));
  }
  return <>
    <Card id="outcome-form">
      <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
        <CardTitle asChild><h2>{replaces ? "追加复核" : "核验执行结果"}</h2></CardTitle>
        <Button type="button" variant="outline" size="sm" disabled={busy} onClick={onCancel}>取消复核</Button>
      </CardHeader>
      <CardContent layout="stack">
        {onUseLatest && <Alert>
          <AlertTitle>已保存的复核版本已更新</AlertTitle>
          <AlertDescription className="flex flex-col items-start gap-2">
            <p>草稿已保留。请以新版为基础重新预览后再保存。</p>
            <Button type="button" size="sm" variant="outline" disabled={busy}
              onClick={() => { changed(); onUseLatest(); }}>以新版为基础继续</Button>
          </AlertDescription>
        </Alert>}
        <form className="flex flex-col gap-4" onSubmit={(event) => { event.preventDefault(); requestPreview(); }}>
          <FieldGroup>
            <AccountSelect id="outcome-status" label="人工核验结果" value={status} disabled={busy}
              options={choices.filter((id) => decision.outcome === "approved" || id === "not_executed")
                .map((id) => ({ id, name: outcomeLabel[id] }))}
              onChange={(value) => {
                if (value === "not_executed") selectTrades([]);
                else changed();
                setStatus(choices.find((choice) => choice === value));
              }} />
            {usesTrades && <TradePicker {...scope} decision={decision} selected={selected} onSelected={selectTrades} disabled={busy} />}
            {selected.length > 0 && <ValuationPicker {...scope} selected={selected} value={valuation}
              onChange={(id) => { changed(); setValuation(id); setBenchmark(""); }} disabled={busy} />}
            {valuation && <BenchmarkPicker {...scope} benchmark={benchmark} symbol={symbol}
              onBenchmark={(id) => { changed(); setBenchmark(id); }} onSymbol={(value) => { changed(); setSymbol(value); }} disabled={busy} />}
          </FieldGroup>
          <div><Button type="submit" disabled={!canPreview || busy}>{preview.isPending ? "正在核对…" : "预览核验证据"}</Button></div>
        </form>
        {preview.isError && <ApiErrorAlert error={preview.error} onRetry={requestPreview} />}
      </CardContent>
    </Card>
    {preview.data && <>
      <DecisionOutcomeEvidence record={preview.data} />
      <Card>
        <CardHeading level={2} title="保存人工复盘" />
        <CardContent>
          <form className="flex flex-col gap-4" onSubmit={(event) => { event.preventDefault(); submit(); }}>
            <FieldGroup layout="pair">
              <TextareaField label="核验依据" id="outcome-assessment" value={assessment} maxLength={1000} required disabled={busy}
                onChange={(event) => setAssessment(event.target.value)} />
              <TextareaField label={needsDifference ? "差异与原因" : "差异与原因（可选）"} id="outcome-difference" value={difference} maxLength={1000} required={needsDifference} disabled={busy}
                onChange={(event) => setDifference(event.target.value)} />
              <Field className="sm:col-span-2"><FieldLabel htmlFor="outcome-review">复盘结论</FieldLabel>
                <Textarea id="outcome-review" value={review} maxLength={1000} required disabled={busy}
                  onChange={(event) => setReview(event.target.value)} /></Field>
            </FieldGroup>
            <section aria-label="改进行动" className="flex flex-col gap-3">
              {actions.map((row, index) => <FieldGroup key={row.key} className="grid items-start gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto]">
                <Field><FieldLabel htmlFor={`outcome-action-${row.key}`}>改进行动 {index + 1}</FieldLabel>
                  <Input id={`outcome-action-${row.key}`} value={row.description} maxLength={1000} required disabled={busy}
                    onChange={(event) => updateAction(row.key, { description: event.target.value })} /></Field>
                <DatePickerField label="期限（可选）" aria-label={`行动 ${index + 1} 期限`} id={`outcome-due-${row.key}`} value={row.due_on}
                  onChange={(value) => updateAction(row.key, { due_on: value })} disabled={busy} />
                <Button type="button" variant="outline" className="sm:mt-6" disabled={busy}
                  onClick={() => setActions((rows) => rows.filter((item) => item.key !== row.key))}>移除行动 {index + 1}</Button>
              </FieldGroup>)}
              <div><Button type="button" variant="outline" disabled={busy || actions.length >= 5}
                onClick={() => setActions((rows) => [...rows, { key: createRequestId(), description: "", due_on: "" }])}>添加改进行动</Button></div>
            </section>
            {needsDeviation && <p role="status" className="text-sm text-muted-foreground">所选成交发生于决定退役之后，请填写执行偏差。</p>}
            {save.isError && !onUseLatest && <ApiErrorAlert error={save.error} onRetry={submit} />}
            {!onUseLatest && save.error instanceof ApiClientError && save.error.status === 409 &&
              <div><Button type="button" variant="outline" onClick={requestPreview}>重新预览证据</Button></div>}
            <div><Button type="submit" disabled={busy || !canSave}>{save.isPending ? "正在保存…" : "保存人工复盘"}</Button></div>
          </form>
        </CardContent>
      </Card>
    </>}
  </>;
}

type Scope = { token: string; owner: string; portfolio: string; account: string };

function TradePicker({ token, owner, portfolio, account, decision, selected, onSelected, disabled }: Scope & {
  decision: DecisionRead; selected: TradeChoice[]; onSelected: (next: TradeChoice[]) => void; disabled: boolean;
}) {
  const stockLabel = useStockLabel();
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [batchId, setBatchId] = useState("");
  const query = useQuery({
    queryKey: ["outcome-batches", owner, account, cursor],
    queryFn: ({ signal }) => fetchExternalFacts(token, portfolio, account, cursor, signal), retry: false,
  });
  const batch = useQuery({
    queryKey: ["outcome-batch", owner, account, batchId],
    queryFn: ({ signal }) => fetchExternalFact(token, portfolio, account, batchId, signal), enabled: Boolean(batchId), retry: false,
  });
  const options = (query.data?.items ?? []).filter((row) => row.status === "confirmed").map((row) => ({
    id: row.id, name: `${row.source_file_name} · ${row.period_end}`,
  }));
  const posting = batch.data?.status === "confirmed" ? batch.data.postings.find((item) => item.action === "confirm") : undefined;
  const eligible = batch.data?.rows.filter((row) => row.record_type === "trade"
    && Date.parse(String(row.normalized_data.traded_at)) >= Date.parse(decision.confirmed_at)) ?? [];
  const params = new URLSearchParams({ portfolio, account });
  return <ContentLayout spacing="compact">
    {query.isPending && <LoadingState>正在读取确认账单</LoadingState>}
    {query.isError && <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />}
    {query.isSuccess && !options.length && <EmptyState title="当前页无已确认账单"
      action={<Button asChild variant="outline"><Link href={`/decisions/external-facts?${params}`}>查看离线账单</Link></Button>}>
      先确认本人账户的券商账单。
    </EmptyState>}
    <AccountSelect id="outcome-batch" label="已确认账单批次" value={batchId} options={options} onChange={setBatchId} disabled={disabled} />
    {(cursor || query.data?.next_cursor) && <Pager label="外部事实" path={cursorPath} next={query.data?.next_cursor ?? null}
      onChange={(value) => { setCursor(value); setBatchId(""); }} disabled={disabled} />}
    {batchId && batch.isPending && <LoadingState>正在读取已确认成交</LoadingState>}
    {batch.isError && <ApiErrorAlert error={batch.error} onRetry={() => void batch.refetch()} />}
    {batch.data && (!posting || !eligible.length) && <p className="text-sm text-muted-foreground">该批次暂无符合决定时间的有效成交。</p>}
    {posting && eligible.map((row) => {
      const id = `outcome-trade-${row.row_number}`;
      const chosen = selected.some((item) => item.posting_id === posting.id && item.row_number === row.row_number);
      const label = `第 ${row.row_number} 行 · ${stockLabel(String(row.normalized_data.symbol ?? "—"))} · ${row.normalized_data.side === "buy" ? "买入" : "卖出"} ${row.normalized_data.quantity}`;
      return <Field key={id} orientation="horizontal">
        <Checkbox id={id} checked={chosen} disabled={disabled || (!chosen && selected.length >= 12)}
          onCheckedChange={(checked) => onSelected(checked === true
            ? [...selected, { batch_id: batchId, posting_id: posting.id, row_number: row.row_number, label }]
            : selected.filter((item) => item.posting_id !== posting.id || item.row_number !== row.row_number))} />
        <FieldLabel htmlFor={id}>{label}</FieldLabel>
      </Field>;
    })}
    {selected.length > 0 && <div className="flex flex-col items-start gap-2">
      <p className="text-sm text-muted-foreground">已关联 {selected.length} 条成交</p>
      <ul className="flex flex-col gap-2">
        {selected.map((item) => <li key={`${item.posting_id}:${item.row_number}`}>
          <Button type="button" size="sm" variant="outline" disabled={disabled}
            onClick={() => onSelected(selected.filter((row) => row !== item))}>移除 {item.label}</Button>
        </li>)}
      </ul>
    </div>}
  </ContentLayout>;
}

function ValuationPicker({ token, owner, portfolio, account, selected, value, onChange, disabled }: Scope & {
  selected: TradeChoice[]; value: string; onChange: (id: string) => void; disabled: boolean;
}) {
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const query = useQuery({
    queryKey: ["outcome-valuations", owner, account, cursor],
    queryFn: ({ signal }) => fetchValuations(token, portfolio, account, cursor || null, signal), retry: false,
  });
  const options = (query.data?.items ?? []).filter((row) => selected.some((item) => item.posting_id === row.checkpoint_id))
    .map((row) => ({ id: row.id, name: `${formatChinaDateTime(row.valued_at)} · ${row.id.slice(0, 8)}` }));
  return <ContentLayout spacing="compact">
    {query.isError && <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />}
    <AccountSelect id="outcome-valuation" label="执行后估值（可选）" value={value || none}
      options={[{ id: none, name: "本次只核对成交" }, ...options]}
      onChange={(id) => onChange(id === none ? "" : id)} disabled={disabled || query.isPending} />
    {(cursor || query.data?.next_cursor) && <Pager label="估值记录" path={cursorPath} next={query.data?.next_cursor ?? null}
      onChange={(next) => { onChange(""); setCursor(next); }} disabled={disabled} />}
  </ContentLayout>;
}

function BenchmarkPicker({ token, owner, benchmark, symbol, onBenchmark, onSymbol, disabled }: Scope & {
  benchmark: string; symbol: string; onBenchmark: (id: string) => void; onSymbol: (value: string) => void; disabled: boolean;
}) {
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const query = useQuery({
    queryKey: ["outcome-benchmark-versions", owner, cursor],
    queryFn: ({ signal }) => new DataPlatformClient(token).listFixedDataVersions("cn_index_daily_bars", cursor || null, signal),
    retry: false,
  });
  return <ContentLayout spacing="compact">
    {query.isError && <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />}
    <FieldGroup layout="pair">
      <AccountSelect id="outcome-benchmark" label="固定价格指数版本（可选）" value={benchmark || none}
        options={[{ id: none, name: "本次不附区间归因" }, ...(query.data?.items ?? []).map((row) => ({ id: row.id, name: row.label }))]}
        onChange={(id) => onBenchmark(id === none ? "" : id)} disabled={disabled || query.isPending} />
      {benchmark && <Field><FieldLabel htmlFor="outcome-index-symbol">指数代码</FieldLabel>
        <Input id="outcome-index-symbol" value={symbol} maxLength={40} required disabled={disabled}
          onChange={(event) => onSymbol(event.target.value)} />
        <FieldDescription>使用该固定价格指数版本中的代码。</FieldDescription>
      </Field>}
    </FieldGroup>
    {(cursor || query.data?.next_cursor) && <Pager label="数据版本" path={cursorPath} next={query.data?.next_cursor ?? null}
      onChange={(next) => { onBenchmark(""); setCursor(next); }} disabled={disabled} />}
  </ContentLayout>;
}
