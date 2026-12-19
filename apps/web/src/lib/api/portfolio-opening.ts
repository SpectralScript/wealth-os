import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export type ActualPortfolio = OpenApiSchemas["PortfolioRead"];
export type ActualAccount = OpenApiSchemas["PortfolioAccountRead"];
export type AccountInput = OpenApiSchemas["ExternalAccountCreate"];
export type PortfolioInput = OpenApiSchemas["ExternalPortfolioCreate"];
export type OpeningInput = OpenApiSchemas["OpeningFactCreate"];
export type OpeningVersion = OpenApiSchemas["OpeningFactRead"];
export type OpeningCurrency = AccountInput["currency"];

export const fetchActualPortfolios = (token: string, signal: AbortSignal) =>
  getJson<ActualPortfolio[]>("/api/v1/portfolios/actual", token, signal);

export const createActualPortfolio = (token: string, input: PortfolioInput) =>
  postJson<OpenApiSchemas["PortfolioSetupRead"], PortfolioInput>("/api/v1/portfolios/actual", input, token);

export const fetchActualAccounts = (token: string, portfolio: string, signal: AbortSignal) =>
  getJson<ActualAccount[]>(`/api/v1/portfolios/${encodeURIComponent(portfolio)}/actual-accounts`, token, signal);

export const createActualAccount = (token: string, portfolio: string, input: AccountInput) =>
  postJson<ActualAccount, AccountInput>(`/api/v1/portfolios/${encodeURIComponent(portfolio)}/actual-accounts`, input, token);

export const fetchOpeningHistory = (token: string, portfolio: string, account: string, before: number | null, signal: AbortSignal) =>
  getJson<OpenApiSchemas["OpeningHistory"]>(
    `/api/v1/portfolios/${encodeURIComponent(portfolio)}/actual-accounts/${encodeURIComponent(account)}/opening-facts${before ? `?before=${before}` : ""}`,
    token, signal,
  );

export const fetchOpeningVersion = (token: string, portfolio: string, account: string, version: number, signal: AbortSignal) =>
  getJson<OpeningVersion>(
    `/api/v1/portfolios/${encodeURIComponent(portfolio)}/actual-accounts/${encodeURIComponent(account)}/opening-facts/${version}`,
    token, signal,
  );

export const confirmOpening = (token: string, portfolio: string, account: string, payload: OpeningInput, key: string) =>
  postJson<OpeningVersion, OpeningInput>(
    `/api/v1/portfolios/${encodeURIComponent(portfolio)}/actual-accounts/${encodeURIComponent(account)}/opening-facts`,
    payload, token, { "Idempotency-Key": key },
  );

export const fetchAccountPositions = (token: string, portfolio: string, account: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["PositionRead"][]>(`/api/v1/portfolios/${encodeURIComponent(portfolio)}/positions`, token, signal)
    .then((rows) => rows.filter((row) => row.account_id === account));

export const fetchAccountLots = (token: string, portfolio: string, account: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["PositionLotRead"][]>(
    `/api/v1/portfolios/${encodeURIComponent(portfolio)}/position-lots?account_id=${encodeURIComponent(account)}`, token, signal,
  );

export type AllocationView = OpenApiSchemas["AllocationView"];
export type AllocationCommand = OpenApiSchemas["AllocationCommand"];

const methodUrl = (account: ActualAccount) =>
  `/api/v1/portfolios/${encodeURIComponent(account.portfolio_id)}/actual-accounts/${encodeURIComponent(account.id)}/methods`;

export const readMethods = (account: ActualAccount, token: string, version: number | null, signal: AbortSignal) =>
  getJson<AllocationView>(methodUrl(account) + (version ? "?version=" + version : ""), token, signal);

export const saveMethods = (account: ActualAccount, token: string, input: AllocationCommand, key: string) =>
  postJson<AllocationView, AllocationCommand>(methodUrl(account), input, token, { "Idempotency-Key": key });
