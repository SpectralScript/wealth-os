import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import type { RunSummary } from "@/types/program-run";

export const coreRunLabels: Record<string, string> = {
  "data.prepare": "数据准备",
  "dataset.create": "创建数据集",
  "dataset.check": "输入数据检查",
  "factor.evaluate": "因子评估",
  "strategy.run": "策略执行",
  "backtest.fixed": "固定回测",
  "risk.calculate": "风险计算",
};

export const runOperationLabels: Record<string, string> = {
  ...coreRunLabels,
  "model.baseline": "基线训练与预测",
  "model.validate": "模型开发验证",
};

export const phaseLabels: Record<RunSummary["phase"], string> = {
  queued: "排队中",
  retry_wait: "等待重试",
  executing: "执行中",
  cancelling: "正在取消",
  succeeded: "已成功",
  failed: "已失败",
  cancelled: "已取消",
};
export const statusLabels = {
  all: "全部状态",
  QUEUED: "排队",
  RUNNING: "运行中或待重试",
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
    worker_lease_expired: "后台任务失去响应。请查看执行记录，确认能否重试。",
    execution_timeout: "运行超时。请查看运行日志和剩余重试次数。",
    capacity_unavailable: "执行资源暂不可用，请稍后重试。",
    recovery_unavailable: "保存结果暂时无法验证，请核对存储与执行环境后重试。",
    input_not_ready: "输入数据未达到质量要求，请查看具体问题。",
    factor_no_samples: "所选范围没有足够的后续收益数据或有效样本。请检查收益标签，再保存新的输入配置。",
    input_invalid: "量化库拒绝了输入，请修正参数并重新发起计算。",
    data_archive_missing: "原始数据未覆盖该证券或月份。请联系维护人员补齐归档，再重新提交。本次任务只读取本地归档。",
    source_unavailable: "来源已停用、配置已变化或提交权限已撤回。请核对来源后提交新任务。",
    data_access_conflict: "该数据版本已有其他共享设置。请到数据权限页面单独调整。",
    environment_mismatch: "执行环境未通过身份核验，请联系维护者。",
    artifact_invalid:
      "已保存的结果或接收凭据未通过校验。请联系维护人员核对原始记录。",
    memory_limit: "执行达到内存上限，请调整输入或资源配置。",
    resource_limit: "执行达到资源上限，请核对输入与资源配置。",
    output_limit: "执行结果超过输出上限。",
  };
  return code
    ? (messages[code] ?? "任务未完成，请查看执行记录和运行日志。")
    : null;
}
