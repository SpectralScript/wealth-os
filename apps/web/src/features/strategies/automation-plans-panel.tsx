"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { changeAutomationAvailability, fetchAutomationPlan, fetchAutomationPlans, previewAutomationPlan, type AutomationPlan, type AutomationPreview } from "@/lib/api/automation-plans";
import { ApiClientError } from "@/lib/api/core";

import { AutomationNotices } from "./automation-notices";
import { AutomationOccurrences } from "./automation-occurrences";
import { AutomationPlanForm } from "./automation-plan-form";

const outcomes: Record<AutomationPreview["outcome"], string> = {
  disabled: "计划已停用",
  off_schedule: "不在计划日",
  before_window: "尚未到计划时刻",
  deadline_passed: "已到截止时间",
  calendar_unavailable: "交易日历证据不足",
  market_closed: "当天休市",
  environment_unavailable: "执行配置不可用",
  data_stale: "固定输入过期",
  input_not_ready: "输入未就绪",
  ready: "已生成计算请求",
};

export function AutomationPlansPanel({ token, owner, canManage, initiallyExpanded = false, focusPlan }: {
  token: string; owner: string; canManage: boolean; initiallyExpanded?: boolean; focusPlan?: string;
}) {
  const [expanded, setExpanded] = useState(initiallyExpanded || Boolean(focusPlan));
  const [creating, setCreating] = useState(false);
  const [cursor, setCursor] = useState("");
  const [notice, setNotice] = useState("");
  const client = useQueryClient();
  const key = ["automation-plans", owner];
  const query = useQuery({
    queryKey: [...key, cursor, focusPlan],
    queryFn: async ({ signal }) => focusPlan
      ? { items: [await fetchAutomationPlan(token, focusPlan, signal)], next_cursor: null }
      : fetchAutomationPlans(token, cursor, signal),
    enabled: expanded,
    retry: false,
  });
  const availability = useMutation({
    mutationFn: (plan: AutomationPlan) => changeAutomationAvailability(token, plan),
    onSuccess: async (plan) => {
      setNotice(plan.enabled ? "已启用运行计划。" : "已停用运行计划。");
      await client.invalidateQueries({ queryKey: key });
    },
    onError: async (error) => {
      if (error instanceof ApiClientError && error.status === 409) {
        await client.invalidateQueries({ queryKey: key });
      }
    },
  });
  return <Card id="automation-plans" className="scroll-mt-28">
    <CardHeader>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle>运行计划</CardTitle>
        {focusPlan ? <Button asChild variant="outline"><Link href="/quant/strategies?automation=1#automation-plans">查看全部计划</Link></Button> : null}
        <Button variant="outline" aria-expanded={expanded} aria-controls="automation-plan-list" onClick={() => setExpanded(!expanded)}>
          {expanded ? "收起运行计划" : "查看运行计划"}
        </Button>
      </div>
      {expanded ? <CardDescription>按交易日历预检固定策略的计算请求。时区为北京时间（UTC+8）。</CardDescription> : null}
    </CardHeader>
    <CardContent id="automation-plan-list" hidden={!expanded} className={expanded ? "flex min-w-0 flex-col gap-4" : undefined}>
      {query.isPending ? <LoadingState>正在读取运行计划</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {canManage && query.data && !focusPlan ? <Button className="w-fit" variant="outline" onClick={() => setCreating(!creating)} aria-expanded={creating}>
        {creating ? "关闭新建表单" : "新建运行计划"}
      </Button> : null}
      {creating && expanded ? <AutomationPlanForm token={token} owner={owner} onSaved={(plan) => {
        setCreating(false);
        setCursor("");
        setNotice(`已保存「${plan.spec.name}」。`);
        void client.invalidateQueries({ queryKey: key });
      }} /> : null}
      {notice ? <p role="status" className="text-sm">{notice}</p> : null}
      {availability.isError ? <ApiErrorAlert error={availability.error} /> : null}
      {query.data && !query.data.items.length && !cursor && !creating ? <EmptyState title="暂无本人运行计划">可从已保存的固定策略申请新建。</EmptyState> : null}
      {expanded && query.data?.items.map((plan) => (
        <PlanCard key={`${plan.id}:${plan.revision}`} plan={plan} token={token} owner={owner} canManage={canManage}
          initiallyOpenNotices={plan.id === focusPlan} busy={availability.isPending} toggle={() => {
            setNotice("");
            availability.mutate(plan);
          }} />
      ))}
      {query.data && (cursor || query.data.next_cursor) ? <Pager cursor={cursor} next={query.data.next_cursor} onChange={setCursor} disabled={query.isFetching} /> : null}
    </CardContent>
  </Card>;
}

function PlanCard({ plan, token, owner, canManage, busy, toggle, initiallyOpenNotices }: {
  plan: AutomationPlan; token: string; owner: string; canManage: boolean; busy: boolean;
  toggle: () => void; initiallyOpenNotices: boolean;
}) {
  const id = useId();
  const [opened, setOpened] = useState(false);
  const [history, setHistory] = useState(false);
  const [noticeOpen, setNoticeOpen] = useState(initiallyOpenNotices);
  const [focused, setFocused] = useState<{ id: string; request: number }>();
  const [date, setDate] = useState("");
  const [clock, setClock] = useState(plan.spec.scheduled_time);
  const preview = useMutation({ mutationFn: (at: string) => previewAutomationPlan(token, plan.id, at) });
  const spec = plan.spec;
  const frequency = spec.frequency === "trading_daily" ? "每个交易日" : `每周${["一", "二", "三", "四", "五"][Number(spec.weekday) - 1]}`;
  return <Card className="min-w-0" role="region" aria-labelledby={`${id}-title`}>
    <CardHeader>
      <div className="flex flex-wrap items-center gap-2">
        <CardTitle id={`${id}-title`} className="break-all">{spec.name}</CardTitle>
        <Badge variant={plan.enabled ? "default" : "secondary"}>{plan.enabled ? "已启用" : "已停用"}</Badge>
      </div>
      <CardDescription>{frequency} · {spec.scheduled_time} 至 {spec.deadline} · {spec.calendar_id === "sse_a_share" ? "上交所" : "深交所"}</CardDescription>
    </CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-4">
      <dl className="grid gap-2 text-sm sm:grid-cols-2">
        <div><dt className="text-muted-foreground">固定申请</dt><dd>{spec.application_id.slice(0, 8)} · {plan.application_hash.slice(7, 15)}</dd></div>
        <div><dt className="text-muted-foreground">固定日历版本</dt><dd className="break-all">{spec.calendar_version_id}</dd></div>
        <div><dt className="text-muted-foreground">资源预算</dt><dd>{spec.budget.wall_seconds} 秒 · {spec.budget.memory_mb} MiB</dd></div>
      </dl>
      <div className="flex flex-wrap gap-2">
        {canManage ? <>
          <Button type="button" variant="outline" disabled={busy} onClick={toggle}>{plan.enabled ? "停用计划" : "启用计划"}</Button>
          <Button type="button" variant="outline" aria-expanded={opened} onClick={() => setOpened(!opened)}>预检计算请求</Button>
        </> : null}
        <Button type="button" variant="outline" aria-expanded={history} onClick={() => setHistory(!history)}>
          {history ? "收起触发记录" : "查看触发记录"}
        </Button>
        <Button type="button" variant="outline" aria-expanded={noticeOpen} aria-controls={`${id}-notices`}
          onClick={() => setNoticeOpen(!noticeOpen)}>
          {noticeOpen ? "收起异常通知" : "查看异常通知"}
        </Button>
      </div>
      <section id={`${id}-notices`} aria-label="周期异常" hidden={!noticeOpen}>
        {noticeOpen ? <AutomationNotices token={token} owner={owner} planId={plan.id}
          onOccurrence={(occurrenceId) => {
            setFocused((previous) => ({ id: occurrenceId, request: (previous?.request ?? 0) + 1 }));
            setHistory(true);
          }} /> : null}
      </section>
      {history ? <AutomationOccurrences key={focused?.request} token={token} owner={owner} plan={plan}
        canManage={canManage} focusOccurrence={focused?.id} /> : null}
      {opened ? <form className="flex min-w-0 flex-col gap-4" onSubmit={(event) => {
        event.preventDefault();
        if (date && clock && !preview.isPending) preview.mutate(`${date}T${clock}:00+08:00`);
      }}>
        <FieldGroup className="grid gap-4 sm:grid-cols-2">
          <Field>
            <FieldLabel htmlFor={`${id}-date`}>预检日期</FieldLabel>
            <DatePicker id={`${id}-date`} aria-label="预检日期" value={date} disabled={preview.isPending}
              onChange={(value) => { setDate(value); preview.reset(); }} />
          </Field>
          <Field>
            <FieldLabel htmlFor={`${id}-time`}>预检时刻（北京时间）</FieldLabel>
            <Input id={`${id}-time`} type="time" value={clock} required disabled={preview.isPending}
              onChange={(event) => { setClock(event.target.value); preview.reset(); }} />
          </Field>
        </FieldGroup>
        <Button type="submit" className="w-fit" disabled={!date || !clock || preview.isPending}>{preview.isPending ? "正在预检" : "查看预检结果"}</Button>
        {preview.isError ? <ApiErrorAlert error={preview.error} /> : null}
        {preview.data ? <Alert>
          <AlertTitle>{outcomes[preview.data.outcome]}</AlertTitle>
          <AlertDescription>
            <p>{preview.data.message}</p>
            {preview.data.request ? <p className="break-all">固定输入摘要 {preview.data.request.snapshot_hash}</p> : null}
          </AlertDescription>
        </Alert> : null}
      </form> : null}
    </CardContent>
  </Card>;
}
