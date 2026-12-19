import { Clock3, History } from "lucide-react";

import { formatChinaDateTime } from "@/lib/time";
import { signalStatus, type Summary } from "./model";

function timestamp(value?: string | null) {
  if (!value) return null;
  // 旧账本中的无偏移时间按北京时间写入。
  const iso = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value : value + "+08:00";
  if (!Number.isFinite(Date.parse(iso))) return null;
  return (
    <time className="whitespace-nowrap font-medium text-foreground" dateTime={iso}>
      {formatChinaDateTime(iso)}
    </time>
  );
}

export function SignalTiming({ run, detail = false }: { run: Summary; detail?: boolean }) {
  const status = signalStatus(run);
  const timing = run.signal_timing;
  const nextEvent = timing?.schedule?.find((event) => event.at === timing.next_at);
  const nextLabel = nextEvent?.kind === "recovery"
    ? "数据补查"
    : nextEvent?.kind === "warning"
      ? "风险警示复核"
      : timing?.next_kind === "auction" ? "盘前核验" : "盘后检查";
  const updated = timestamp(timing?.updated_at);
  const next = run.active && !run.paused ? timestamp(timing?.next_at) : null;
  return (
    <div
      role="group"
      aria-label="交易信号更新时间（北京时间）"
      className={
        detail
          ? "grid gap-1 text-xs tabular-nums text-muted-foreground lg:grid-cols-2"
          : "grid min-w-0 gap-1 text-xs tabular-nums text-muted-foreground"
      }
    >
      <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="inline-flex items-center gap-1">
          <History aria-hidden className="size-3.5" />
          信号上次更新
        </span>
        {updated ?? (timing ? "暂无记录" : "时间未知")}
        {detail && updated && (timing?.updated_kind === "auction" ? "盘前核验" : "收盘重算")}
      </span>
      <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="inline-flex items-center gap-1">
          <Clock3 aria-hidden className="size-3.5 text-primary" />
          {status ? "预计下次检查" : "下次预计更新"}
        </span>
        {next ?? (!run.active ? "已归档" : run.paused ? "已暂停" : "暂无安排")}
        {next && (
          <span className="text-primary">{nextLabel}</span>
        )}
      </span>
      {status?.kind === "calculating" && (
        <span className="flex flex-wrap items-center gap-1 lg:col-span-full">
          {status.started_at && <>开始于 {timestamp(status.started_at)} · </>}完成后自动刷新
        </span>
      )}
    </div>
  );
}
