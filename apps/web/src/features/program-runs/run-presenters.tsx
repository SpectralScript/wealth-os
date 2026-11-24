import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import type { RunSummary } from "@/types/program-run";

export const phaseLabels: Record<RunSummary["phase"], string> = {
  queued: "排队中",
  retry_wait: "等待重试",
  executing: "执行中",
  cancelling: "取消待确认",
  succeeded: "已成功",
  failed: "已失败",
  cancelled: "已取消",
};
export const statusLabels = {
  all: "全部状态",
  QUEUED: "排队",
  RUNNING: "运行与重试",
  SUCCEEDED: "成功",
  FAILED: "失败",
  CANCELLED: "取消",
};
export function RunPhase({ phase }: { phase: RunSummary["phase"] }) {
  const tone: StatusTone =
    phase === "succeeded"
      ? "ok"
      : phase === "failed"
        ? "failed"
        : ["cancelling", "retry_wait"].includes(phase)
          ? "degraded"
          : "neutral";
  return (
    <StatusPill tone={tone}>
      <span className="whitespace-nowrap">{phaseLabels[phase]}</span>
    </StatusPill>
  );
}
export function duration(ms: number) {
  const seconds = Math.floor(ms / 1000);
  return seconds < 60
    ? `${seconds} 秒`
    : `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒`;
}
export function failureMessage(code: string | null) {
  const messages: Record<string, string> = {
    worker_lease_expired: "执行者失联，请核对尝试记录与可用重试操作。",
    execution_timeout: "执行超时，请核对运行事件与重试预算。",
    capacity_unavailable: "执行资源暂不可用，请稍后重试。",
    recovery_unavailable: "保存结果暂时无法验证，请核对存储与执行环境后重试。",
    input_not_ready: "固定 Dataset 未通过冻结的就绪策略，请检查质量阻断。",
    factor_no_samples: "固定范围没有可用的成熟样本或有效截面，请核对收益标签并另冻配置。",
    input_invalid: "量化库拒绝了输入，请修正参数并重新发起计算。",
    data_archive_missing: "原始归档未覆盖该证券或月份。请由维护者提供受管归档后重新提交；本轮不会联网采集。",
    source_unavailable: "来源已停用、配置已变化或提交权限已撤回。请核对来源后提交新任务。",
    data_access_conflict: "该固定版本已有不同的共享范围。请保留原授权范围；修改已有授权需单独管理。",
    environment_mismatch: "执行环境未通过身份核验，请联系维护者。",
    artifact_invalid:
      "保存结果或接收凭据未通过校验，请联系维护者核验原始记录。",
    memory_limit: "执行达到内存上限，请调整输入或资源配置。",
    resource_limit: "执行达到资源上限，请核对输入与资源配置。",
    output_limit: "执行结果超过输出上限。",
  };
  return code
    ? (messages[code] ?? "执行未完成，请查看尝试记录和运行事件。")
    : null;
}
export function Fact({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="break-all text-sm">{children}</dd>
    </div>
  );
}
