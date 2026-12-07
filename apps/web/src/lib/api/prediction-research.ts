import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export const PREDICTION_RESEARCH_PATH = "/research/predictions";
export const INDUSTRY_STOCK_RANKING_PATH = `${PREDICTION_RESEARCH_PATH}/industry-stock-ranking`;
export const STOCK_RANKING_PATH = `${PREDICTION_RESEARCH_PATH}/stock-ranking`;
export const STOCK_RETURN_FORECAST_PATH = `${PREDICTION_RESEARCH_PATH}/stock-return-forecast`;
export const STOCK_RISK_FORECAST_PATH = `${PREDICTION_RESEARCH_PATH}/stock-risk`;
export const predictionCatalogKey = (owner: string) => ["prediction-research-catalog", owner] as const;

export type PredictionFamily = OpenApiSchemas["PredictionFamilyRead"];
export type PredictionTask = OpenApiSchemas["PredictionTaskRead"];
export type PredictionReview = OpenApiSchemas["PredictionReviewRead"];
export type IndustryForecast = OpenApiSchemas["IndustryForecastRead"];
export type IndustryRanking = OpenApiSchemas["IndustryRankingRead"];
export type StockRanking = OpenApiSchemas["StockRankingRead"];
export type StockReturn = OpenApiSchemas["StockReturnRead"];
export type StockReturnComparison = OpenApiSchemas["StockReturnComparisonRead"];
export type StockRisk = OpenApiSchemas["StockRiskRead"];
export type MarketForecast = OpenApiSchemas["MarketForecastRead"];
export type MarketDirection = OpenApiSchemas["MarketDirectionResearchRead"];
export type MarketRisk = OpenApiSchemas["MarketRiskPredictionRead"];
type ReviewRequest = OpenApiSchemas["PredictionReviewCreate"];

export function fetchPredictionCatalog(token: string, signal?: AbortSignal) {
  return getJson<PredictionFamily[]>("/api/v1/quant/prediction-research", token, signal);
}

export type ModelPublication = OpenApiSchemas["ModelPublicationRead"];

export function fetchModelPublications(token: string, signal?: AbortSignal) {
  return getJson<ModelPublication[]>("/api/v1/data/model-publications", token, signal);
}

export function fetchIndustryForecast(token: string, horizon: string, sampleDate: string, signal?: AbortSignal, version?: string) {
  const query = new URLSearchParams({ horizon });
  if (sampleDate) query.set("sample_date", sampleDate);
  if (version) query.set("version", version);
  return getJson<IndustryForecast>(`/api/v1/data/industry-forecast?${query}`, token, signal);
}

export function fetchIndustryRanking(
  token: string, horizon: string, sampleDate: string, cost: string, signal?: AbortSignal, version?: string,
) {
  const query = new URLSearchParams({ horizon, round_trip_cost_bps: cost });
  if (sampleDate) query.set("sample_date", sampleDate);
  if (version) query.set("version", version);
  return getJson<IndustryRanking>(`/api/v1/data/industry-ranking?${query}`, token, signal);
}

export function fetchStockRanking(token: string, horizon: string, sampleDate: string, signal?: AbortSignal, version?: string) {
  const query = new URLSearchParams({ horizon });
  if (sampleDate) query.set("sample_date", sampleDate);
  if (version) query.set("version", version);
  return getJson<StockRanking>(`/api/v1/data/stock-ranking?${query}`, token, signal);
}

export function fetchIndustryStockRanking(
  token: string, horizon: string, sampleDate: string, history: string, signal?: AbortSignal, version?: string,
) {
  const query = new URLSearchParams({ horizon, history });
  if (sampleDate) query.set("sample_date", sampleDate);
  if (version) query.set("version", version);
  return getJson<StockRanking>(`/api/v1/data/industry-stock-ranking?${query}`, token, signal);
}

export function fetchStockReturns(
  token: string, horizon: string, sampleDate: string, history: string, signal?: AbortSignal, version?: string,
) {
  const query = new URLSearchParams({ horizon, history });
  if (sampleDate) query.set("sample_date", sampleDate);
  if (version) query.set("version", version);
  return getJson<StockReturn>(`/api/v1/data/stock-return-forecast?${query}`, token, signal);
}

export function fetchStockRisk(
  token: string, horizon: string, sampleDate: string, threshold: string, signal?: AbortSignal, version?: string,
) {
  const query = new URLSearchParams({ horizon });
  if (sampleDate) query.set("sample_date", sampleDate);
  if (version) query.set("version", version);
  if (threshold !== "default") query.set("loss_threshold", threshold);
  return getJson<StockRisk>(`/api/v1/data/stock-risk-forecast?${query}`, token, signal);
}

export function fetchMarketForecast(token: string, horizon: string, sampleDate: string, signal?: AbortSignal, version?: string) {
  const query = new URLSearchParams({ horizon });
  if (sampleDate) query.set("sample_date", sampleDate);
  if (version) query.set("version", version);
  return getJson<MarketForecast>(`/api/v1/data/market-forecast?${query}`, token, signal);
}

export function fetchMarketRisk(
  token: string, horizon: string, sampleDate: string, threshold: string, signal?: AbortSignal, version?: string,
) {
  const query = new URLSearchParams({ horizon });
  if (sampleDate) query.set("sample_date", sampleDate);
  if (version) query.set("version", version);
  if (threshold !== "default") query.set("loss_threshold", threshold);
  return getJson<MarketRisk>(`/api/v1/data/market-risk?${query}`, token, signal);
}

export function fetchMarketDirection(
  token: string, horizon: string, sampleDate: string, signal?: AbortSignal, version?: string,
) {
  const query = new URLSearchParams({ horizon });
  if (sampleDate) query.set("sample_date", sampleDate);
  if (version) query.set("version", version);
  return getJson<MarketDirection>(`/api/v1/data/market-direction?${query}`, token, signal);
}

export function reviewPredictions(token: string, request: ReviewRequest) {
  return postJson<PredictionReview, ReviewRequest>("/api/v1/program-runs/prediction-review", request, token);
}

export function predictionLabelName(label: string) {
  const match = /^forward_(adjusted_return|maximum_drawdown)_(\d+)d$/.exec(label);
  if (!match) return label;
  return `未来 ${match[2]} 个交易日${match[1] === "adjusted_return" ? "复权收益" : "最大回撤"}`;
}
