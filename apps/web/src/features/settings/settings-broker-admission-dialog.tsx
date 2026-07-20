"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill } from "@/components/ui/status-pill";
import { Textarea } from "@/components/ui/textarea";
import {
  approveBrokerLiveAdmission,
  fetchBrokerLiveAdmissions,
  fetchBrokerShadowReadiness,
  revokeBrokerLiveAdmission,
} from "@/lib/api/broker";
import { fetchStrategies } from "@/lib/api/research";
import type {
  BrokerAccountBindingRead,
  BrokerConnectionRead,
  BrokerLiveAdmissionRead,
  BrokerShadowReadinessRead,
} from "@/types/broker";
import type { StrategyRead } from "@/types/strategy";

import { formatDateTime } from "./settings-format";

type SettingsBrokerAdmissionDialogProps = {
  accessToken: string;
  bindings: BrokerAccountBindingRead[];
  canApprove: boolean;
  connection: BrokerConnectionRead;
};

type MarketCode = "CN" | "HK" | "US";

export function SettingsBrokerAdmissionDialog({
  accessToken,
  bindings,
  canApprove,
  connection,
}: SettingsBrokerAdmissionDialogProps) {
  const { notify } = useNotifications();
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [admissions, setAdmissions] = useState<BrokerLiveAdmissionRead[]>([]);
  const [strategies, setStrategies] = useState<StrategyRead[]>([]);
  const [bindingId, setBindingId] = useState(bindings[0]?.id ?? "");
  const [market, setMarket] = useState<MarketCode>(
    connection.broker_type === "ibkr" ? "US" : "CN",
  );
  const [readiness, setReadiness] =
    useState<BrokerShadowReadinessRead | null>(null);
  const [symbols, setSymbols] = useState("");
  const [selectedStrategyVersionIds, setSelectedStrategyVersionIds] = useState<
    string[]
  >([]);
  const [maxOrderNotional, setMaxOrderNotional] = useState("1000");
  const [maxDailyNotional, setMaxDailyNotional] = useState("2000");
  const [windowTimezone, setWindowTimezone] = useState(
    connection.broker_type === "ibkr" ? "America/New_York" : "Asia/Shanghai",
  );
  const [windowStart, setWindowStart] = useState("09:30");
  const [windowEnd, setWindowEnd] = useState("16:00");
  const [expiresAt, setExpiresAt] = useState(defaultExpiry());
  const [approvalReason, setApprovalReason] = useState("");
  const [admissionToRevoke, setAdmissionToRevoke] =
    useState<BrokerLiveAdmissionRead | null>(null);
  const [revocationReason, setRevocationReason] = useState("");

  const connectionBindings = useMemo(
    () => bindings.filter((binding) => binding.connection_id === connection.id),
    [bindings, connection.id],
  );
  const bindingIds = useMemo(
    () => new Set(connectionBindings.map((binding) => binding.id)),
    [connectionBindings],
  );
  const visibleAdmissions = admissions.filter((admission) =>
    bindingIds.has(admission.binding_id),
  );
  const activeAdmission = visibleAdmissions.find(
    (admission) =>
      admission.binding_id === bindingId && admission.status === "active",
  );
  const selectableStrategies = strategies.filter(
    (strategy) =>
      strategy.is_active &&
      strategy.current_version?.is_active &&
      strategy.current_version.lifecycle_status === "active" &&
      strategy.current_version.health_status === "healthy" &&
      (strategy.current_version.language === "builtin" ||
        strategy.current_version.promotion_status === "promoted"),
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [nextAdmissions, nextStrategies] = await Promise.all([
        fetchBrokerLiveAdmissions(accessToken),
        fetchStrategies(accessToken),
      ]);
      setAdmissions(nextAdmissions);
      setStrategies(nextStrategies);
      const nextBindingId =
        bindingId || connectionBindings.find((binding) => binding.status === "active")?.id;
      if (nextBindingId) {
        setBindingId(nextBindingId);
      }
    } catch (loadError: unknown) {
      setError(
        loadError instanceof Error ? loadError.message : "实盘准入状态加载失败。",
      );
    } finally {
      setLoading(false);
    }
  }, [accessToken, bindingId, connectionBindings]);

  useEffect(() => {
    if (open) {
      void load();
    }
  }, [load, open]);

  useEffect(() => {
    if (!open || !bindingId) {
      setReadiness(null);
      return;
    }
    let active = true;
    setReadiness(null);
    void fetchBrokerShadowReadiness(accessToken, bindingId, market)
      .then((nextReadiness) => {
        if (active) {
          setReadiness(nextReadiness);
        }
      })
      .catch((readinessError: unknown) => {
        if (active) {
          setError(
            readinessError instanceof Error
              ? readinessError.message
              : "影子运行进度加载失败。",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [accessToken, bindingId, market, open]);

  function handleOpenChange(nextOpen: boolean) {
    setOpen(nextOpen);
    if (!nextOpen) {
      setAdmissionToRevoke(null);
      setRevocationReason("");
      setError(null);
    }
  }

  function toggleStrategy(versionId: string, checked: boolean) {
    setSelectedStrategyVersionIds((current) =>
      checked
        ? [...new Set([...current, versionId])]
        : current.filter((item) => item !== versionId),
    );
  }

  function resetApprovalEvidence() {
    setSelectedStrategyVersionIds([]);
    setSymbols("");
    setApprovalReason("");
  }

  async function handleApprove(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canApprove || !readiness?.ready || activeAdmission) {
      return;
    }
    const allowedSymbols = symbols
      .split(/[\s,，]+/)
      .map((symbol) => symbol.trim().toUpperCase())
      .filter(Boolean);
    if (allowedSymbols.length === 0 || selectedStrategyVersionIds.length === 0) {
      notify({
        message: "请至少选择一个策略版本并填写一个标的代码。",
        variant: "error",
      });
      return;
    }
    setSubmitting(true);
    try {
      const admission = await approveBrokerLiveAdmission(accessToken, {
        binding_id: bindingId,
        automation_level: "L2",
        market,
        allowed_symbols: [...new Set(allowedSymbols)],
        allowed_strategy_version_ids: selectedStrategyVersionIds,
        max_order_notional: maxOrderNotional,
        max_daily_notional: maxDailyNotional,
        window_timezone: windowTimezone,
        window_start: windowStart,
        window_end: windowEnd,
        minimum_shadow_days: 20,
        approval_reason: approvalReason.trim(),
        expires_at: new Date(expiresAt).toISOString(),
      });
      resetApprovalEvidence();
      await load();
      notify({
        message: `第 ${admission.version} 版有限实盘准入已生效。`,
        variant: "success",
      });
    } catch (submitError: unknown) {
      notify({
        message:
          submitError instanceof Error
            ? submitError.message
            : "有限实盘准入批准失败。",
        variant: "error",
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRevoke() {
    if (!canApprove || !admissionToRevoke || revocationReason.trim().length < 10) {
      return;
    }
    setSubmitting(true);
    try {
      await revokeBrokerLiveAdmission(
        accessToken,
        admissionToRevoke.id,
        revocationReason.trim(),
      );
      setAdmissionToRevoke(null);
      setRevocationReason("");
      resetApprovalEvidence();
      await load();
      notify({
        message: "有限实盘准入已吊销，真实提交已恢复失败关闭。",
        variant: "success",
      });
    } catch (revokeError: unknown) {
      notify({
        message:
          revokeError instanceof Error
            ? revokeError.message
            : "有限实盘准入吊销失败。",
        variant: "error",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button size="sm" variant="outline">
          实盘准入
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] max-w-5xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>影子运行与有限实盘准入</DialogTitle>
          <DialogDescription>
            {connection.display_name} · 环境开关不能替代账户级准入，当前仅支持 L2 人工确认提交。
          </DialogDescription>
        </DialogHeader>

        <Alert>
          <AlertTitle>真实资金默认关闭</AlertTitle>
          <AlertDescription>
            必须连续 20 个正式交易日获得完整账户、持仓、订单和成交覆盖且对账通过，才可限定策略、标的、金额、时段和有效期。
          </AlertDescription>
        </Alert>

        {loading ? <LoadingState>正在加载影子运行和准入证据...</LoadingState> : null}
        {error ? (
          <Alert className="border-danger/25 text-danger">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : null}

        {connectionBindings.length === 0 ? (
          <Alert>
            <AlertTitle>尚未绑定券商账户</AlertTitle>
            <AlertDescription>
              先完成内部账本账户与该券商外部账户的显式绑定，才能开始自动对账和影子运行。
            </AlertDescription>
          </Alert>
        ) : (
          <>
            <div className="grid gap-4 md:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="broker-admission-binding">券商账户绑定</FieldLabel>
                <Select value={bindingId} onValueChange={setBindingId}>
                  <SelectTrigger id="broker-admission-binding">
                    <SelectValue placeholder="选择账户绑定" />
                  </SelectTrigger>
                  <SelectContent>
                    {connectionBindings.map((binding) => (
                      <SelectItem key={binding.id} value={binding.id}>
                        {maskAccount(binding.external_account_id)} ·{" "}
                        {binding.status === "active" ? "启用" : "暂停"}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="broker-admission-market">准入市场</FieldLabel>
                <Select
                  value={market}
                  onValueChange={(value) => setMarket(value as MarketCode)}
                >
                  <SelectTrigger id="broker-admission-market">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="CN">中国 A 股</SelectItem>
                    <SelectItem value="HK">香港市场</SelectItem>
                    <SelectItem value="US">美国市场</SelectItem>
                  </SelectContent>
                </Select>
              </Field>
            </div>

            <ShadowReadiness readiness={readiness} />

            {visibleAdmissions.length > 0 ? (
              <div className="grid gap-3">
                {visibleAdmissions.map((admission) => (
                  <AdmissionCard
                    admission={admission}
                    canRevoke={canApprove}
                    key={admission.id}
                    onRevoke={setAdmissionToRevoke}
                  />
                ))}
              </div>
            ) : null}

            {admissionToRevoke ? (
              <Alert className="border-danger/25 text-danger">
                <AlertTitle>
                  确认吊销第 {admissionToRevoke.version} 版准入
                </AlertTitle>
                <AlertDescription className="grid gap-3">
                  <span>
                    吊销立即生效；全局实盘开关即使保持开启，后续真实提交也会失败关闭。
                  </span>
                  <Textarea
                    aria-label="准入吊销原因"
                    onChange={(event) => setRevocationReason(event.target.value)}
                    placeholder="说明吊销原因，至少 10 个字符"
                    value={revocationReason}
                  />
                  <span className="flex flex-wrap gap-2">
                    <Button
                      disabled={submitting || revocationReason.trim().length < 10}
                      onClick={() => void handleRevoke()}
                      size="sm"
                      type="button"
                      variant="destructive"
                    >
                      {submitting ? "正在吊销..." : "确认吊销"}
                    </Button>
                    <Button
                      disabled={submitting}
                      onClick={() => setAdmissionToRevoke(null)}
                      size="sm"
                      type="button"
                      variant="outline"
                    >
                      取消
                    </Button>
                  </span>
                </AlertDescription>
              </Alert>
            ) : null}

            {canApprove && readiness?.ready && !activeAdmission ? (
              <form className="border-t border-border pt-5" onSubmit={handleApprove}>
                <FieldGroup className="gap-5">
                  <FieldSet>
                    <FieldLegend>限定策略版本</FieldLegend>
                    {selectableStrategies.length > 0 ? (
                      <div className="grid gap-3 md:grid-cols-2">
                        {selectableStrategies.map((strategy) => {
                          const version = strategy.current_version;
                          if (!version) {
                            return null;
                          }
                          return (
                            <FieldLabel htmlFor={`admission-strategy-${version.id}`} key={version.id}>
                              <Field orientation="horizontal">
                                <Checkbox
                                  aria-label={`${strategy.name} · ${version.version}`}
                                  checked={selectedStrategyVersionIds.includes(version.id)}
                                  id={`admission-strategy-${version.id}`}
                                  onCheckedChange={(checked) =>
                                    toggleStrategy(version.id, checked === true)
                                  }
                                />
                                <span>
                                  {strategy.name} · {version.version}
                                  <span className="mt-1 flex flex-wrap gap-2">
                                    <StatusPill tone="ok">生命周期活动</StatusPill>
                                    <StatusPill tone="ok">健康检查通过</StatusPill>
                                  </span>
                                </span>
                              </Field>
                            </FieldLabel>
                          );
                        })}
                      </div>
                    ) : (
                      <FieldDescription>
                        暂无可用于实盘的内置策略，或已启用且完成正式晋级的 Python
                        策略版本，不能创建实盘白名单。
                      </FieldDescription>
                    )}
                  </FieldSet>

                  <div className="grid gap-4 md:grid-cols-2">
                    <Field>
                      <FieldLabel htmlFor={`admission-symbols-${connection.id}`}>
                        标的白名单
                      </FieldLabel>
                      <Input
                        id={`admission-symbols-${connection.id}`}
                        onChange={(event) => setSymbols(event.target.value)}
                        placeholder="例如 AAPL, SPY"
                        required
                        value={symbols}
                      />
                      <FieldDescription>使用逗号或空格分隔，提交时按大写代码精确匹配。</FieldDescription>
                    </Field>
                    <Field>
                      <FieldLabel htmlFor={`admission-timezone-${connection.id}`}>
                        交易时区
                      </FieldLabel>
                      <Input
                        id={`admission-timezone-${connection.id}`}
                        onChange={(event) => setWindowTimezone(event.target.value)}
                        required
                        value={windowTimezone}
                      />
                    </Field>
                    <Field>
                      <FieldLabel htmlFor={`admission-order-limit-${connection.id}`}>
                        单笔名义金额上限
                      </FieldLabel>
                      <Input
                        id={`admission-order-limit-${connection.id}`}
                        min="0.01"
                        onChange={(event) => setMaxOrderNotional(event.target.value)}
                        required
                        step="0.01"
                        type="number"
                        value={maxOrderNotional}
                      />
                    </Field>
                    <Field>
                      <FieldLabel htmlFor={`admission-daily-limit-${connection.id}`}>
                        单日累计名义金额上限
                      </FieldLabel>
                      <Input
                        id={`admission-daily-limit-${connection.id}`}
                        min={maxOrderNotional || "0.01"}
                        onChange={(event) => setMaxDailyNotional(event.target.value)}
                        required
                        step="0.01"
                        type="number"
                        value={maxDailyNotional}
                      />
                    </Field>
                    <Field>
                      <FieldLabel htmlFor={`admission-start-${connection.id}`}>
                        允许开始时间
                      </FieldLabel>
                      <Input
                        id={`admission-start-${connection.id}`}
                        onChange={(event) => setWindowStart(event.target.value)}
                        required
                        type="time"
                        value={windowStart}
                      />
                    </Field>
                    <Field>
                      <FieldLabel htmlFor={`admission-end-${connection.id}`}>
                        允许结束时间
                      </FieldLabel>
                      <Input
                        id={`admission-end-${connection.id}`}
                        onChange={(event) => setWindowEnd(event.target.value)}
                        required
                        type="time"
                        value={windowEnd}
                      />
                    </Field>
                    <Field>
                      <FieldLabel htmlFor={`admission-expiry-${connection.id}`}>
                        准入到期时间
                      </FieldLabel>
                      <Input
                        id={`admission-expiry-${connection.id}`}
                        onChange={(event) => setExpiresAt(event.target.value)}
                        required
                        type="datetime-local"
                        value={expiresAt}
                      />
                    </Field>
                    <Field>
                      <FieldLabel htmlFor={`admission-reason-${connection.id}`}>
                        批准依据
                      </FieldLabel>
                      <Textarea
                        id={`admission-reason-${connection.id}`}
                        minLength={20}
                        onChange={(event) => setApprovalReason(event.target.value)}
                        placeholder="记录影子运行、对账、紧急停止演练和资金范围的审查结论"
                        required
                        value={approvalReason}
                      />
                    </Field>
                  </div>
                  <div className="flex justify-end">
                    <Button
                      disabled={
                        submitting ||
                        !symbols.trim() ||
                        selectedStrategyVersionIds.length === 0 ||
                        approvalReason.trim().length < 20
                      }
                      type="submit"
                    >
                      {submitting ? "正在批准..." : "批准 L2 有限实盘"}
                    </Button>
                  </div>
                </FieldGroup>
              </form>
            ) : null}

            {!canApprove ? (
              <Alert>
                <AlertDescription>
                  当前角色可查看影子运行和准入证据；批准与吊销仅限管理员。
                </AlertDescription>
              </Alert>
            ) : null}
            {canApprove && readiness && !readiness.ready ? (
              <Alert>
                <AlertDescription>
                  影子运行尚未满足全部准入门，系统不会显示批准表单。
                </AlertDescription>
              </Alert>
            ) : null}
          </>
        )}

        <DialogFooter>
          <Button onClick={() => handleOpenChange(false)} type="button" variant="outline">
            完成
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function ShadowReadiness({
  readiness,
}: {
  readiness: BrokerShadowReadinessRead | null;
}) {
  if (!readiness) {
    return <LoadingState>正在核对正式交易日影子运行进度...</LoadingState>;
  }
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="text-base">20 个交易日影子运行</CardTitle>
          <StatusPill tone={readiness.ready ? "ok" : "degraded"}>
            {readiness.ready ? "可申请准入" : "继续观察"}
          </StatusPill>
        </div>
      </CardHeader>
      <CardContent className="grid gap-3 text-sm md:grid-cols-4">
        <EvidenceItem
          label="已通过"
          value={`${readiness.passed_shadow_days} / ${readiness.minimum_shadow_days} 日`}
        />
        <EvidenceItem
          label="缺失"
          value={`${readiness.missing_trade_dates.length} 日`}
        />
        <EvidenceItem
          label="失败"
          value={`${readiness.failed_trade_dates.length} 日`}
        />
        <EvidenceItem
          label="覆盖不完整"
          value={`${readiness.partial_trade_dates.length} 日`}
        />
        {readiness.blockers.length > 0 ? (
          <p className="text-muted-foreground md:col-span-4">
            待处理：{readiness.blockers.map(readinessBlockerText).join("；")}
          </p>
        ) : (
          <p className="text-success md:col-span-4">
            交易日连续性、快照完整性和对账结果均已满足最低准入门。
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function AdmissionCard({
  admission,
  canRevoke,
  onRevoke,
}: {
  admission: BrokerLiveAdmissionRead;
  canRevoke: boolean;
  onRevoke: (admission: BrokerLiveAdmissionRead) => void;
}) {
  return (
    <Card className="bg-background shadow-none">
      <CardContent className="grid gap-4 p-4 lg:grid-cols-[1fr_1fr_auto] lg:items-center">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <StatusPill tone={admission.status === "active" ? "ok" : "neutral"}>
              {admission.status === "active" ? "生效" : "已吊销"}
            </StatusPill>
            <span className="font-medium">第 {admission.version} 版 · L2 人工确认</span>
          </div>
          <p className="mt-2 text-sm text-muted-foreground">
            {admission.market} · {admission.allowed_symbols.join("、")}
          </p>
        </div>
        <div className="text-sm text-muted-foreground">
          <p>
            单笔 {admission.max_order_notional} · 单日 {admission.max_daily_notional}
          </p>
          <p className="mt-1">
            {admission.window_timezone} {admission.window_start.slice(0, 5)}–
            {admission.window_end.slice(0, 5)}
          </p>
          <p className="mt-1">到期：{formatDateTime(admission.expires_at)}</p>
        </div>
        {canRevoke && admission.status === "active" ? (
          <Button
            onClick={() => onRevoke(admission)}
            size="sm"
            type="button"
            variant="destructive"
          >
            吊销准入
          </Button>
        ) : (
          <span className="text-xs text-muted-foreground">只读</span>
        )}
      </CardContent>
    </Card>
  );
}

function EvidenceItem({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 font-medium text-foreground">{value}</p>
    </div>
  );
}

function readinessBlockerText(blocker: string): string {
  const texts: Record<string, string> = {
    shadow_observation_missing: "尚无影子观察",
    market_calendar_insufficient: "正式市场日历不足",
    shadow_trade_dates_missing: "存在缺失交易日",
    shadow_reconciliation_failed: "存在对账失败交易日",
    shadow_coverage_incomplete: "存在快照覆盖不完整交易日",
    shadow_days_insufficient: "通过天数不足",
  };
  return texts[blocker] ?? blocker;
}

function maskAccount(value: string): string {
  return value.length <= 4 ? "••••" : `••••${value.slice(-4)}`;
}

function defaultExpiry(): string {
  const value = new Date(Date.now() + 30 * 24 * 60 * 60 * 1000);
  const local = new Date(value.getTime() - value.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}
