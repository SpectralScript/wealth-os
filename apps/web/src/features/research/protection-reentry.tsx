import { useMutation, useQuery } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Pager } from "@/components/ui/cursor-pager";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { fetchHoldingStudies, fetchHoldingStudy } from "@/lib/api/holding-research";
import { registerReentry, type ReentryInput } from "@/lib/api/protection-research";

import type { JudgmentAccess } from "./research-evidence";

export function ReentryForm({ access, holding, study, symbol, caseId, arm, oldExit, onSaved }: {
  access: JudgmentAccess; holding: string; study: string; symbol: string; caseId: string; arm: string;
  oldExit: string; onSaved: () => void;
}) {
  const id = useId();
  const [cursor, setCursor] = useState("");
  const [replacement, setReplacement] = useState("");
  const [candidate, setCandidate] = useState("");
  const studies = useQuery({ queryKey: ["holding-studies", access.owner, access.id, cursor], retry: false,
    queryFn: ({ signal }) => fetchHoldingStudies(access.token, access.id, cursor, signal) });
  const selection = useQuery({ queryKey: ["holding-detail", access.owner, access.id, replacement], enabled: Boolean(replacement), retry: false,
    queryFn: ({ signal }) => fetchHoldingStudy(access.token, access.id, replacement, signal) });
  const pool = (studies.data?.items ?? []).filter((row) => row.id !== holding && row.evaluated_at);
  const cases = (selection.data?.report?.cases ?? []).filter((row) => row.symbol === symbol &&
    row.confirmed_at && Date.parse(row.confirmed_at) > Date.parse(oldExit) && row.confirmation);
  const chosen = cases.find((row) => row.case_id === candidate);
  const mutation = useMutation({ mutationFn: (input: ReentryInput) => registerReentry(access.token, access.id, holding, study, input), onSuccess: onSaved });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!chosen?.confirmation) return;
    const fields = new FormData(event.currentTarget);
    mutation.mutate({
      case_id: caseId, arm, new_study_id: replacement, new_case_id: chosen.case_id,
      evidence_id: chosen.confirmation.evidence_id, pattern: fields.get("pattern") === "pullback" ? "pullback" : "breakout",
      rationale: String(fields.get("rationale") ?? ""),
    });
  }

  return <form onSubmit={submit} className="flex flex-col gap-3">
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      <Field><FieldLabel htmlFor={`${id}-study`}>独立的持有研究</FieldLabel>
        <Select value={replacement} onValueChange={(value) => { setReplacement(value); setCandidate(""); }} disabled={!pool.length || mutation.isPending}>
          <SelectTrigger id={`${id}-study`} className="w-full"><SelectValue placeholder="选择另一项已回放的研究" /></SelectTrigger>
          <SelectContent><SelectGroup>{pool.map((row) => <SelectItem key={row.id} value={row.id}>{row.title}</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
        {studies.isError ? <ApiErrorAlert error={studies.error} onRetry={() => void studies.refetch()} /> : null}
        {studies.data && (cursor || studies.data.next_cursor) ? <Pager cursor={cursor} next={studies.data.next_cursor}
          onChange={(value) => { setCursor(value); setReplacement(""); setCandidate(""); }} disabled={studies.isFetching || mutation.isPending} /> : null}
      </Field>
      <Field><FieldLabel htmlFor={`${id}-case`}>清仓后确认的同证券候选</FieldLabel>
        <Select value={candidate} onValueChange={setCandidate} disabled={!cases.length || mutation.isPending}>
          <SelectTrigger id={`${id}-case`} className="w-full"><SelectValue placeholder="选择新确认" /></SelectTrigger>
          <SelectContent><SelectGroup>{cases.map((row) => <SelectItem key={row.case_id} value={row.case_id}>{row.symbol} · {row.case_id}</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
        {selection.isError ? <ApiErrorAlert error={selection.error} onRetry={() => void selection.refetch()} /> : null}
      </Field>
      <Field><FieldLabel htmlFor={`${id}-pattern`}>重新确认形态</FieldLabel>
        <Select defaultValue="breakout" name="pattern" disabled={mutation.isPending}>
          <SelectTrigger id={`${id}-pattern`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup><SelectItem value="breakout">原趋势重新突破</SelectItem>
            <SelectItem value="pullback">强势回踩修复</SelectItem></SelectGroup></SelectContent>
        </Select></Field>
      <Field><FieldLabel htmlFor={`${id}-rationale`}>新假设及独立依据</FieldLabel>
        <Textarea id={`${id}-rationale`} name="rationale" maxLength={1000} required rows={2} disabled={mutation.isPending} /></Field>
    </FieldGroup>
    <FieldDescription>先在另一个持有研究里登记清仓后的新假设及确认，再关联到这里。费用和价格差沿用新增盘面模拟成交。</FieldDescription>
    {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
    <Button type="submit" size="sm" className="w-fit" disabled={!chosen || mutation.isPending}>
      {mutation.isPending ? "正在登记" : "登记重新参与"}
    </Button>
  </form>;
}
