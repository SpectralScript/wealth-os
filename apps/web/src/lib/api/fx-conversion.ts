import type {
  FxConversionExecutionResult,
  FxConversionPlanRead,
} from "@/types/fx-conversion";

import { getJson, postJson } from "./core";

export function createRebalanceFxConversionPlan(
  accessToken: string,
  proposalId: string,
  requirementId: string,
  payload: { reason: string; idempotency_key: string },
): Promise<FxConversionPlanRead> {
  return postJson<FxConversionPlanRead, { reason: string; idempotency_key: string }>(
    `/api/v1/rebalance/proposals/${encodeURIComponent(
      proposalId,
    )}/fx-requirements/${encodeURIComponent(requirementId)}/plan`,
    payload,
    accessToken,
  );
}

export function fetchFxConversionPlans(
  accessToken: string,
  portfolioId: string,
): Promise<FxConversionPlanRead[]> {
  return getJson<FxConversionPlanRead[]>(
    `/api/v1/portfolios/${encodeURIComponent(portfolioId)}/fx-conversions`,
    accessToken,
  );
}

export function approveFxConversionPlan(
  accessToken: string,
  portfolioId: string,
  planId: string,
  payload: { expected_version: number; reason: string },
): Promise<FxConversionPlanRead> {
  return postJson<FxConversionPlanRead, { expected_version: number; reason: string }>(
    `/api/v1/portfolios/${encodeURIComponent(
      portfolioId,
    )}/fx-conversions/${encodeURIComponent(planId)}/approve`,
    payload,
    accessToken,
  );
}

export function executeFxConversionPlan(
  accessToken: string,
  portfolioId: string,
  planId: string,
  payload: { expected_version: number; idempotency_key: string },
): Promise<FxConversionExecutionResult> {
  return postJson<
    FxConversionExecutionResult,
    { expected_version: number; idempotency_key: string }
  >(
    `/api/v1/portfolios/${encodeURIComponent(
      portfolioId,
    )}/fx-conversions/${encodeURIComponent(planId)}/execute`,
    payload,
    accessToken,
  );
}
