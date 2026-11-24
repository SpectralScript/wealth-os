"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useId, useState, type FormEvent, type ReactNode } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { createAutomationPlan, type AutomationPlan, type AutomationSpec } from "@/lib/api/automation-plans";
import { DataPlatformClient } from "@/lib/api/data-platform";
import { fetchRunEnvironments } from "@/lib/api/program-runs";
import { fetchStrategyApplications } from "@/lib/api/strategy-applications";

const weekdays = ["周一", "周二", "周三", "周四", "周五"];

export function AutomationPlanForm({ token, owner, onSaved }: {
  token: string;
  owner: string;
  onSaved: (plan: AutomationPlan) => void;
}) {
  const id = useId();
  const [application, setApplication] = useState("");
  const [calendar, setCalendar] = useState("");
  const [calendarId, setCalendarId] = useState<AutomationSpec["calendar_id"]>("sse_a_share");
  const [profile, setProfile] = useState("");
  const [frequency, setFrequency] = useState<AutomationSpec["frequency"]>("trading_daily");
  const [weekday, setWeekday] = useState("1");
  const [applicationCursor, setApplicationCursor] = useState("");
  const [calendarCursor, setCalendarCursor] = useState("");
  const applications = useQuery({
    queryKey: ["automation-application-options", owner, applicationCursor],
    queryFn: ({ signal }) => fetchStrategyApplications(token, applicationCursor, signal),
  });
  const calendars = useQuery({
    queryKey: ["automation-calendar-options", owner, calendarCursor],
    queryFn: ({ signal }) => new DataPlatformClient(token).listFixedDataVersions("cn_a_trade_calendar", calendarCursor, signal),
  });
  const environments = useQuery({
    queryKey: ["automation-environment-options", owner],
    queryFn: ({ signal }) => fetchRunEnvironments(token, signal),
  });
  const profiles = environments.data?.filter((item) => item.operation === "strategy.run" && item.dispatch_enabled);
  const command = useMutation({ mutationFn: (spec: AutomationSpec) => createAutomationPlan(token, spec), onSuccess: onSaved });
  const error = [applications, calendars, environments].find((query) => query.isError);
  const calendarChoice = calendars.data?.items.find((item) => item.id === calendar);
  const profileId = profile || (profiles?.length === 1 ? profiles[0].profile_id : "");

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!application || !calendarChoice || !profileId || command.isPending) return;
    const form = new FormData(event.currentTarget);
    command.mutate({
      name: String(form.get("name")).trim(),
      application_id: application,
      calendar_reference_id: calendarChoice.id,
      calendar_version_id: calendarChoice.version_id,
      calendar_id: calendarId,
      timezone: "Asia/Shanghai",
      frequency,
      weekday: frequency === "weekly" ? Number(weekday) : null,
      scheduled_time: String(form.get("scheduled")),
      deadline: String(form.get("deadline")),
      input_policy: "fixed_require_previous_session",
      profile_id: profileId,
      budget: { wall_seconds: Number(form.get("seconds")), memory_mb: Number(form.get("memory")) },
    });
  }

  if (error) return <ApiErrorAlert error={error.error} onRetry={() => void error.refetch()} />;
  if (!applications.data || !calendars.data || !profiles) return <LoadingState>正在读取计划选项</LoadingState>;
  if (!profiles.length) return <EmptyState title="暂无可用策略执行配置">请核对平台源码环境目录。</EmptyState>;

  return (
    <form onSubmit={save} className="flex min-w-0 flex-col gap-4">
      <FieldGroup>
        <Field>
          <FieldLabel htmlFor={`${id}-name`}>计划名称</FieldLabel>
          <Input id={`${id}-name`} name="name" maxLength={100} required disabled={command.isPending} />
        </Field>
        <Field>
          <Choice id={`${id}-application`} label="固定策略申请" value={application} onChange={setApplication} disabled={command.isPending}>
            {applications.data.items.map((item) => <SelectItem key={item.id} value={item.id}>{item.id.slice(0, 8)} · {item.snapshot_hash.slice(7, 15)}</SelectItem>)}
          </Choice>
          <FieldDescription>沿用申请里的策略修订、参数和 Dataset。固定输入须覆盖上一交易日。</FieldDescription>
          {!applications.data.items.length && !applicationCursor ? <EmptyState title="暂无固定策略申请" action={<Button variant="outline" asChild><a href="#strategy-application-history">查看策略申请</a></Button>}>先配置执行并保存一份申请。</EmptyState> : null}
          {applicationCursor || applications.data.next_cursor ? <Pager cursor={applicationCursor} next={applications.data.next_cursor} disabled={command.isPending} onChange={(cursor) => {
            setApplication("");
            setApplicationCursor(cursor);
          }} /> : null}
        </Field>
        <Field>
          <Choice id={`${id}-calendar`} label="固定交易日历" value={calendar} onChange={setCalendar} disabled={command.isPending}>
            {calendars.data.items.map((item) => <SelectItem key={item.id} value={item.id}>{item.label} · {item.version_id.slice(7, 15)}</SelectItem>)}
          </Choice>
          {!calendars.data.items.length && !calendarCursor ? <EmptyState title="暂无已授权交易日历">请由数据维护人员登记固定日历版本。</EmptyState> : null}
          {calendarCursor || calendars.data.next_cursor ? <Pager cursor={calendarCursor} next={calendars.data.next_cursor} disabled={command.isPending} onChange={(cursor) => {
            setCalendar("");
            setCalendarCursor(cursor);
          }} /> : null}
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field><Choice id={`${id}-exchange`} label="交易所" value={calendarId} onChange={(value) => setCalendarId(value as AutomationSpec["calendar_id"])} disabled={command.isPending}>
            <SelectItem value="sse_a_share">上海证券交易所</SelectItem><SelectItem value="szse_a_share">深圳证券交易所</SelectItem>
          </Choice></Field>
          <Field><Choice id={`${id}-frequency`} label="频率" value={frequency} onChange={(value) => setFrequency(value as AutomationSpec["frequency"])} disabled={command.isPending}>
            <SelectItem value="trading_daily">每个交易日</SelectItem><SelectItem value="weekly">每周指定日</SelectItem>
          </Choice></Field>
          {frequency === "weekly" ? <Field><Choice id={`${id}-weekday`} label="每周执行日" value={weekday} onChange={setWeekday} disabled={command.isPending}>
            {weekdays.map((name, index) => <SelectItem value={String(index + 1)} key={name}>{name}</SelectItem>)}
          </Choice></Field> : null}
          <Field><FieldLabel htmlFor={`${id}-scheduled`}>计划时刻（北京时间）</FieldLabel>
            <Input id={`${id}-scheduled`} name="scheduled" type="time" defaultValue="16:00" required disabled={command.isPending} />
          </Field>
          <Field><FieldLabel htmlFor={`${id}-deadline`}>截止时间（北京时间）</FieldLabel>
            <Input id={`${id}-deadline`} name="deadline" type="time" defaultValue="17:00" required disabled={command.isPending} />
          </Field>
        </div>
        <Field><Choice id={`${id}-profile`} label="策略执行配置" value={profileId} onChange={setProfile} disabled={command.isPending}>
          {profiles.map((item) => <SelectItem key={item.profile_id} value={item.profile_id}>{item.platform} · {item.profile_id.slice(7, 15)}</SelectItem>)}
        </Choice>
          <FieldDescription>设定允许的资源上限。所选执行配置须落在预算内。</FieldDescription>
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field><FieldLabel htmlFor={`${id}-seconds`}>单次最长时间（秒）</FieldLabel>
            <Input id={`${id}-seconds`} name="seconds" type="number" min={1} max={3600} defaultValue={60} required disabled={command.isPending} />
          </Field>
          <Field><FieldLabel htmlFor={`${id}-memory`}>单次内存上限（MiB）</FieldLabel>
            <Input id={`${id}-memory`} name="memory" type="number" min={1} max={16384} defaultValue={256} required disabled={command.isPending} />
          </Field>
        </div>
      </FieldGroup>
      {command.isError ? <ApiErrorAlert error={command.error} /> : null}
      <Button type="submit" className="w-fit" disabled={command.isPending || !application || !calendarChoice || !profileId}>保存运行计划</Button>
    </form>
  );
}

function Choice({ id, label, value, onChange, disabled, children }: {
  id: string; label: string; value: string; onChange: (value: string) => void; disabled: boolean; children: ReactNode;
}) {
  return <>
    <FieldLabel htmlFor={id}>{label}</FieldLabel>
    <Select value={value} onValueChange={onChange} disabled={disabled}>
      <SelectTrigger id={id} className="w-full"><SelectValue placeholder="请选择" /></SelectTrigger>
      <SelectContent><SelectGroup>{children}</SelectGroup></SelectContent>
    </Select>
  </>;
}
