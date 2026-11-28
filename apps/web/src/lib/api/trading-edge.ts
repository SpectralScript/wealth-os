import type { OpenApiSchemas } from "@/types/openapi.generated";

import { postJson } from "./core";

export type ExpectancyScenario = OpenApiSchemas["ExpectancyScenario"];
export type ExpectancyRead = OpenApiSchemas["ExpectancyRead"];
export type EarningsValuationScenario = OpenApiSchemas["EarningsValuationScenario"];
export type EarningsValuationRead = OpenApiSchemas["EarningsValuationRead"];
export type FundamentalRepricingScenario = OpenApiSchemas["FundamentalRepricingScenario"];
export type FundamentalRepricingRead = OpenApiSchemas["FundamentalRepricingRead"];

export function previewTradeExpectancy(token: string, scenario: ExpectancyScenario, signal: AbortSignal) {
  return postJson<ExpectancyRead, ExpectancyScenario>(
    "/api/v1/quant/trading-edge/expectancy", scenario, token, undefined, signal,
  );
}

export function previewEarningsValuation(token: string, scenario: EarningsValuationScenario, signal: AbortSignal) {
  return postJson<EarningsValuationRead, EarningsValuationScenario>(
    "/api/v1/quant/trading-edge/earnings-valuation", scenario, token, undefined, signal,
  );
}

export function previewFundamentalRepricing(token: string, scenario: FundamentalRepricingScenario, signal: AbortSignal) {
  return postJson<FundamentalRepricingRead, FundamentalRepricingScenario>(
    "/api/v1/quant/trading-edge/fundamental-repricing", scenario, token, undefined, signal,
  );
}

export type ResidualReturnScenario = OpenApiSchemas["ResidualReturnScenario"];
export type ResidualReturnRead = OpenApiSchemas["ResidualReturnRead"];

export function previewResidualReturn(token: string, scenario: ResidualReturnScenario, signal: AbortSignal) {
  return postJson<ResidualReturnRead, ResidualReturnScenario>(
    "/api/v1/quant/trading-edge/residual-return", scenario, token, undefined, signal,
  );
}
