import type {
  BrokerStatementImportCreate,
  BrokerStatementImportDecision,
  BrokerStatementImportDetailRead,
  BrokerStatementImportRead,
  BrokerStatementTemplateRead,
  FutuOpenDCashDividendImportCreate,
  FutuOpenDCashFlowPreviewCreate,
  FutuOpenDCashFlowPreviewRead,
  IbkrFlexCorporateActionImportCreate,
} from "@/types/broker-statement";

import { getJson, postJson } from "./core";

export function fetchBrokerStatementTemplate(
  accessToken: string,
): Promise<BrokerStatementTemplateRead> {
  return getJson<BrokerStatementTemplateRead>(
    "/api/v1/broker-statement-imports/template",
    accessToken,
  );
}

export function fetchBrokerStatementImports(
  accessToken: string,
  portfolioId?: string,
): Promise<BrokerStatementImportRead[]> {
  const query = portfolioId ? `?portfolio_id=${encodeURIComponent(portfolioId)}` : "";
  return getJson<BrokerStatementImportRead[]>(
    `/api/v1/broker-statement-imports${query}`,
    accessToken,
  );
}

export function fetchBrokerStatementImport(
  accessToken: string,
  statementImportId: string,
): Promise<BrokerStatementImportDetailRead> {
  return getJson<BrokerStatementImportDetailRead>(
    `/api/v1/broker-statement-imports/${encodeURIComponent(statementImportId)}`,
    accessToken,
  );
}

export function createBrokerStatementImport(
  accessToken: string,
  payload: BrokerStatementImportCreate,
): Promise<BrokerStatementImportDetailRead> {
  return postJson<BrokerStatementImportDetailRead, BrokerStatementImportCreate>(
    "/api/v1/broker-statement-imports",
    payload,
    accessToken,
  );
}

export function createIbkrFlexCorporateActionImport(
  accessToken: string,
  payload: IbkrFlexCorporateActionImportCreate,
): Promise<BrokerStatementImportDetailRead> {
  return postJson<BrokerStatementImportDetailRead, IbkrFlexCorporateActionImportCreate>(
    "/api/v1/broker-statement-imports/ibkr-flex-corporate-actions",
    payload,
    accessToken,
  );
}

export function previewFutuOpenDCashFlow(
  accessToken: string,
  payload: FutuOpenDCashFlowPreviewCreate,
): Promise<FutuOpenDCashFlowPreviewRead> {
  return postJson<FutuOpenDCashFlowPreviewRead, FutuOpenDCashFlowPreviewCreate>(
    "/api/v1/broker-statement-imports/futu-opend-cash-flow/preview",
    payload,
    accessToken,
  );
}

export function createFutuOpenDCashDividendImport(
  accessToken: string,
  payload: FutuOpenDCashDividendImportCreate,
): Promise<BrokerStatementImportDetailRead> {
  return postJson<BrokerStatementImportDetailRead, FutuOpenDCashDividendImportCreate>(
    "/api/v1/broker-statement-imports/futu-opend-cash-dividends",
    payload,
    accessToken,
  );
}

export function applyBrokerStatementImport(
  accessToken: string,
  statementImportId: string,
  payload: BrokerStatementImportDecision,
): Promise<BrokerStatementImportRead> {
  return postJson<BrokerStatementImportRead, BrokerStatementImportDecision>(
    `/api/v1/broker-statement-imports/${encodeURIComponent(statementImportId)}/apply`,
    payload,
    accessToken,
  );
}

export function rejectBrokerStatementImport(
  accessToken: string,
  statementImportId: string,
  payload: BrokerStatementImportDecision,
): Promise<BrokerStatementImportRead> {
  return postJson<BrokerStatementImportRead, BrokerStatementImportDecision>(
    `/api/v1/broker-statement-imports/${encodeURIComponent(statementImportId)}/reject`,
    payload,
    accessToken,
  );
}
