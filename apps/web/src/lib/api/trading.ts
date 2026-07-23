import type {
  OrderCancelRequest,
  OrderPlanApproveRequest,
  OrderPlanCreate,
  OrderPlanRead,
  OrderPlanRejectRequest,
  OrderPlanRiskCheckRequest,
  OrderRead,
  SimulatedFillRequest,
  TradeRead,
} from "@/types/order";
import type { TradingOverviewFilters, TradingOverviewRead } from "@/types/trading";

import { getJson, postJson } from "./core";

export function fetchTrades(
  accessToken: string | null | undefined,
  filters?: { id?: string; limit?: number; offset?: number },
): Promise<TradeRead[]> {
  const params = new URLSearchParams();
  if (filters?.id) {
    params.set("id", filters.id);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<TradeRead[]>(`/api/v1/orders/trades${query ? `?${query}` : ""}`, accessToken);
}

export function createOrderPlan(
  accessToken: string,
  payload: OrderPlanCreate,
): Promise<OrderPlanRead> {
  return postJson<OrderPlanRead, OrderPlanCreate>("/api/v1/orders/plans", payload, accessToken);
}

export function runOrderPlanRiskCheck(
  accessToken: string,
  planId: string,
  payload: OrderPlanRiskCheckRequest,
): Promise<OrderPlanRead> {
  return postJson<OrderPlanRead, OrderPlanRiskCheckRequest>(
    `/api/v1/orders/plans/${encodeURIComponent(planId)}/risk-check`,
    payload,
    accessToken,
  );
}

export function approveOrderPlan(
  accessToken: string,
  planId: string,
  payload: OrderPlanApproveRequest,
): Promise<OrderRead> {
  return postJson<OrderRead, OrderPlanApproveRequest>(
    `/api/v1/orders/plans/${encodeURIComponent(planId)}/approve`,
    payload,
    accessToken,
  );
}

export function rejectOrderPlan(
  accessToken: string,
  planId: string,
  payload: OrderPlanRejectRequest,
): Promise<OrderPlanRead> {
  return postJson<OrderPlanRead, OrderPlanRejectRequest>(
    `/api/v1/orders/plans/${encodeURIComponent(planId)}/reject`,
    payload,
    accessToken,
  );
}

export function simulateFillOrder(
  accessToken: string,
  orderId: string,
  payload: SimulatedFillRequest = {},
): Promise<TradeRead> {
  return postJson<TradeRead, SimulatedFillRequest>(
    `/api/v1/orders/${encodeURIComponent(orderId)}/simulate-fill`,
    payload,
    accessToken,
  );
}

export function cancelOrder(
  accessToken: string,
  orderId: string,
  payload: OrderCancelRequest,
): Promise<OrderRead> {
  return postJson<OrderRead, OrderCancelRequest>(
    `/api/v1/orders/${encodeURIComponent(orderId)}/cancel`,
    payload,
    accessToken,
  );
}

export function fetchTradingOverview(
  accessToken: string | null | undefined,
  filters: TradingOverviewFilters = {},
): Promise<TradingOverviewRead> {
  const params = new URLSearchParams();
  if (filters.portfolioId) {
    params.set("portfolio_id", filters.portfolioId);
  }
  if (filters.accountId) {
    params.set("account_id", filters.accountId);
  }
  if (filters.tradeDate) {
    params.set("trade_date", filters.tradeDate);
  }
  if (filters.brokerType) {
    params.set("broker_type", filters.brokerType);
  }
  if (filters.environment) {
    params.set("environment", filters.environment);
  }
  if (filters.workspace) {
    params.set("workspace", filters.workspace);
  }
  const query = params.toString();
  return getJson<TradingOverviewRead>(
    `/api/v1/trading/overview${query ? `?${query}` : ""}`,
    accessToken,
  );
}
