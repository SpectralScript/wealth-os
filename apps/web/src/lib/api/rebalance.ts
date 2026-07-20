import type {
  InvestmentPolicyCreate,
  InvestmentPolicyRead,
  MultiStrategyTargetCreate,
  RebalanceAdjustRequest,
  RebalanceApproveRequest,
  RebalanceBatchApproveRequest,
  RebalanceCalculateRequest,
  RebalanceProposalRead,
  RebalanceRejectRequest,
  RiskBudgetCreate,
  RiskBudgetRead,
  TargetPortfolioCreate,
  TargetPortfolioRead,
} from "@/types/rebalance";

import { getJson, postJson } from "./core";

export function fetchTargetPortfolios(
  accessToken: string | null | undefined,
  portfolioId?: string,
): Promise<TargetPortfolioRead[]> {
  const params = new URLSearchParams();
  if (portfolioId) {
    params.set("portfolio_id", portfolioId);
  }
  const query = params.toString();
  return getJson<TargetPortfolioRead[]>(
    `/api/v1/rebalance/targets${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchInvestmentPolicies(
  accessToken: string | null | undefined,
  portfolioId?: string,
): Promise<InvestmentPolicyRead[]> {
  const params = new URLSearchParams();
  if (portfolioId) {
    params.set("portfolio_id", portfolioId);
  }
  const query = params.toString();
  return getJson<InvestmentPolicyRead[]>(
    `/api/v1/investment-policies${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function createInvestmentPolicy(
  accessToken: string,
  payload: InvestmentPolicyCreate,
): Promise<InvestmentPolicyRead> {
  return postJson<InvestmentPolicyRead, InvestmentPolicyCreate>(
    "/api/v1/investment-policies",
    payload,
    accessToken,
  );
}

export function fetchRiskBudgets(
  accessToken: string | null | undefined,
  portfolioId?: string,
): Promise<RiskBudgetRead[]> {
  const params = new URLSearchParams();
  if (portfolioId) {
    params.set("portfolio_id", portfolioId);
  }
  const query = params.toString();
  return getJson<RiskBudgetRead[]>(
    `/api/v1/risk-budgets${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function createRiskBudget(
  accessToken: string,
  payload: RiskBudgetCreate,
): Promise<RiskBudgetRead> {
  return postJson<RiskBudgetRead, RiskBudgetCreate>(
    "/api/v1/risk-budgets",
    payload,
    accessToken,
  );
}

export function createTargetPortfolio(
  accessToken: string,
  payload: TargetPortfolioCreate,
): Promise<TargetPortfolioRead> {
  return postJson<TargetPortfolioRead, TargetPortfolioCreate>(
    "/api/v1/rebalance/targets",
    payload,
    accessToken,
  );
}

export function createMultiStrategyTarget(
  accessToken: string,
  payload: MultiStrategyTargetCreate,
): Promise<TargetPortfolioRead> {
  return postJson<TargetPortfolioRead, MultiStrategyTargetCreate>(
    "/api/v1/rebalance/targets/compose",
    payload,
    accessToken,
  );
}

export function fetchRebalanceProposals(
  accessToken: string | null | undefined,
  portfolioId?: string,
): Promise<RebalanceProposalRead[]> {
  const params = new URLSearchParams();
  if (portfolioId) {
    params.set("portfolio_id", portfolioId);
  }
  const query = params.toString();
  return getJson<RebalanceProposalRead[]>(
    `/api/v1/rebalance/proposals${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function calculateRebalanceProposal(
  accessToken: string,
  targetPortfolioId: string,
  payload: RebalanceCalculateRequest,
): Promise<RebalanceProposalRead> {
  return postJson<RebalanceProposalRead, RebalanceCalculateRequest>(
    `/api/v1/rebalance/targets/${encodeURIComponent(targetPortfolioId)}/proposals`,
    payload,
    accessToken,
  );
}

export function approveRebalanceProposal(
  accessToken: string,
  proposalId: string,
  payload: RebalanceApproveRequest,
): Promise<RebalanceProposalRead> {
  return postJson<RebalanceProposalRead, RebalanceApproveRequest>(
    `/api/v1/rebalance/proposals/${encodeURIComponent(proposalId)}/approve`,
    payload,
    accessToken,
  );
}

export function batchApproveRebalanceProposals(
  accessToken: string,
  payload: RebalanceBatchApproveRequest,
): Promise<RebalanceProposalRead[]> {
  return postJson<RebalanceProposalRead[], RebalanceBatchApproveRequest>(
    "/api/v1/rebalance/proposals/batch-approve",
    payload,
    accessToken,
  );
}

export function adjustRebalanceProposal(
  accessToken: string,
  proposalId: string,
  payload: RebalanceAdjustRequest,
): Promise<RebalanceProposalRead> {
  return postJson<RebalanceProposalRead, RebalanceAdjustRequest>(
    `/api/v1/rebalance/proposals/${encodeURIComponent(proposalId)}/adjust`,
    payload,
    accessToken,
  );
}

export function rejectRebalanceProposal(
  accessToken: string,
  proposalId: string,
  payload: RebalanceRejectRequest,
): Promise<RebalanceProposalRead> {
  return postJson<RebalanceProposalRead, RebalanceRejectRequest>(
    `/api/v1/rebalance/proposals/${encodeURIComponent(proposalId)}/reject`,
    payload,
    accessToken,
  );
}

export function convertRebalanceProposal(
  accessToken: string,
  proposalId: string,
): Promise<RebalanceProposalRead> {
  return postJson<RebalanceProposalRead, Record<string, never>>(
    `/api/v1/rebalance/proposals/${encodeURIComponent(proposalId)}/convert`,
    {},
    accessToken,
  );
}
