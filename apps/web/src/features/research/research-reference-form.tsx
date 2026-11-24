"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Pager } from "@/components/ui/cursor-pager";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { fetchRuns } from "@/lib/api/program-runs";
import { addResearchReference, type ReferenceInput, type ResearchOperation } from "@/lib/api/research-projects";
import { formatChinaDateTime, nowChinaIsoString } from "@/lib/time";

export const researchOperationLabels: Record<ResearchOperation, string> = {
  "factor.evaluate": "因子评估",
  "strategy.run": "策略运行",
  "backtest.fixed": "固定回测",
};

export function ResearchReferenceForm({ token, owner, id, onSaved }: {
  token: string; owner: string; id: string; onSaved: () => void;
}) {
  const [kind, setKind] = useState<ReferenceInput["kind"]>("zotero");
  const [initialTime] = useState(nowChinaIsoString);
  const [date, setDate] = useState(initialTime.slice(0, 10));
  const [clock, setClock] = useState(initialTime.slice(11, 16));
  const [operation, setOperation] = useState<ResearchOperation>("strategy.run");
  const [cursor, setCursor] = useState("");
  const [runId, setRunId] = useState("");
  const query = useQuery({
    queryKey: ["research-run-options", owner, operation, cursor],
    queryFn: ({ signal }) => fetchRuns(token, "SUCCEEDED", cursor, signal, operation),
    enabled: kind === "quant",
    retry: false,
  });
  const runs = query.data?.items.filter((item) => item.has_result) ?? [];
  const command = useMutation({ mutationFn: (input: ReferenceInput) => addResearchReference(token, id, input), onSuccess: onSaved });
  const busy = command.isPending;
  const ready = kind === "quant" ? Boolean(runId) && !query.isError : Boolean(date) && Boolean(clock);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || busy) return;
    const data = new FormData(event.currentTarget);
    const title = String(data.get("title") ?? "").trim();
    command.mutate(kind === "quant" ? { kind, run_id: runId, title } : {
      kind, title, uri: String(data.get("uri") ?? "").trim(), known_at: `${date}T${clock}:00+08:00`,
    });
  }

  return (
    <form className="flex max-w-2xl flex-col gap-4" onSubmit={submit}>
      <FieldGroup>
        <Field>
          <FieldLabel htmlFor="reference-kind">引用类型</FieldLabel>
          <Select value={kind} disabled={busy} onValueChange={(value: ReferenceInput["kind"]) => { setKind(value); setRunId(""); }}>
            <SelectTrigger id="reference-kind"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              <SelectItem value="zotero">Zotero 材料</SelectItem>
              <SelectItem value="obsidian">Obsidian 笔记</SelectItem>
              <SelectItem value="quant">固定量化结果</SelectItem>
            </SelectGroup></SelectContent>
          </Select>
        </Field>
        <Field>
          <FieldLabel htmlFor="reference-title">引用名称</FieldLabel>
          <Input id="reference-title" name="title" required maxLength={160} disabled={busy} />
        </Field>
        {kind === "quant" ? <>
          <Field>
            <FieldLabel htmlFor="reference-operation">运行类型</FieldLabel>
            <Select value={operation} disabled={busy} onValueChange={(value: ResearchOperation) => {
              setOperation(value); setCursor(""); setRunId("");
            }}>
              <SelectTrigger id="reference-operation"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>
                {Object.entries(researchOperationLabels).map(([value, label]) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
              </SelectGroup></SelectContent>
            </Select>
          </Field>
          {query.isPending ? <LoadingState>正在读取已保存的运行</LoadingState> : null}
          {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
          {!query.isError && query.data && !runs.length ? (
            <EmptyState title="本页暂无可引用结果">可切换运行类型，或在程序运行中查看已保存的结果。</EmptyState>
          ) : null}
          {runs.length > 0 && !query.isError ? (
            <Field>
              <FieldLabel htmlFor="reference-run">已保存的运行</FieldLabel>
              <Select value={runId} onValueChange={setRunId} disabled={busy}>
                <SelectTrigger id="reference-run" className="max-w-full"><SelectValue placeholder="选择已成功且保存结果的运行" /></SelectTrigger>
                <SelectContent><SelectGroup>
                  {runs.map((run) => (
                    <SelectItem key={run.run_id} value={run.run_id}>
                      {run.fixed_strategy?.name ?? run.factor_evaluation?.factor ?? researchOperationLabels[operation]} · {formatChinaDateTime(run.finished_at)} · {run.run_id.slice(0, 8)}
                    </SelectItem>
                  ))}
                </SelectGroup></SelectContent>
              </Select>
            </Field>
          ) : null}
          {query.data && (cursor || query.data.next_cursor) ? (
            <Pager cursor={cursor} next={query.data.next_cursor} disabled={query.isFetching || busy}
              onChange={(value) => { setCursor(value); setRunId(""); }} />
          ) : null}
        </> : <>
          <Field>
            <FieldLabel htmlFor="reference-uri">原材料链接</FieldLabel>
            <Input id="reference-uri" name="uri" required maxLength={1600} disabled={busy}
              placeholder={kind === "zotero" ? "zotero://select/library/items/…" : "obsidian://open?vault=…&file=…"} />
            <FieldDescription>粘贴桌面应用生成的定位链接。</FieldDescription>
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field><FieldLabel htmlFor="reference-date">可得日期</FieldLabel>
              <DatePicker id="reference-date" aria-label="可得日期" value={date} onChange={setDate} disabled={busy} /></Field>
            <Field><FieldLabel htmlFor="reference-time">可得时间（北京时间）</FieldLabel>
              <Input id="reference-time" type="time" required value={clock} onChange={(event) => setClock(event.target.value)} disabled={busy} /></Field>
          </div>
        </>}
      </FieldGroup>
      {command.isError ? <ApiErrorAlert error={command.error} /> : null}
      <Button type="submit" className="w-fit" disabled={!ready || busy}>{busy ? "正在登记" : "保存引用"}</Button>
    </form>
  );
}
