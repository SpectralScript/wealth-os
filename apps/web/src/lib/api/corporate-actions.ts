import type {
  CorporateActionBrokerSettlementRead,
  CorporateActionBrokerSettlementResolve,
  CorporateActionEntitlementRead,
  CorporateActionSymbolChangeCreate,
  CorporateActionTerminalSettlementCreate,
  InstrumentLifecycleEventApplicationRead,
} from "@/types/corporate-action";
import type { CorporateActionRead } from "@/types/market";

import { getJson, postJson } from "./core";

export function fetchCorporateActionEntitlements(
  accessToken: string,
  portfolioId: string,
  filters: { accountId?: string; status?: string; limit?: number } = {},
): Promise<CorporateActionEntitlementRead[]> {
  const params = new URLSearchParams();
  if (filters.accountId) {
    params.set("account_id", filters.accountId);
  }
  if (filters.status) {
    params.set("status", filters.status);
  }
  if (filters.limit) {
    params.set("limit", String(filters.limit));
  }
  const query = params.toString();
  return getJson<CorporateActionEntitlementRead[]>(
    `/api/v1/portfolios/${encodeURIComponent(
      portfolioId,
    )}/corporate-actions/entitlements${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function processCorporateActions(
  accessToken: string,
  portfolioId: string,
  asOf: string,
): Promise<CorporateActionEntitlementRead[]> {
  return postJson<CorporateActionEntitlementRead[], { as_of: string }>(
    `/api/v1/portfolios/${encodeURIComponent(
      portfolioId,
    )}/corporate-actions/process`,
    { as_of: asOf },
    accessToken,
  );
}

export function createTerminalCashSettlement(
  accessToken: string,
  payload: CorporateActionTerminalSettlementCreate,
): Promise<CorporateActionRead> {
  return postJson<CorporateActionRead, CorporateActionTerminalSettlementCreate>(
    "/api/v1/corporate-actions/terminal-cash-settlements",
    payload,
    accessToken,
  );
}

export function createCorporateActionSymbolChange(
  accessToken: string,
  payload: CorporateActionSymbolChangeCreate,
): Promise<InstrumentLifecycleEventApplicationRead> {
  return postJson<InstrumentLifecycleEventApplicationRead, CorporateActionSymbolChangeCreate>(
    "/api/v1/corporate-actions/symbol-changes",
    payload,
    accessToken,
  );
}

export function fetchInstrumentLifecycleEvents(
  accessToken: string,
  filters: {
    status?: "scheduled" | "blocked" | "applied";
    limit?: number;
  } = {},
): Promise<InstrumentLifecycleEventApplicationRead[]> {
  const params = new URLSearchParams();
  if (filters.status) {
    params.set("status", filters.status);
  }
  if (filters.limit) {
    params.set("limit", String(filters.limit));
  }
  const query = params.toString();
  return getJson<InstrumentLifecycleEventApplicationRead[]>(
    `/api/v1/corporate-actions/instrument-lifecycle-events${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function processInstrumentLifecycleEvents(
  accessToken: string,
  asOf: string,
): Promise<InstrumentLifecycleEventApplicationRead[]> {
  return postJson<InstrumentLifecycleEventApplicationRead[], { as_of: string }>(
    "/api/v1/corporate-actions/instrument-lifecycle-events/process",
    { as_of: asOf },
    accessToken,
  );
}

export function resolveCorporateActionBrokerSettlement(
  accessToken: string,
  settlementId: string,
  payload: CorporateActionBrokerSettlementResolve,
): Promise<CorporateActionBrokerSettlementRead> {
  return postJson<CorporateActionBrokerSettlementRead, CorporateActionBrokerSettlementResolve>(
    `/api/v1/corporate-actions/broker-settlements/${encodeURIComponent(
      settlementId,
    )}/resolve`,
    payload,
    accessToken,
  );
}
