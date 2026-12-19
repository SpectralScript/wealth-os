"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";

import { DatePickerField } from "@/components/ui/date-picker-field";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useSession } from "@/features/auth/session-context";
import { RunPhase, failureMessage } from "@/features/program-runs/run-presenters";
import { createRequestId } from "@/lib/api/core";
import { fetchDataPreparationOptions, fetchRunDetail, fetchRunEnvironments, submitDataPreparation } from "@/lib/api/program-runs";
import type { DataPreparationSubmission } from "@/types/program-run";

export function DataPreparationForm({ onBrowse }: { onBrowse: () => void }) {
  const stockLabel = useStockLabel();
  const { accessToken, user } = useSession();
  const queryClient = useQueryClient();
  const [source, setSource] = useState("");
  const [profile, setProfile] = useState("");
  const [symbols, setSymbols] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [shared, setShared] = useState(false);
  const [validation, setValidation] = useState("");
  const identity = `${user?.id}:${[...(user?.roles ?? [])].sort().join(",")}`;
  const idempotency = useRef({ body: "", key: "" });
  const options = useQuery({
    queryKey: ["data-preparation", identity, "options"],
    queryFn: async ({ signal }) => {
      const [allowed, environments] = await Promise.all([fetchDataPreparationOptions(accessToken!, signal), fetchRunEnvironments(accessToken!, signal)]);
      return { ...allowed, environments: environments.filter((e) => e.operation === "data.prepare") };
    },
    enabled: Boolean(accessToken), retry: false, staleTime: 0, gcTime: 0,
  });
  const submission = useMutation({
    mutationFn: (body: DataPreparationSubmission) => {
      const encoded = JSON.stringify(body);
      if (idempotency.current.body !== encoded) idempotency.current = { body: encoded, key: createRequestId() };
      return submitDataPreparation(accessToken!, body, idempotency.current.key);
    },
  });
  const runId = submission.data?.run.run_id;
  const run = useQuery({
    queryKey: ["data-preparation", identity, runId],
    queryFn: ({ signal }) => fetchRunDetail(accessToken!, runId!, signal),
    enabled: Boolean(runId && accessToken), retry: false, gcTime: 0, staleTime: 0,
    refetchInterval: (query) => query.state.data && ["SUCCEEDED", "FAILED", "CANCELLED"].includes(query.state.data.summary.status) ? false : 2000,
  });
  if (options.isPending) return <LoadingState>正在读取数据准备准入</LoadingState>;
  if (options.isError) return <ApiErrorAlert error={options.error} onRetry={() => void options.refetch()} />;
  if (!options.data.can_submit) return <EmptyState title="当前账号仅可浏览数据">请由管理员或操作员发起准备；成功后可按共享范围查看固定版本。</EmptyState>;
  if (!options.data.sources.length) return <EmptyState title="暂无可用的 TuShare 来源" action={<Button asChild variant="outline"><Link href="/data/sources">配置来源</Link></Button>}>先启用开发或测试来源，再由维护者提供该范围的受管原始归档。</EmptyState>;
  const sourceId = source || options.data.sources[0].id;
  const profileId = profile || options.data.environments[0]?.profile_id || "";
  const selectedProfile = options.data.environments.find((e) => e.profile_id === profileId);
  const busy = submission.isPending || Boolean(runId && (!run.data || ["QUEUED", "RUNNING"].includes(run.data.summary.status)));
  function submit(event: FormEvent) {
    event.preventDefault();
    const securities = symbols.split(/[，,\s]+/).filter(Boolean);
    const first = new Date(`${start}T00:00:00Z`), last = new Date(`${end}T00:00:00Z`);
    const preceding = new Date(last.getTime() - 86400000);
    if (!securities.length || securities.length > 2 || new Set(securities).size !== securities.length || securities.some((s) => !/^\d{6}\.(SZ|SH|BJ)$/.test(s))) {
      setValidation("请输入 1 至 2 个不同的证券代码，例如 000001.SZ，以逗号分隔。"); return;
    }
    if (!start || !end || !(last > first) || last.getTime() - first.getTime() > 31 * 86400000 || first.getUTCMonth() !== preceding.getUTCMonth() || first.getUTCFullYear() !== preceding.getUTCFullYear()) {
      setValidation("请选择左闭右开、单一月份且不超过 31 天的日期范围。"); return;
    }
    setValidation("");
    submission.mutate({ source_id: sourceId, environment_profile_id: profileId, symbols: securities, start, end, shared });
  }
  return <ContentLayout spacing="roomy">
    <Alert><AlertTitle>从已归档数据离线准备</AlertTitle><AlertDescription>当前支持 TuShare 日行情（daily_prices），最多 2 只证券、31 天、单一月份。任务固定原始计划并发布标准版本；归档缺失会失败，不会联网采集。历史保真度为当前重述，不能用于时点回测。</AlertDescription></Alert>
    <form onSubmit={submit} className="flex min-w-0 flex-col gap-5">
      <FieldGroup>
        <Field><FieldLabel htmlFor="prepare-source">来源配置</FieldLabel><Select value={sourceId} onValueChange={setSource} disabled={busy}><SelectTrigger id="prepare-source"><SelectValue /></SelectTrigger><SelectContent><SelectGroup>{options.data.sources.map((s) => <SelectItem value={s.id} key={s.id}>{s.name} · 配置版本 {s.revision}</SelectItem>)}</SelectGroup></SelectContent></Select></Field>
        <Field><FieldLabel htmlFor="prepare-environment">源码执行环境</FieldLabel><Select value={profileId} onValueChange={setProfile} disabled={busy}><SelectTrigger id="prepare-environment"><SelectValue placeholder="暂无准入环境" /></SelectTrigger><SelectContent><SelectGroup>{options.data.environments.map((e) => <SelectItem value={e.profile_id} key={e.profile_id}>WealthQuant {e.wealth_quant_version} · {e.platform}</SelectItem>)}</SelectGroup></SelectContent></Select><FieldDescription className="break-all">环境身份：{selectedProfile?.execution_environment_id ?? "未就绪"}</FieldDescription></Field>
        <Field data-invalid={Boolean(validation)}><FieldLabel htmlFor="prepare-symbols">证券代码</FieldLabel><Input id="prepare-symbols" value={symbols} onChange={(e) => setSymbols(e.target.value)} disabled={busy} maxLength={40} placeholder="000001.SZ,600000.SH" aria-invalid={Boolean(validation)} required /></Field>
        <ContentLayout layout="pair">
          <DatePickerField label="开始日期（含）" id="prepare-start" aria-label="准备开始日期" value={start} onChange={setStart} disabled={busy} />
          <DatePickerField label="结束日期（不含）" id="prepare-end" aria-label="准备结束日期" value={end} onChange={setEnd} disabled={busy} />
        </ContentLayout>
        <Field orientation="horizontal"><Checkbox id="prepare-shared" checked={shared} onCheckedChange={(v) => setShared(v === true)} disabled={busy} /><div className="flex flex-col gap-1"><FieldLabel htmlFor="prepare-shared">成功后共享只读版本</FieldLabel><FieldDescription>默认仅本人可见。提交时会保存这次的共享设置。已有版本继续按原权限访问。</FieldDescription></div></Field>
      </FieldGroup>
      {validation && <Alert variant="destructive"><AlertTitle>请检查输入</AlertTitle><AlertDescription>{validation}</AlertDescription></Alert>}
      {submission.isError && <ApiErrorAlert error={submission.error} />}
      <Button type="submit" disabled={busy || !selectedProfile?.execution_enabled || !selectedProfile.dispatch_enabled}>{submission.isPending ? "正在登记…" : "提交数据准备"}</Button>
    </form>
    {runId && <div className="flex flex-col gap-3" aria-label="准备任务状态">
      {run.isPending ? <LoadingState>正在读取准备任务</LoadingState> : run.isError ? <ApiErrorAlert error={run.error} onRetry={() => void run.refetch()} /> : <>
        <RunPhase phase={run.data.summary.phase} />
        <p className="break-all text-sm">任务：{runId} · 第 {run.data.summary.attempt_number} 次尝试</p>
        {run.data.input_snapshot && <p className="break-all text-sm text-muted-foreground">本次任务使用的数据范围：{(run.data.input_snapshot.symbols as string[]).map((code) => stockLabel(code)).join("、")} · {String(run.data.input_snapshot.start)} 至 {String(run.data.input_snapshot.end)}（不含结束日）。{run.data.input_snapshot.shared ? "共享只读" : "仅本人可见"}。</p>}
        {run.data.summary.failure_code && <Alert variant="destructive"><AlertTitle>数据准备未完成</AlertTitle><AlertDescription>{failureMessage(run.data.summary.failure_code)}</AlertDescription></Alert>}
        {run.data.summary.status === "SUCCEEDED" && <Alert><AlertTitle>标准版本已保存并登记</AlertTitle><AlertDescription className="break-all">{String(run.data.result_projection?.version_id ?? "")}<br />可在数据版本页面查看，访问权限以该版本设置为准。</AlertDescription></Alert>}
        {run.data.summary.status === "SUCCEEDED" && <Button variant="outline" onClick={() => { void queryClient.invalidateQueries({ queryKey: ["data-platform", "fixed-versions"] }); onBrowse(); }}>查看准备后的固定版本</Button>}
      </>}
      <Button asChild variant="outline" size="sm"><Link href={`/tasks/runs?runId=${encodeURIComponent(runId)}#run-detail`}>打开运行控制台，查看资源、取消或重试</Link></Button>
    </div>}
  </ContentLayout>;
}
