"use client";

import { useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  EmptyState,
  LoadingState,
} from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { StatusPill } from "@/components/ui/status-pill";
import type { StatusTone } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import {
  checkStrategyVersionHealth,
  fetchStrategyVersionHealthChecks,
  updateStrategyVersionLifecycle,
} from "@/lib/api/research";
import type {
  StrategyHealthCheckRead,
  StrategyRead,
  StrategyVersionRead,
} from "@/types/strategy";

import { formatDateTime } from "./research-format";

type LifecycleAction = "active" | "paused" | "retired";

export function StrategyLifecycleControls({
  accessToken,
  onStrategiesChanged,
  strategy,
}: {
  accessToken: string;
  onStrategiesChanged?: (strategyCode: string) => Promise<void>;
  strategy: StrategyRead;
}) {
  const version = strategy.current_version;
  const [targetStatus, setTargetStatus] = useState<LifecycleAction | null>(null);
  const [reason, setReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyChecks, setHistoryChecks] = useState<
    StrategyHealthCheckRead[] | null
  >(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [isHistoryLoading, setIsHistoryLoading] = useState(false);

  if (!version) {
    return null;
  }
  const strategyVersion = version;

  async function refreshStrategies() {
    await onStrategiesChanged?.(strategy.code);
  }

  async function checkHealth() {
    setIsSubmitting(true);
    setError(null);
    try {
      await checkStrategyVersionHealth(
        accessToken,
        strategy.id,
        strategyVersion.id,
      );
      setHistoryChecks(null);
      await refreshStrategies();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "策略健康检查失败。",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  async function openHealthHistory() {
    setHistoryOpen(true);
    setHistoryError(null);
    setIsHistoryLoading(true);
    try {
      setHistoryChecks(
        await fetchStrategyVersionHealthChecks(
          accessToken,
          strategy.id,
          strategyVersion.id,
        ),
      );
    } catch (requestError) {
      setHistoryError(
        requestError instanceof Error
          ? requestError.message
          : "健康检查历史加载失败。",
      );
    } finally {
      setIsHistoryLoading(false);
    }
  }

  function openLifecycleDialog(target: LifecycleAction) {
    setError(null);
    setTargetStatus(target);
    setReason(defaultLifecycleReason(target));
  }

  async function submitLifecycleChange() {
    if (!targetStatus) {
      return;
    }
    setIsSubmitting(true);
    setError(null);
    try {
      await updateStrategyVersionLifecycle(
        accessToken,
        strategy.id,
        strategyVersion.id,
        {
          target_status: targetStatus,
          reason: reason.trim(),
          expected_version: strategyVersion.lifecycle_version ?? 0,
        },
      );
      setTargetStatus(null);
      await refreshStrategies();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "策略生命周期更新失败。",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="mt-4 border-t border-border/70 pt-4">
      <div className="flex flex-wrap gap-2">
        <Button
          disabled={isSubmitting}
          onClick={checkHealth}
          size="sm"
          type="button"
          variant="outline"
        >
          {isSubmitting ? "正在处理..." : "重新检查健康度"}
        </Button>
        <Button
          disabled={isSubmitting}
          onClick={openHealthHistory}
          size="sm"
          type="button"
          variant="ghost"
        >
          检查历史
        </Button>
        {version.lifecycle_status === "active" ? (
          <Button
            disabled={isSubmitting}
            onClick={() => openLifecycleDialog("paused")}
            size="sm"
            type="button"
            variant="outline"
          >
            暂停版本
          </Button>
        ) : version.lifecycle_status === "paused" ? (
          <Button
            disabled={isSubmitting}
            onClick={() => openLifecycleDialog("active")}
            size="sm"
            type="button"
          >
            恢复版本
          </Button>
        ) : null}
        {version.lifecycle_status !== "retired" ? (
          <Button
            disabled={isSubmitting}
            onClick={() => openLifecycleDialog("retired")}
            size="sm"
            type="button"
            variant="destructive"
          >
            永久退役
          </Button>
        ) : null}
      </div>
      {(version.health_findings ?? []).length > 0 ? (
        <ul className="mt-3 flex flex-col gap-1 text-xs leading-5 text-muted-foreground">
          {(version.health_findings ?? []).map((finding) => (
            <li key={`${finding.code}-${finding.message}`}>• {finding.message}</li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-xs leading-5 text-muted-foreground">
          当前版本通过生命周期、晋级证据、验证时效与数据依赖检查。
        </p>
      )}
      {error ? (
        <Alert className="mt-3" variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}
      <Dialog
        open={targetStatus !== null}
        onOpenChange={(open) => {
          if (!open && !isSubmitting) {
            setTargetStatus(null);
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{lifecycleActionTitle(targetStatus)}</DialogTitle>
            <DialogDescription>
              {targetStatus === "retired"
                ? "退役不可撤销；历史运行与证据仍会保留，但版本不能再次进入交易准入。"
                : "系统会记录操作原因和版本号，并在恢复时重新核验策略健康度。"}
            </DialogDescription>
          </DialogHeader>
          <Field>
            <FieldLabel htmlFor={`strategy-lifecycle-reason-${version.id}`}>
              操作原因
            </FieldLabel>
            <Textarea
              id={`strategy-lifecycle-reason-${version.id}`}
              onChange={(event) => setReason(event.target.value)}
              rows={3}
              value={reason}
            />
          </Field>
          <DialogFooter>
            <Button
              disabled={isSubmitting}
              onClick={() => setTargetStatus(null)}
              type="button"
              variant="outline"
            >
              取消
            </Button>
            <Button
              disabled={isSubmitting || reason.trim().length < 5}
              onClick={submitLifecycleChange}
              type="button"
              variant={targetStatus === "retired" ? "destructive" : "default"}
            >
              {isSubmitting ? "正在更新..." : "确认更新"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={historyOpen} onOpenChange={setHistoryOpen}>
        <DialogContent className="sm:max-w-4xl">
          <DialogHeader>
            <DialogTitle>策略健康检查历史</DialogTitle>
            <DialogDescription>
              记录人工、定时扫描和交易准入检查；定时阻断只会自动暂停，修复后仍需人工恢复。
            </DialogDescription>
          </DialogHeader>
          {isHistoryLoading ? (
            <LoadingState>正在读取不可变健康检查记录…</LoadingState>
          ) : historyError ? (
            <Alert variant="destructive">
              <AlertDescription>{historyError}</AlertDescription>
            </Alert>
          ) : historyChecks?.length ? (
            <div className="max-h-[60vh] overflow-auto rounded-md border border-border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>检查时间</TableHead>
                    <TableHead>来源</TableHead>
                    <TableHead>结果</TableHead>
                    <TableHead>处置</TableHead>
                    <TableHead className="min-w-64">主要发现</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {historyChecks.map((check) => (
                    <TableRow key={check.id}>
                      <TableCell className="whitespace-nowrap text-xs">
                        {formatDateTime(check.checked_at)}
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-xs">
                        {strategyHealthTriggerText(check.trigger)}
                      </TableCell>
                      <TableCell>
                        <StatusPill tone={strategyHealthTone(check.status)}>
                          {strategyHealthText(check.status)}
                        </StatusPill>
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-xs">
                        {strategyHealthAutoActionText(check.auto_action)}
                      </TableCell>
                      <TableCell className="text-xs leading-5 text-muted-foreground">
                        {check.findings[0]?.message ??
                          "生命周期、晋级证据、验证时效与数据依赖均通过。"}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ) : (
            <EmptyState title="暂无健康检查历史">
              完成人工检查或等待每日定时扫描后，系统会在这里保留检查证据。
            </EmptyState>
          )}
          <DialogFooter>
            <Button
              onClick={() => setHistoryOpen(false)}
              type="button"
              variant="outline"
            >
              完成查看
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export function strategyLifecycleText(
  status: StrategyVersionRead["lifecycle_status"] | undefined,
) {
  if (status === "active") {
    return "活动";
  }
  if (status === "paused") {
    return "已暂停";
  }
  if (status === "retired") {
    return "已退役";
  }
  return "待配置";
}

export function strategyLifecycleTone(
  status: StrategyVersionRead["lifecycle_status"] | undefined,
): StatusTone {
  return status === "active" ? "ok" : status === "paused" ? "degraded" : "neutral";
}

export function strategyHealthText(
  status: StrategyVersionRead["health_status"] | undefined,
) {
  if (status === "healthy") {
    return "健康";
  }
  if (status === "attention") {
    return "需关注";
  }
  if (status === "blocked") {
    return "已阻断";
  }
  return "待检查";
}

export function strategyHealthTone(
  status: StrategyVersionRead["health_status"] | undefined,
): StatusTone {
  if (status === "healthy") {
    return "ok";
  }
  if (status === "attention") {
    return "degraded";
  }
  if (status === "blocked") {
    return "failed";
  }
  return "neutral";
}

function strategyHealthTriggerText(
  trigger: StrategyHealthCheckRead["trigger"],
) {
  if (trigger === "scheduled") {
    return "每日扫描";
  }
  if (trigger === "manual") {
    return "人工检查";
  }
  if (trigger === "lifecycle_resume") {
    return "恢复前检查";
  }
  if (trigger === "live_admission") {
    return "实盘准入";
  }
  if (trigger === "order_submission") {
    return "订单提交";
  }
  return "系统检查";
}

function strategyHealthAutoActionText(
  action: StrategyHealthCheckRead["auto_action"],
) {
  if (action === "paused") {
    return "已自动暂停";
  }
  if (action === "review_required") {
    return "等待人工复核";
  }
  return "无需处置";
}

function lifecycleActionTitle(target: LifecycleAction | null) {
  if (target === "active") {
    return "恢复策略版本";
  }
  if (target === "paused") {
    return "暂停策略版本";
  }
  return "永久退役策略版本";
}

function defaultLifecycleReason(target: LifecycleAction) {
  if (target === "active") {
    return "最新健康检查已通过，恢复进入研究与交易准入流程。";
  }
  if (target === "paused") {
    return "暂停新的交易准入，等待进一步复核策略表现与数据依赖。";
  }
  return "策略假设已失效，永久停止该版本进入新的交易准入。";
}
