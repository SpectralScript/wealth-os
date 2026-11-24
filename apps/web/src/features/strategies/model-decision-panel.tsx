import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { ApiClientError } from "@/lib/api/core";
import { COMPARISONS_PATH, fetchComparison, fetchComparisons } from "@/lib/api/model-comparisons";
import { fetchModelDecisions, saveModelDecision, type ModelDecision, type ModelDecisionCommand } from "@/lib/api/strategy-versions";

const actions = {
  adopt: "采用固定模型",
  pause: "暂停当前模型",
  retire: "退役当前模型",
  rollback: "回滚至历史采用",
} as const;
const statuses = { active: "已采用", paused: "已暂停", retired: "已退役" };
type Action = keyof typeof actions;

function CurrentBinding({ decision }: { decision: ModelDecision }) {
  const binding = decision.binding;
  return (
    <Alert>
      <AlertTitle className="flex flex-wrap items-center gap-2">当前模型 <Badge variant="secondary">{statuses[decision.status]}</Badge></AlertTitle>
      <AlertDescription className="gap-2">
        <p>决定修订 {decision.revision} · {actions[decision.action]}</p>
        <p>完整可靠度证据不足</p>
        <dl className="grid min-w-0 gap-2">
          <div><dt>模型摘要</dt><dd className="break-all font-mono text-xs">{binding.model_hash}</dd></div>
          <div><dt>预测摘要</dt><dd className="break-all font-mono text-xs">{binding.prediction_hash}</dd></div>
        </dl>
        <Button asChild variant="link" className="h-auto w-fit px-0">
          <Link href={`${COMPARISONS_PATH}&comparisonId=${binding.comparison_id}`}>查看采用依据</Link>
        </Button>
      </AlertDescription>
    </Alert>
  );
}

export function ModelDecisionPanel({ token, owner, id, title, canManage, onClose }: {
  token: string; owner: string; id: string; title: string; canManage: boolean; onClose: () => void;
}) {
  const field = useId();
  const client = useQueryClient();
  const key = ["strategy-model-decisions", owner, id];
  const [before, setBefore] = useState("");
  const [cursor, setCursor] = useState("");
  const [action, setAction] = useState<Action>("adopt");
  const [comparisonId, setComparison] = useState("");
  const [side, setSide] = useState<"baseline" | "candidate">();
  const [target, setTarget] = useState("");
  const [reason, setReason] = useState("");
  const decisions = useQuery({
    queryKey: [...key, before],
    queryFn: ({ signal }) => fetchModelDecisions(token, id, before, signal),
    retry: false,
  });
  const comparisons = useQuery({
    queryKey: ["model-comparisons", owner, cursor],
    queryFn: ({ signal }) => fetchComparisons(token, cursor, signal),
    enabled: canManage && action === "adopt", retry: false,
  });
  const comparison = useQuery({
    queryKey: ["model-comparison", owner, comparisonId],
    queryFn: ({ signal }) => fetchComparison(token, comparisonId, signal),
    enabled: canManage && action === "adopt" && Boolean(comparisonId), retry: false,
  });
  const mutation = useMutation({
    mutationFn: (command: ModelDecisionCommand) => saveModelDecision(token, id, command),
    onSuccess: async () => {
      setReason("");
      setTarget("");
      setAction("adopt");
      setSide(undefined);
      setBefore("");
      await client.invalidateQueries({ queryKey: key });
    },
    onError: async (error) => {
      if (error instanceof ApiClientError && error.status === 409) {
        await client.invalidateQueries({ queryKey: key });
      }
    },
  });
  const current = decisions.data?.current;
  const history = decisions.data?.items ?? [];
  const prior = history.filter((item) => item.action === "adopt");
  const busy = mutation.isPending;
  const canSubmit = Boolean(
    decisions.data && !decisions.isFetching && reason.trim()
    && (action === "adopt" ? comparison.data && side
      : action === "rollback" ? target && prior.some((item) => item.id === target)
        : action === "pause" ? current?.status === "active"
          : current && current.status !== "retired"),
  );

  return (
    <Card aria-label="策略模型管理">
      <CardHeader className="flex flex-wrap items-start justify-between gap-2">
        <CardTitle>策略模型 · {title}</CardTitle>
        <Button type="button" variant="outline" onClick={onClose}>关闭模型管理</Button>
      </CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {decisions.isPending ? <LoadingState>正在读取模型决定</LoadingState> : null}
        {decisions.isError ? <ApiErrorAlert error={decisions.error} onRetry={() => void decisions.refetch()} /> : null}
        {current ? <CurrentBinding decision={current} /> : decisions.data ? (
          <EmptyState title="尚未采用模型">可从已保存的开发验证对照中选择一份模型。</EmptyState>
        ) : null}
        {canManage && decisions.data ? (
          <form className="flex min-w-0 flex-col items-start gap-4" onSubmit={(event) => {
            event.preventDefault();
            if (!canSubmit || busy) return;
            mutation.mutate({
              action, expected_revision: current?.revision ?? 0, reason: reason.trim(),
              ...(action === "adopt" ? { comparison_id: comparisonId, side } : {}),
              ...(action === "rollback" ? { target_adoption_id: target } : {}),
            });
          }}>
            <fieldset disabled={busy} aria-busy={busy} className="flex w-full min-w-0 flex-col gap-4">
              <FieldGroup>
                <Field>
                  <FieldLabel htmlFor={`${field}-action`}>模型决定</FieldLabel>
                  <Select value={action} disabled={busy} onValueChange={(value) => {
                    mutation.reset(); setAction(value as Action); setTarget("");
                  }}>
                    <SelectTrigger id={`${field}-action`} className="w-full sm:w-64"><SelectValue /></SelectTrigger>
                    <SelectContent><SelectGroup>
                      <SelectItem value="adopt">{actions.adopt}</SelectItem>
                      <SelectItem value="pause" disabled={current?.status !== "active"}>{actions.pause}</SelectItem>
                      <SelectItem value="retire" disabled={!current || current.status === "retired"}>{actions.retire}</SelectItem>
                      <SelectItem value="rollback" disabled={!current}>{actions.rollback}</SelectItem>
                    </SelectGroup></SelectContent>
                  </Select>
                </Field>
                {action === "adopt" ? (
                  <>
                    {comparisons.isPending ? <LoadingState>正在读取固定比较</LoadingState> : null}
                    {comparisons.isError ? <ApiErrorAlert error={comparisons.error} onRetry={() => void comparisons.refetch()} /> : null}
                    {comparisons.data?.items.length ? (
                      <Field>
                        <FieldLabel htmlFor={`${field}-comparison`}>已保存比较</FieldLabel>
                        <Select value={comparisonId} disabled={busy} onValueChange={(value) => { setComparison(value); setSide(undefined); }}>
                          <SelectTrigger id={`${field}-comparison`} className="w-full sm:w-96"><SelectValue placeholder="选择固定比较" /></SelectTrigger>
                          <SelectContent><SelectGroup>
                            {comparisons.data.items.map((item) => <SelectItem key={item.id} value={item.id}>
                              {item.created_at.slice(0, 10)} · {item.baseline_validation_id.slice(0, 8)} 与 {item.candidate_validation_id.slice(0, 8)}
                            </SelectItem>)}
                          </SelectGroup></SelectContent>
                        </Select>
                      </Field>
                    ) : comparisons.data ? (
                      <EmptyState title="暂无已保存比较" action={<Button asChild variant="outline"><Link href={COMPARISONS_PATH}>前往试验比较</Link></Button>}>
                        先保存一份开发验证对照。
                      </EmptyState>
                    ) : null}
                    {cursor || comparisons.data?.next_cursor ? (
                      <Pager cursor={cursor} next={comparisons.data?.next_cursor ?? null} onChange={(value) => { setCursor(value); setComparison(""); setSide(undefined); }} disabled={busy} />
                    ) : null}
                    {comparisonId && comparison.isPending ? <LoadingState>正在核对固定验证引用</LoadingState> : null}
                    {comparison.isError ? <ApiErrorAlert error={comparison.error} onRetry={() => void comparison.refetch()} /> : null}
                    {comparison.data ? (
                      <Field>
                        <FieldLabel htmlFor={`${field}-side`}>采用哪一侧</FieldLabel>
                        <Select value={side ?? ""} disabled={busy} onValueChange={(value) => setSide(value as "baseline" | "candidate")}>
                          <SelectTrigger id={`${field}-side`} className="w-full sm:w-96"><SelectValue placeholder="选择模型" /></SelectTrigger>
                          <SelectContent><SelectGroup>
                            <SelectItem value="baseline">基线 · {comparison.data.baseline.experiment_name}</SelectItem>
                            <SelectItem value="candidate">候选 · {comparison.data.candidate.experiment_name}</SelectItem>
                          </SelectGroup></SelectContent>
                        </Select>
                        <FieldDescription>完整可靠度证据不足。{comparison.data.differences.length ? "这份比较包含口径差异。" : "两条开发验证的口径一致。"}</FieldDescription>
                      </Field>
                    ) : null}
                  </>
                ) : null}
                {action === "rollback" ? (
                  <Field>
                    <FieldLabel htmlFor={`${field}-target`}>回滚目标</FieldLabel>
                    <Select value={target} disabled={busy || !prior.length} onValueChange={setTarget}>
                      <SelectTrigger id={`${field}-target`} className="w-full sm:w-96"><SelectValue placeholder="选择历史采用记录" /></SelectTrigger>
                      <SelectContent><SelectGroup>
                        {prior.map((item) => <SelectItem key={item.id} value={item.id} disabled={current?.status === "active" && item.id === current.binding.adoption_id}>
                          修订 {item.revision} · {item.binding.side === "baseline" ? "基线" : "候选"} · {item.binding.model_hash.slice(7, 15)}
                        </SelectItem>)}
                      </SelectGroup></SelectContent>
                    </Select>
                    <FieldDescription>回滚会绑定所选记录的原模型及预测。已退役模型无法重新采用。</FieldDescription>
                  </Field>
                ) : null}
                {action === "pause" ? <FieldDescription>暂停会阻止该策略版本的新运行。</FieldDescription> : null}
                {action === "retire" ? <FieldDescription>退役后该模型版本无法在此策略版本上恢复。</FieldDescription> : null}
                <Field>
                  <FieldLabel htmlFor={`${field}-reason`}>决定理由</FieldLabel>
                  <Textarea id={`${field}-reason`} maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} />
                </Field>
              </FieldGroup>
            </fieldset>
            <Button type="submit" disabled={!canSubmit || busy}>{busy ? "正在保存…" : "保存模型决定"}</Button>
          </form>
        ) : null}
        {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
        {mutation.isSuccess ? <p role="status" className="text-sm">已保存模型决定。</p> : null}
        {history.length ? (
          <section aria-label="模型决定历史" className="grid gap-2">
            <h3 className="font-medium">模型决定历史</h3>
            <ul className="divide-y divide-border">
              {history.map((event) => <li key={event.id} className="grid gap-1 py-2 text-sm">
                <p>修订 {event.revision} · {actions[event.action]} · {event.binding.model_hash.slice(7, 15)}</p>
                <p className="break-words text-muted-foreground">{event.reason}</p>
              </li>)}
            </ul>
          </section>
        ) : null}
        {before || decisions.data?.next_before ? (
          <Pager cursor={before} next={decisions.data?.next_before ? String(decisions.data.next_before) : null}
            onChange={(value) => { setBefore(value); setTarget(""); }} disabled={busy} />
        ) : null}
      </CardContent>
    </Card>
  );
}
