"use client";

import { useEffect, useMemo, useState } from "react";
import { Scale, Sparkles } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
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
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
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
  adoptPortfolioOptimization,
  createPortfolioOptimization,
  fetchPortfolioOptimizations,
  rejectPortfolioOptimization,
} from "@/lib/api/optimization";
import type {
  PortfolioOptimizationConstraintEvidence,
  PortfolioOptimizationRunRead,
} from "@/types/optimization";
import type {
  InvestmentPolicyRead,
  RiskBudgetRead,
  TargetPortfolioRead,
} from "@/types/rebalance";
import type { RiskSnapshotRead } from "@/types/risk";

import {
  formatDateTime,
  formatIndustryExposure,
  formatPercent,
  hasIndustryEvidence,
} from "./trading-format";

type TradingOptimizationPanelProps = {
  accessToken: string;
  investmentPolicy: InvestmentPolicyRead | null;
  onAdopted: (targetPortfolioId: string) => Promise<void>;
  portfolioId: string;
  riskBudget: RiskBudgetRead | null;
  riskSnapshot: RiskSnapshotRead | null;
  target: TargetPortfolioRead;
};

function newIdempotencyKey(): string {
  const nonce =
    globalThis.crypto?.randomUUID?.() ??
    `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  return `portfolio-optimization-${nonce}`;
}

function runTone(run: PortfolioOptimizationRunRead): StatusTone {
  if (run.status === "infeasible") {
    return "failed";
  }
  if (run.decision_status === "adopted") {
    return "ok";
  }
  if (run.decision_status === "rejected") {
    return "degraded";
  }
  return "neutral";
}

function runStatusText(run: PortfolioOptimizationRunRead): string {
  if (run.status === "infeasible") {
    return "约束不可行";
  }
  if (run.decision_status === "adopted") {
    return "已采纳";
  }
  if (run.decision_status === "rejected") {
    return "已驳回";
  }
  return "待决策";
}

function constraintRange(
  evidence: PortfolioOptimizationConstraintEvidence,
): string {
  if (evidence.minimum !== null && evidence.maximum !== null) {
    return `${formatPercent(String(evidence.minimum))} – ${formatPercent(
      String(evidence.maximum),
    )}`;
  }
  if (evidence.minimum !== null) {
    return `≥ ${formatPercent(String(evidence.minimum))}`;
  }
  if (evidence.maximum !== null) {
    return `≤ ${formatPercent(String(evidence.maximum))}`;
  }
  return "仅记录";
}

export function TradingOptimizationPanel({
  accessToken,
  investmentPolicy,
  onAdopted,
  portfolioId,
  riskBudget,
  riskSnapshot,
  target,
}: TradingOptimizationPanelProps) {
  const { notify } = useNotifications();
  const [runs, setRuns] = useState<PortfolioOptimizationRunRead[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [maxTurnoverPercent, setMaxTurnoverPercent] = useState("15");
  const [maxAssetWeightPercent, setMaxAssetWeightPercent] = useState("35");
  const [l2Gamma, setL2Gamma] = useState("0.10");
  const [preserveIndustry, setPreserveIndustry] = useState(false);
  const [industryTolerancePercent, setIndustryTolerancePercent] = useState("5");
  const [preserveFactor, setPreserveFactor] = useState(false);
  const [factorTolerance, setFactorTolerance] = useState("0.10");
  const [targetName, setTargetName] = useState(target.name);
  const [decisionReason, setDecisionReason] = useState("");
  const [adoptDialogOpen, setAdoptDialogOpen] = useState(false);
  const [rejectDialogOpen, setRejectDialogOpen] = useState(false);

  const activeRun =
    runs.find(
      (run) =>
        run.source_target_portfolio_id === target.id &&
        run.risk_snapshot_id === riskSnapshot?.id,
    ) ??
    runs.find((run) => run.source_target_portfolio_id === target.id) ??
    null;
  const constraintEvidence = activeRun?.metrics.constraint_evidence ?? [];
  const hasCompleteIndustry = target.positions.every(
    (position) => hasIndustryEvidence(position),
  );
  const targetPositionsByInstrument = useMemo(
    () =>
      new Map(
        target.positions.map((position) => [position.instrument_id, position]),
      ),
    [target.positions],
  );
  const factorCodes = useMemo(
    () =>
      new Set(
        target.positions.flatMap((position) =>
          position.factor_exposures.map((exposure) => exposure.factor_code),
        ),
      ),
    [target.positions],
  );
  const hasCompleteFactor =
    factorCodes.size > 0 &&
    target.positions.every((position) =>
      Array.from(factorCodes).every((factorCode) =>
        position.factor_exposures.some(
          (exposure) => exposure.factor_code === factorCode,
        ),
      ),
    );

  useEffect(() => {
    setTargetName(target.name);
    setDecisionReason("");
    setMaxTurnoverPercent(
      String(
        Math.min(
          15,
          Number(investmentPolicy?.max_turnover ?? "0.15") * 100,
        ),
      ),
    );
    setMaxAssetWeightPercent(
      String(Number(investmentPolicy?.max_position_weight ?? "0.35") * 100),
    );
    setPreserveIndustry(hasCompleteIndustry);
    setPreserveFactor(hasCompleteFactor);
  }, [
    hasCompleteFactor,
    hasCompleteIndustry,
    investmentPolicy?.max_position_weight,
    investmentPolicy?.max_turnover,
    target.id,
    target.name,
  ]);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setLoadError("");
    fetchPortfolioOptimizations(accessToken, portfolioId)
      .then((items) => {
        if (active) {
          setRuns(items);
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setLoadError(
            error instanceof Error ? error.message : "组合优化记录加载失败。",
          );
        }
      })
      .finally(() => {
        if (active) {
          setIsLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [accessToken, portfolioId, target.id]);

  async function handleGenerate() {
    if (!riskSnapshot || riskSnapshot.status !== "ready") {
      notify({
        message: "请先为当前目标生成 ready 风险快照。",
        variant: "error",
      });
      return;
    }
    const maxTurnover = Number(maxTurnoverPercent);
    const maxAssetWeight = Number(maxAssetWeightPercent);
    const gamma = Number(l2Gamma);
    const industryTolerance = Number(industryTolerancePercent);
    const factorToleranceValue = Number(factorTolerance);
    if (
      !Number.isFinite(maxTurnover) ||
      maxTurnover <= 0 ||
      maxTurnover > 100 ||
      !Number.isFinite(maxAssetWeight) ||
      maxAssetWeight <= 0 ||
      maxAssetWeight > 100 ||
      !Number.isFinite(gamma) ||
      gamma < 0 ||
      !Number.isFinite(industryTolerance) ||
      industryTolerance < 0 ||
      industryTolerance > 100 ||
      !Number.isFinite(factorToleranceValue) ||
      factorToleranceValue < 0
    ) {
      notify({ message: "请检查组合优化参数范围。", variant: "error" });
      return;
    }
    setIsSubmitting(true);
    try {
      const run = await createPortfolioOptimization(accessToken, {
        portfolio_id: portfolioId,
        source_target_portfolio_id: target.id,
        risk_snapshot_id: riskSnapshot.id,
        max_turnover: String(maxTurnover / 100),
        max_asset_weight: String(maxAssetWeight / 100),
        l2_gamma: String(gamma),
        preserve_industry_exposure: preserveIndustry,
        industry_tolerance: String(industryTolerance / 100),
        preserve_factor_exposure: preserveFactor,
        factor_tolerance: String(factorToleranceValue),
        industry_constraints: [],
        factor_constraints: [],
        idempotency_key: newIdempotencyKey(),
      });
      setRuns((current) => [
        run,
        ...current.filter((item) => item.id !== run.id),
      ]);
      notify({
        message:
          run.status === "ready"
            ? "组合优化候选已生成，请核对风险、权重和约束证据。"
            : run.diagnostics.message ?? "当前约束无法形成可采纳候选。",
        variant: run.status === "ready" ? "success" : "info",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "组合优化候选生成失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleAdopt() {
    if (!activeRun || decisionReason.trim().length < 5 || !targetName.trim()) {
      notify({ message: "请填写目标名称和至少 5 个字的采纳理由。", variant: "error" });
      return;
    }
    setIsSubmitting(true);
    try {
      const run = await adoptPortfolioOptimization(accessToken, activeRun.id, {
        expected_review_version: activeRun.review_version,
        target_name: targetName.trim(),
        reason: decisionReason.trim(),
      });
      setRuns((current) =>
        current.map((item) => (item.id === run.id ? run : item)),
      );
      setAdoptDialogOpen(false);
      if (run.adopted_target_portfolio_id) {
        await onAdopted(run.adopted_target_portfolio_id);
      }
      notify({
        message: "优化候选已采纳；新目标仍需重新生成风险快照后才能计算再平衡。",
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "组合优化候选采纳失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleReject() {
    if (!activeRun || decisionReason.trim().length < 5) {
      notify({ message: "请填写至少 5 个字的驳回理由。", variant: "error" });
      return;
    }
    setIsSubmitting(true);
    try {
      const run = await rejectPortfolioOptimization(accessToken, activeRun.id, {
        expected_review_version: activeRun.review_version,
        reason: decisionReason.trim(),
      });
      setRuns((current) =>
        current.map((item) => (item.id === run.id ? run : item)),
      );
      setRejectDialogOpen(false);
      notify({ message: "优化候选已驳回并保留审计证据。", variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "组合优化候选驳回失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <Card className="overflow-hidden shadow-none">
      <CardHeader className="border-b bg-muted/20">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex min-w-0 items-start gap-3">
            <div className="flex size-9 shrink-0 items-center justify-center rounded-md border bg-background text-primary">
              <Scale className="size-4" />
            </div>
            <div>
              <CardTitle>组合优化候选</CardTitle>
              <CardDescription className="mt-1 max-w-3xl">
                在当前证券池内降低协方差风险，并约束换手、集中度、行业、因子和压力损失。
                结果只生成候选，采纳后才会创建新的目标版本。
              </CardDescription>
            </div>
          </div>
          {activeRun ? (
            <StatusPill tone={runTone(activeRun)}>
              {runStatusText(activeRun)}
            </StatusPill>
          ) : null}
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-5 p-4 sm:p-5">
        {isLoading ? <LoadingState>正在加载组合优化记录...</LoadingState> : null}
        {loadError ? (
          <Alert variant="destructive">
            <AlertTitle>优化记录加载失败</AlertTitle>
            <AlertDescription>{loadError}</AlertDescription>
          </Alert>
        ) : null}
        {!riskSnapshot || riskSnapshot.status !== "ready" ? (
          <Alert className="border-warning/30 bg-warning/5">
            <AlertTitle>先生成可执行风险快照</AlertTitle>
            <AlertDescription>
              优化器只接受当前活动目标最新的 ready 风险快照，避免使用陈旧或存在数据警告的协方差。
            </AlertDescription>
          </Alert>
        ) : null}

        <FieldGroup className="grid gap-3 md:grid-cols-3">
          <Field>
            <FieldLabel htmlFor="optimization-max-turnover">
              最大换手率（%）
            </FieldLabel>
            <Input
              id="optimization-max-turnover"
              inputMode="decimal"
              onChange={(event) => setMaxTurnoverPercent(event.target.value)}
              value={maxTurnoverPercent}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="optimization-max-weight">
              单一证券上限（%）
            </FieldLabel>
            <Input
              id="optimization-max-weight"
              inputMode="decimal"
              onChange={(event) => setMaxAssetWeightPercent(event.target.value)}
              value={maxAssetWeightPercent}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="optimization-l2-gamma">
              分散强度
            </FieldLabel>
            <Input
              id="optimization-l2-gamma"
              inputMode="decimal"
              onChange={(event) => setL2Gamma(event.target.value)}
              value={l2Gamma}
            />
          </Field>
        </FieldGroup>

        <div className="grid gap-3 lg:grid-cols-2">
          <Card className="shadow-none">
            <CardContent className="flex items-start gap-3 p-4">
              <Checkbox
                checked={preserveIndustry}
                disabled={!hasCompleteIndustry}
                id="optimization-preserve-industry"
                onCheckedChange={(checked) => setPreserveIndustry(checked === true)}
              />
              <div className="flex min-w-0 flex-1 flex-col gap-3">
                <div>
                  <FieldLabel htmlFor="optimization-preserve-industry">
                    保持行业中性
                  </FieldLabel>
                  <p className="mt-1 text-xs text-muted-foreground">
                    相对源目标限制每个行业的权重漂移；风险预算行业上限仍会自动执行。
                  </p>
                </div>
                <Field>
                  <FieldLabel htmlFor="optimization-industry-tolerance">
                    行业漂移容忍度（%）
                  </FieldLabel>
                  <Input
                    disabled={!preserveIndustry}
                    id="optimization-industry-tolerance"
                    inputMode="decimal"
                    onChange={(event) =>
                      setIndustryTolerancePercent(event.target.value)
                    }
                    value={industryTolerancePercent}
                  />
                </Field>
                {!hasCompleteIndustry ? (
                  <p className="text-xs text-warning">
                    当前目标缺少完整正式行业分类，需先同步主数据。
                  </p>
                ) : null}
              </div>
            </CardContent>
          </Card>
          <Card className="shadow-none">
            <CardContent className="flex items-start gap-3 p-4">
              <Checkbox
                checked={preserveFactor}
                disabled={!hasCompleteFactor}
                id="optimization-preserve-factor"
                onCheckedChange={(checked) => setPreserveFactor(checked === true)}
              />
              <div className="flex min-w-0 flex-1 flex-col gap-3">
                <div>
                  <FieldLabel htmlFor="optimization-preserve-factor">
                    保持因子中性
                  </FieldLabel>
                  <p className="mt-1 text-xs text-muted-foreground">
                    相对源目标限制每个冻结因子暴露的漂移；风险预算因子上下限仍会自动执行。
                  </p>
                </div>
                <Field>
                  <FieldLabel htmlFor="optimization-factor-tolerance">
                    因子暴露容忍度（σ）
                  </FieldLabel>
                  <Input
                    disabled={!preserveFactor}
                    id="optimization-factor-tolerance"
                    inputMode="decimal"
                    onChange={(event) => setFactorTolerance(event.target.value)}
                    value={factorTolerance}
                  />
                </Field>
                {!hasCompleteFactor ? (
                  <p className="text-xs text-warning">
                    当前目标缺少完整冻结因子载荷，需先启用因子风险预算并保存新目标。
                  </p>
                ) : null}
              </div>
            </CardContent>
          </Card>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-muted-foreground">
            模型固定为受约束最低方差；现金权重沿用源目标，不预测短期收益。
          </p>
          <Button
            disabled={
              isSubmitting ||
              !riskSnapshot ||
              riskSnapshot.status !== "ready" ||
              target.status !== "active"
            }
            onClick={() => void handleGenerate()}
            type="button"
          >
            <Sparkles className="mr-2 size-4" />
            生成优化候选
          </Button>
        </div>

        {activeRun?.status === "infeasible" ? (
          <Alert variant="destructive">
            <AlertTitle>当前约束没有可采纳解</AlertTitle>
            <AlertDescription>
              {activeRun.diagnostics.message ??
                "请放宽行业、因子、单一证券或换手限制后重新生成。"}
            </AlertDescription>
          </Alert>
        ) : null}

        {activeRun?.status === "ready" ? (
          <>
            <div className="grid gap-3 border-y py-4 sm:grid-cols-2 xl:grid-cols-4">
              <OptimizationMetric
                label="年化波动率"
                value={`${formatPercent(
                  String(activeRun.metrics.before_annualized_volatility ?? 0),
                )} → ${formatPercent(
                  String(activeRun.metrics.after_annualized_volatility ?? 0),
                )}`}
              />
              <OptimizationMetric
                label="预计换手率"
                value={formatPercent(
                  String(activeRun.metrics.estimated_turnover ?? 0),
                )}
              />
              <OptimizationMetric
                label="集中度 HHI"
                value={`${formatPercent(
                  String(activeRun.metrics.before_concentration_hhi ?? 0),
                )} → ${formatPercent(
                  String(activeRun.metrics.after_concentration_hhi ?? 0),
                )}`}
              />
              <OptimizationMetric
                label="求解证据"
                value={`${activeRun.solver} · ${constraintEvidence.length} 项约束`}
              />
            </div>

            <div>
              <div className="mb-2 flex flex-wrap items-end justify-between gap-2">
                <div>
                  <h4 className="font-semibold text-foreground">候选权重变化</h4>
                  <p className="mt-1 text-xs text-muted-foreground">
                    零权重证券在采纳时会从新目标版本移除。
                  </p>
                </div>
                <span className="text-xs text-muted-foreground">
                  生成于 {formatDateTime(activeRun.created_at)}
                </span>
              </div>
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>证券</TableHead>
                      <TableHead>行业 / 币种</TableHead>
                      <TableHead>源目标</TableHead>
                      <TableHead>优化候选</TableHead>
                      <TableHead>变化</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {activeRun.candidate_weights.map((row) => (
                      <TableRow key={row.instrument_id}>
                        <TableCell className="font-medium text-foreground">
                          {row.symbol}
                          <span className="ml-1 text-xs text-muted-foreground">
                            {row.market}
                          </span>
                        </TableCell>
                        <TableCell>
                          {targetPositionsByInstrument.has(row.instrument_id)
                            ? formatIndustryExposure(
                                targetPositionsByInstrument.get(row.instrument_id)!,
                              )
                            : (row.industry ?? "未分类")}{" "}
                          · {row.currency ?? "未知"}
                        </TableCell>
                        <TableCell>
                          {formatPercent(String(row.before_weight))}
                        </TableCell>
                        <TableCell>
                          {formatPercent(String(row.candidate_weight))}
                        </TableCell>
                        <TableCell
                          className={
                            row.weight_change > 0
                              ? "text-positive"
                              : row.weight_change < 0
                                ? "text-negative"
                                : undefined
                          }
                        >
                          {row.weight_change > 0 ? "+" : ""}
                          {formatPercent(String(row.weight_change))}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </div>

            {constraintEvidence.length > 0 ? (
              <div>
                <h4 className="mb-2 font-semibold text-foreground">约束解释</h4>
                <div className="overflow-x-auto">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>约束</TableHead>
                        <TableHead>来源</TableHead>
                        <TableHead>源目标 → 候选</TableHead>
                        <TableHead>允许范围</TableHead>
                        <TableHead>结果</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {constraintEvidence.map((evidence) => (
                        <TableRow key={evidence.code}>
                          <TableCell className="font-medium text-foreground">
                            {evidence.label}
                          </TableCell>
                          <TableCell>
                            {evidence.source === "risk_budget"
                              ? "风险预算"
                              : evidence.source ===
                                  "request_relative_to_source_target"
                                ? "相对源目标"
                                : "本次请求"}
                          </TableCell>
                          <TableCell>
                            {formatPercent(String(evidence.before))} →{" "}
                            {formatPercent(String(evidence.after))}
                          </TableCell>
                          <TableCell>{constraintRange(evidence)}</TableCell>
                          <TableCell>
                            <StatusPill
                              tone={
                                evidence.status === "passed" ? "ok" : "failed"
                              }
                            >
                              {evidence.status === "passed" ? "通过" : "越界"}
                            </StatusPill>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </div>
            ) : null}

            {activeRun.decision_status === "pending" ? (
              <div className="flex flex-wrap justify-end gap-2 border-t pt-4">
                <Dialog
                  onOpenChange={(open) => {
                    setRejectDialogOpen(open);
                    if (open) {
                      setDecisionReason("");
                    }
                  }}
                  open={rejectDialogOpen}
                >
                  <DialogTrigger asChild>
                    <Button type="button" variant="outline">
                      驳回候选
                    </Button>
                  </DialogTrigger>
                  <DialogContent>
                    <DialogHeader>
                      <DialogTitle>驳回组合优化候选</DialogTitle>
                      <DialogDescription>
                        候选不会被删除，输入、求解结果和驳回理由会继续保留用于复盘。
                      </DialogDescription>
                    </DialogHeader>
                    <Field>
                      <FieldLabel htmlFor="optimization-reject-reason">
                        驳回理由
                      </FieldLabel>
                      <Textarea
                        id="optimization-reject-reason"
                        onChange={(event) => setDecisionReason(event.target.value)}
                        placeholder="例如：暂不接受当前换手幅度，等待下一次月度再平衡。"
                        value={decisionReason}
                      />
                    </Field>
                    <DialogFooter>
                      <Button
                        disabled={isSubmitting}
                        onClick={() => void handleReject()}
                        type="button"
                        variant="destructive"
                      >
                        确认驳回
                      </Button>
                    </DialogFooter>
                  </DialogContent>
                </Dialog>
                <Dialog
                  onOpenChange={(open) => {
                    setAdoptDialogOpen(open);
                    if (open) {
                      setDecisionReason("");
                      setTargetName(target.name);
                    }
                  }}
                  open={adoptDialogOpen}
                >
                  <DialogTrigger asChild>
                    <Button type="button">采纳并创建新目标</Button>
                  </DialogTrigger>
                  <DialogContent>
                    <DialogHeader>
                      <DialogTitle>采纳组合优化候选</DialogTitle>
                      <DialogDescription>
                        系统将创建新的不可变目标版本，但不会计算再平衡或生成订单。
                      </DialogDescription>
                    </DialogHeader>
                    <FieldGroup>
                      <Field>
                        <FieldLabel htmlFor="optimization-target-name">
                          目标组合名称
                        </FieldLabel>
                        <Input
                          id="optimization-target-name"
                          onChange={(event) => setTargetName(event.target.value)}
                          value={targetName}
                        />
                      </Field>
                      <Field>
                        <FieldLabel htmlFor="optimization-adopt-reason">
                          采纳理由
                        </FieldLabel>
                        <Textarea
                          id="optimization-adopt-reason"
                          onChange={(event) =>
                            setDecisionReason(event.target.value)
                          }
                          placeholder="说明风险改善、约束检查和本次投资判断。"
                          value={decisionReason}
                        />
                      </Field>
                    </FieldGroup>
                    <DialogFooter>
                      <Button
                        disabled={isSubmitting}
                        onClick={() => void handleAdopt()}
                        type="button"
                      >
                        确认采纳
                      </Button>
                    </DialogFooter>
                  </DialogContent>
                </Dialog>
              </div>
            ) : (
              <Alert>
                <AlertTitle>{runStatusText(activeRun)}</AlertTitle>
                <AlertDescription>
                  {activeRun.decision_reason ?? "该候选已经完成决策。"}
                </AlertDescription>
              </Alert>
            )}
          </>
        ) : null}

        {riskBudget?.enforce_covariance_risk ? (
          <p className="text-xs text-muted-foreground">
            年化波动率候选还必须低于风险预算上限{" "}
            {formatPercent(riskBudget.max_annualized_volatility)}；最低方差结果仍超限时，
            运行会被标记为不可行。
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}

function OptimizationMetric({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <div>
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 font-semibold text-foreground">{value}</p>
    </div>
  );
}
