import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import type {
  InvestmentPolicyRead,
  RiskBudgetRead,
  TargetPortfolioRead,
} from "@/types/rebalance";
import type { RiskSnapshotRead } from "@/types/risk";

import {
  formatIndustryExposure,
  formatMoney,
  formatPercent,
} from "./trading-format";
import {
  factorDefinition,
  factorLabel,
  type FactorCatalogDefinition,
} from "./trading-rebalance-model";

export function TargetSnapshot({
  target,
  policy,
  riskBudget,
  factorCatalog,
}: {
  target: TargetPortfolioRead;
  policy: InvestmentPolicyRead | null;
  riskBudget: RiskBudgetRead | null;
  factorCatalog: FactorCatalogDefinition[];
}) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="font-semibold text-foreground">
            {target.name} · v{target.version}
          </p>
          <div className="flex flex-wrap gap-2">
            <StatusPill tone={target.status === "active" ? "ok" : "degraded"}>
              {targetStatusText(target.status)}
            </StatusPill>
            {policy ? (
              <StatusPill tone="neutral">政策 v{policy.version}</StatusPill>
            ) : (
              <StatusPill tone="degraded">旧目标未绑定政策</StatusPill>
            )}
            {riskBudget ? (
              <StatusPill tone="neutral">风险预算 v{riskBudget.version}</StatusPill>
            ) : (
              <StatusPill tone="degraded">旧目标未绑定风险预算</StatusPill>
            )}
            <StatusPill tone="neutral">现金 {formatPercent(target.cash_target_weight)}</StatusPill>
          </div>
        </div>
        <p className="mt-1 text-sm text-muted-foreground">
          目标日 {target.as_of} · {target.rationale || "未填写调整理由"}
        </p>
        <div className="mt-3 flex flex-wrap gap-2 text-sm text-muted-foreground">
          {target.positions.map((position) => (
            <span
              className="rounded-md border border-border/70 bg-background px-2 py-1"
              key={position.id}
            >
              {position.symbol} {formatPercent(position.target_weight)}
              <span className="ml-1 text-xs">
                · {formatIndustryExposure(position)} ·{" "}
                {position.currency ?? "币种未知"}
              </span>
              {position.strategy_contributions.length > 0 ? (
                <span className="ml-1 text-xs">
                  ·{" "}
                  {position.strategy_contributions
                    .map(
                      (item) =>
                        `${item.strategy_code} ${formatPercent(item.contribution_weight)}`,
                    )
                    .join(" + ")}
                  </span>
              ) : null}
              {position.factor_exposures.length > 0 ? (
                <span className="ml-1 text-xs">
                  ·{" "}
                  {position.factor_exposures
                    .map((item) => {
                      const definition = factorDefinition(
                        item.factor_code,
                        factorCatalog,
                      );
                      const formatted =
                        definition?.scale === 100
                          ? formatPercent(item.exposure)
                          : `${Number(item.exposure).toFixed(2)}${definition?.unitLabel ?? ""}`;
                      return `${factorLabel(
                        item.factor_code,
                        factorCatalog,
                      )} ${formatted}`;
                    })
                    .join(" · ")}
                </span>
              ) : null}
            </span>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

export function TargetRiskSnapshotCard({
  snapshot,
  factorCatalog,
}: {
  snapshot: RiskSnapshotRead;
  factorCatalog: FactorCatalogDefinition[];
}) {
  const factorRiskStatus = snapshot.factor_risk_status ?? "not_applicable";
  const targetHistoricalTail = snapshot.historical_tail_risk?.target;
  const contributions = [...(snapshot.factor_contributions ?? [])].sort(
    (left, right) =>
      Math.abs(right.variance_contribution) -
      Math.abs(left.variance_contribution),
  );
  const specificContributions = [
    ...(snapshot.specific_contributions ?? []),
  ]
    .sort(
      (left, right) =>
        right.specific_variance_contribution -
        left.specific_variance_contribution,
    )
    .slice(0, 5);
  const factorStatusText =
    factorRiskStatus === "ready"
      ? "因子风险就绪"
      : factorRiskStatus === "insufficient"
        ? "因子收益历史不足"
        : "未配置研究因子模型";
  return (
    <Card className="border-primary/20 bg-primary/5 shadow-none">
      <CardContent className="flex flex-col gap-4 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <p className="font-semibold text-foreground">目标风险快照</p>
              <StatusPill
                tone={
                  factorRiskStatus === "ready"
                    ? "ok"
                    : factorRiskStatus === "insufficient"
                      ? "degraded"
                      : "neutral"
                }
              >
                {factorStatusText}
              </StatusPill>
              <StatusPill
                tone={snapshot.dataset_snapshot_id ? "ok" : "degraded"}
              >
                {snapshot.dataset_snapshot_id
                  ? `数据 Snapshot ${snapshot.dataset_snapshot_id.slice(0, 8)}`
                  : "兼容热投影（迁移中）"}
              </StatusPill>
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              {snapshot.as_of} · {snapshot.model_version} · 输入哈希{" "}
              {snapshot.input_hash.slice(0, 12)}…
            </p>
          </div>
          {snapshot.factor_model_code ? (
            <Badge variant="outline">{snapshot.factor_model_code}</Badge>
          ) : null}
        </div>
        {targetHistoricalTail ? (
          <Card className="border-warning/25 bg-warning/5 shadow-none">
            <CardContent className="p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-semibold text-foreground">
                  目标权重历史尾部
                </p>
                <Badge variant="outline">
                  {targetHistoricalTail.tail_observation_count} 个尾部观测
                </Badge>
              </div>
              <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <Metric
                  label="目标历史 VaR 95%"
                  value={formatMoney(targetHistoricalTail.historical_var_95)}
                />
                <Metric
                  label="目标历史 ES 95%"
                  value={formatMoney(
                    targetHistoricalTail.historical_expected_shortfall_95,
                  )}
                />
                <Metric
                  label={`最差单日 · ${targetHistoricalTail.worst_date}`}
                  value={`${formatPercent(targetHistoricalTail.worst_daily_return)} · ${formatMoney(targetHistoricalTail.worst_daily_loss)}`}
                />
                <Metric
                  label={`${targetHistoricalTail.drawdown_peak_date} 至 ${targetHistoricalTail.drawdown_trough_date}`}
                  value={`回撤 ${formatPercent(targetHistoricalTail.maximum_drawdown)} · ${formatMoney(targetHistoricalTail.maximum_drawdown_loss)}`}
                />
              </div>
              <p className="mt-3 text-xs leading-5 text-muted-foreground">
                使用与协方差相同的点时复权及 FX 收益矩阵，以固定目标权重逐日重放。
                单日 VaR 风险预算按正态与历史模拟 95% VaR 的较大值保守检查。
              </p>
            </CardContent>
          </Card>
        ) : (
          <Alert>
            <AlertTitle>该目标快照缺少历史尾部证据</AlertTitle>
            <AlertDescription>
              这是升级前保存的风险快照。重新生成后可核对目标历史 VaR、ES、
              最差日和历史回撤。
            </AlertDescription>
          </Alert>
        )}
        {factorRiskStatus === "ready" ? (
          <div className="flex flex-wrap gap-2">
            <StatusPill
              tone={
                snapshot.factor_industry_control_status === "ready"
                  ? "ok"
                  : "degraded"
              }
            >
              {snapshot.factor_industry_control_status === "ready"
                ? "行业控制已启用"
                : "行业控制不足"}
            </StatusPill>
            {Object.entries(
              snapshot.factor_categorical_control_statuses ?? {},
            )
              .filter(([controlCode]) => controlCode !== "industry")
              .map(([controlCode, status]) => (
                <StatusPill
                  key={controlCode}
                  tone={
                    status === "ready"
                      ? "ok"
                      : status === "not_applicable"
                        ? "neutral"
                        : "degraded"
                  }
                >
                  {factorControlLabel(controlCode)} ·{" "}
                  {status === "ready"
                    ? "已启用"
                    : status === "not_applicable"
                      ? "单一类别"
                      : "证据不足"}
                </StatusPill>
              ))}
            <StatusPill
              tone={
                snapshot.specific_risk_status === "ready"
                  ? "ok"
                  : "degraded"
              }
            >
              {snapshot.specific_risk_status === "ready"
                ? "特异风险已覆盖"
                : "特异风险覆盖不足"}
            </StatusPill>
            {snapshot.factor_regression_weight_scheme ? (
              <Badge variant="outline">
                加权回归 · {snapshot.factor_regression_weight_scheme}
              </Badge>
            ) : null}
          </div>
        ) : null}
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <Metric
            label="目标资产年化波动率"
            value={
              snapshot.factor_reference_annualized_volatility == null
                ? "-"
                : formatPercent(
                    snapshot.factor_reference_annualized_volatility,
                  )
            }
          />
          <Metric
            label="因子年化波动率"
            value={
              snapshot.factor_annualized_volatility == null
                ? "-"
                : formatPercent(snapshot.factor_annualized_volatility)
            }
          />
          <Metric
            label="特异年化波动率"
            value={
              snapshot.specific_annualized_volatility == null
                ? "-"
                : formatPercent(snapshot.specific_annualized_volatility)
            }
          />
          <Metric
            label="因子 + 特异年化波动率"
            value={
              snapshot.modeled_annualized_volatility == null
                ? "-"
                : formatPercent(snapshot.modeled_annualized_volatility)
            }
          />
          <Metric
            label="模型方差/资产方差"
            value={
              snapshot.modeled_explained_variance_ratio == null
                ? "-"
                : formatPercent(snapshot.modeled_explained_variance_ratio)
            }
          />
          <Metric
            label="因子收益观测"
            value={`${snapshot.factor_return_observation_count ?? 0} 期`}
          />
        </div>
        {factorRiskStatus === "insufficient" ? (
          <Alert className="border-warning/30 bg-warning/5">
            <AlertTitle>当前只能执行因子暴露门禁</AlertTitle>
            <AlertDescription>
              正式模型仍可按 zscore 上下限约束目标，但历史收益横截面不足以估计稳定协方差。
              请让研究覆盖至少 20 个带下一交易日标签的载荷日，每个横截面至少 10 只证券后发布新版本。
            </AlertDescription>
          </Alert>
        ) : null}
        {factorRiskStatus === "ready" ? (
          <div className="grid gap-3 lg:grid-cols-2 xl:grid-cols-3">
            <Card className="bg-background shadow-none">
              <CardContent className="p-4">
                <p className="text-sm font-semibold text-foreground">
                  组合因子暴露
                </p>
                <div className="mt-3 flex flex-col gap-2">
                  {Object.entries(
                    snapshot.portfolio_factor_exposures ?? {},
                  ).map(
                    ([factorCode, exposure]) => (
                      <div
                        className="flex items-center justify-between gap-3 text-sm"
                        key={factorCode}
                      >
                        <span className="text-muted-foreground">
                          {factorLabel(factorCode, factorCatalog)}
                        </span>
                        <span className="font-medium tabular-nums text-foreground">
                          {Number(exposure).toFixed(3)}σ
                        </span>
                      </div>
                    ),
                  )}
                </div>
              </CardContent>
            </Card>
            <Card className="bg-background shadow-none">
              <CardContent className="p-4">
                <p className="text-sm font-semibold text-foreground">
                  因子方差贡献
                </p>
                <div className="mt-3 flex flex-col gap-2">
                  {contributions.map((contribution) => (
                    <div
                      className="flex items-center justify-between gap-3 text-sm"
                      key={contribution.factor_code}
                    >
                      <span className="text-muted-foreground">
                        {factorLabel(
                          contribution.factor_code,
                          factorCatalog,
                        )}
                      </span>
                      <span className="font-medium tabular-nums text-foreground">
                        {formatPercent(contribution.variance_contribution)}
                      </span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
            <Card className="bg-background shadow-none">
              <CardContent className="p-4">
                <p className="text-sm font-semibold text-foreground">
                  特异风险贡献前五
                </p>
                {specificContributions.length > 0 ? (
                  <div className="mt-3 flex flex-col gap-2">
                    {specificContributions.map((contribution) => (
                      <div
                        className="flex items-center justify-between gap-3 text-sm"
                        key={contribution.instrument_id}
                      >
                        <span className="text-muted-foreground">
                          {contribution.market}/{contribution.symbol}
                        </span>
                        <span className="font-medium tabular-nums text-foreground">
                          {formatPercent(
                            contribution.specific_variance_contribution,
                          )}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="mt-3 text-sm leading-6 text-muted-foreground">
                    当前模型尚未形成完整的逐证券特异风险历史。
                  </p>
                )}
              </CardContent>
            </Card>
          </div>
        ) : null}
        {Number(
          snapshot.modeled_explained_variance_ratio ??
            snapshot.factor_explained_variance_ratio,
        ) > 1 ? (
          <p className="text-xs leading-5 text-muted-foreground">
            模型方差高于资产协方差投影，说明当前历史窗口或横截面模型存在尺度差异；该比率用于模型诊断，
            不应解释为传统回归 R²。
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}

export function Metric({ label, value }: { label: string; value: string }) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-4">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="mt-1 text-lg font-semibold text-foreground">{value}</p>
      </CardContent>
    </Card>
  );
}

function factorControlLabel(controlCode: string) {
  return (
    {
      country: "国家/地区",
      fundamental_profitability: "盈利能力",
      fundamental_leverage: "杠杆",
    }[controlCode] ?? controlCode
  );
}

function targetStatusText(status: string) {
  const labels: Record<string, string> = {
    active: "当前目标",
    policy_outdated: "政策已更新",
    risk_outdated: "风险预算已更新",
    superseded: "已被新版本取代",
  };
  return labels[status] ?? status;
}
