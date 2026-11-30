import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export type PolicyCapitalInput = OpenApiSchemas["PolicyCapitalInput-Input"];
export type PolicyCapitalDetail = OpenApiSchemas["PolicyCapitalDetail"];
export type PolicyCapitalReport = OpenApiSchemas["PolicyCapitalReport"];
export type PolicyCapitalMode = PolicyCapitalInput["mode"];

export const fetchPolicyCapitalCatalog = (token: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["PolicyCapitalCatalog"]>("/api/v1/market-monitor/policy-capital/catalog", token, signal);

export const fetchPolicyCapitalWatchlist = (token: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["PolicyCapitalCatalog"]>("/api/v1/market-monitor/policy-capital/catalog?include_example=false", token, signal);

export const fetchPolicyCapitalNotices = (token: string, page: number, signal: AbortSignal) =>
  getJson<OpenApiSchemas["PolicyCapitalNoticesFeed"]>(`/api/v1/market-monitor/policy-capital/notices?page=${page}`, token, signal);

export const fetchPolicyCapitalStock = (token: string, symbol: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["PolicyCapitalStockFeed"]>(`/api/v1/market-monitor/policy-capital/stock-holdings?symbol=${encodeURIComponent(symbol)}`, token, signal);

export const fetchPolicyCapitalEtf = (token: string, symbol: string, days: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["PolicyCapitalEtfFeed"]>(`/api/v1/market-monitor/policy-capital/etf-shares?${new URLSearchParams({ symbol, days })}`, token, signal);

export function fetchPolicyCapitalSnapshots(token: string, mode: PolicyCapitalMode | "all", cursor: string, signal: AbortSignal) {
  const query = new URLSearchParams();
  if (mode !== "all") query.set("mode", mode);
  if (cursor) query.set("cursor", cursor);
  return getJson<OpenApiSchemas["PolicyCapitalPage"]>(`/api/v1/market-monitor/policy-capital/snapshots${query.size ? `?${query}` : ""}`, token, signal);
}

export const fetchPolicyCapitalSnapshot = (token: string, id: string, signal: AbortSignal) =>
  getJson<PolicyCapitalDetail>(`/api/v1/market-monitor/policy-capital/snapshots/${encodeURIComponent(id)}`, token, signal);

export const savePolicyCapitalSnapshot = (token: string, packet: PolicyCapitalInput) =>
  postJson<PolicyCapitalDetail, PolicyCapitalInput>("/api/v1/market-monitor/policy-capital/snapshots", packet, token);
