import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { LoadingState } from "@/components/ui/feedback-state";
import { PagedItems } from "@/components/ui/paged-items";
import { useSession } from "@/features/auth/session-context";
import { getJson } from "@/lib/api/core";
import { formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";
import { ScheduleNode, type NodeTone } from "./schedule-node";
import type { ScheduleEvent, Summary } from "./model";

const labels = {
  success: "已完成",
  failed: "执行失败",
  skipped: "已跳过",
  waiting: "等待更新",
  queued: "等待回执",
  running: "执行中",
  unknown: "缺少记录",
  unconfirmed: "回执超时",
  unscheduled: "当时未排期",
  dispatched: "仅确认调度",
  published: "配置已发布",
  cutoff: "已截止",
  snapshot: "历史快照",
};

type Entry = {
  kind: ScheduleEvent["kind"];
  at?: string;
  sent?: string;
  started?: string;
  received?: string;
  restored?: boolean;
  finished?: string;
  stage?: string;
  attempt?: string;
  result: string;
  status: keyof typeof labels;
};

function clock(at: string | undefined, day: string) {
  if (!at) return "—";
  const text = formatChinaDateTime(at);
  return <time dateTime={at}>{at.startsWith(day) ? text.split(" ")[1] : text}</time>;
}

function delay(entry: Entry) {
  if (!entry.at || !entry.sent || (!entry.started && !entry.received)) return null;
  const sent = Date.parse(entry.sent);
  const dispatch = Math.floor((sent - Date.parse(entry.at)) / 1000);
  const start = Math.floor((Date.parse(entry.started ?? entry.received!) - sent) / 1000);
  return [
    dispatch >= 1 && "调度晚于计划 " + dispatch + " 秒",
    start >= 1 && (entry.started ? "分发到开始用时 " : "分发到接收用时 ") + start + " 秒",
  ].filter(Boolean).join(" · ");
}

const tones: Partial<Record<Entry["status"], NodeTone>> = {
  success: "success",
  published: "success",
  running: "pending",
  queued: "pending",
  failed: "error",
  unconfirmed: "error",
  waiting: "warning",
  cutoff: "warning",
};

function HistoryNode({ entry, day, title }: { entry: Entry; day: string; title: string }) {
  const tone = tones[entry.status] ?? "neutral";
  const elapsed = delay(entry);
  const snapshot = entry.status === "snapshot";
  const caption = snapshot ? "快照" : entry.status === "unscheduled" ? "对照时点" : "计划";
  const start = entry.started ?? entry.received;
  return (
    <ScheduleNode time={clock(snapshot ? entry.finished : entry.at, day)} caption={caption} tone={tone}>
      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
        <strong>{title}</strong>
        <Badge variant={tone === "error" ? "destructive" : "secondary"}
          className={tone === "success" ? "bg-success/10 text-success" : undefined}>
          {labels[entry.status]}
        </Badge>
      </div>
      {!snapshot && (start || entry.finished) && (
        <dl className="flex flex-wrap gap-x-3 gap-y-1 text-xs tabular-nums">
          {start && (
            <div className="flex gap-1">
              <dt className="text-muted-foreground">{entry.started ? "实际开始" : "任务接收"}</dt>
              <dd>{clock(start, day)}</dd>
            </div>
          )}
          {entry.finished && (
            <div className="flex gap-1">
              <dt className="text-muted-foreground">结束</dt>
              <dd>{clock(entry.finished, day)}</dd>
            </div>
          )}
        </dl>
      )}
      <p className="text-xs leading-5 text-muted-foreground [overflow-wrap:anywhere]">
        {entry.stage && entry.stage !== "账户检查" && entry.stage + " · "}{entry.result}
      </p>
      {(entry.restored || elapsed) && (
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
          {entry.restored && <span className="rounded bg-muted px-1.5 py-0.5">日志还原</span>}
          {elapsed && <span>{elapsed}</span>}
        </div>
      )}
    </ScheduleNode>
  );
}

export function ScheduleHistory({ run, stages }: {
  run: Summary;
  stages: Record<ScheduleEvent["kind"], string[]>;
}) {
  const { user, accessToken } = useSession();
  const today = todayChinaIsoDate();
  const last = run.stopped ? todayChinaIsoDate(new Date(run.stopped)) : today;
  const [onlyRecorded, setOnlyRecorded] = useState(false);
  const [showExcluded, setShowExcluded] = useState(false);
  const [choice, setChoice] = useState("");
  const day = choice || last;
  const query = useQuery({
    queryKey: ["resonance-schedule", user?.id, run.id, day],
    enabled: Boolean(user && accessToken),
    queryFn: ({ signal }) => getJson<{ events: Entry[] }>(
      "/api/v1/resonance/schedule?" + new URLSearchParams({ identity: run.id, day }),
      accessToken!, signal,
    ),
    refetchInterval: (q) => day !== today || !run.active ? false :
      q.state.data?.events?.some((e) => e.status === "running" || e.status === "queued") ? 3000 : 15000,
  });
  const all = query.data?.events ?? [];
  const excluded = all.filter((e) => e.status === "unscheduled");
  const events = showExcluded ? all : all.filter((e) => e.status !== "unscheduled");
  const recorded = events.filter((event) => event.status !== "unknown");
  const visible = onlyRecorded && recorded.length ? recorded : events;
  return (
    <div className="grid min-w-0 gap-3">
      <DatePickerField label="计划日期" value={day} minDate={run.created ? todayChinaIsoDate(new Date(run.created)) : undefined}
        maxDate={last} onChange={setChoice} />
      {excluded.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
          <span>按当时日程还原 · 未排期 {excluded.length} 项</span>
          <Button size="sm" variant="outline" aria-pressed={showExcluded}
            onClick={() => setShowExcluded(!showExcluded)}>
            {showExcluded ? "收起未排期节点" : "查看未排期原因"}
          </Button>
        </div>
      )}
      {events.length > recorded.length && (
        <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
          <span>缺少记录 {events.length - recorded.length} 项</span>
          {recorded.length > 0 && (
            <Button size="sm" variant="outline" aria-pressed={onlyRecorded}
              onClick={() => setOnlyRecorded(!onlyRecorded)}>
              {onlyRecorded ? "显示全部" : "隐藏缺少记录的节点"}
            </Button>
          )}
        </div>
      )}
      {query.isError ? (
        <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
      ) : query.isPending ? (
        <LoadingState inline>正在读取执行记录</LoadingState>
      ) : !events.length ? (
        <p className="py-4 text-center text-sm text-muted-foreground">当天没有已到时间的节点或执行记录</p>
      ) : (
        <PagedItems key={day + onlyRecorded + showExcluded} items={visible} label="执行记录" size={10}>
          {(items) => (
            <ol aria-label="节点执行记录" className="pt-1">
              {items.map((entry) => (
                <HistoryNode key={entry.attempt ?? entry.kind + (entry.at ?? entry.finished)}
                  entry={entry} day={day} title={stages[entry.kind][0]} />
              ))}
            </ol>
          )}
        </PagedItems>
      )}
    </div>
  );
}
