import type { OpenApiSchemas } from "./openapi.generated";

export type RunSummary = OpenApiSchemas["RunConsoleSummary"];
export type RunDetail = OpenApiSchemas["RunConsoleDetail"];
export type RunPage = OpenApiSchemas["RunConsolePage"];
export type RunEvents = OpenApiSchemas["RunConsoleEvents"];
export type RunEnvironment = OpenApiSchemas["ExecutionEnvironmentRead"];
export type BacktestDetailsRead = OpenApiSchemas["FixedBacktestDetailsRead"];
export type BacktestDetailRow = BacktestDetailsRead["items"][number];
export type BacktestDetailSection = BacktestDetailsRead["section"];
export type BacktestOverviewRead = OpenApiSchemas["FixedBacktestOverviewRead"];
export type BacktestOverviewPoint = OpenApiSchemas["BacktestOverviewPoint"];
export type BacktestDrawdownEpisode = OpenApiSchemas["BacktestDrawdownEpisode"];
export type FixedBacktestSubmission = OpenApiSchemas["FixedBacktestCreate"];
export type FixedMarketBar = OpenApiSchemas["FixedMarketBar"];
export type RunSubmission = OpenApiSchemas["RiskExecutionCreate"];
export type ExecutionRead = OpenApiSchemas["RiskExecutionRead"];
export type SavedResult = {
  contract: string;
  reference: Record<string, unknown>;
  result: Record<string, unknown>;
};
export type DataPreparationSubmission = OpenApiSchemas["DataPreparationCreate"];
export type DataPreparationOptions = OpenApiSchemas["DataPreparationOptionsRead"];

export type FactorICPoint = {
  cross_section: string;
  horizon: 1 | 5;
  ic: number;
  rank_ic: number;
  observation_count: number;
};

export type FactorGroupPoint = {
  cross_section: string;
  horizon: 1 | 5;
  returns_by_group: Record<string, number>;
  long_short_return: number;
};

export type FactorDiagnosticResult = {
  input: { factor: string; parameters: { horizon: 1 | 5; direction: -1 | 1; groups: number } };
  summary: {
    ic: number | null;
    rank_ic: number | null;
    icir: number | null;
    rank_icir: number | null;
    paired_count: number;
    ic_section_count: number;
    ic_observation_count: number;
    long_short_return: number | null;
    monotonicity: number | null;
    group_section_count: number;
    monotonicity_section_count: number;
  };
  ic_series: FactorICPoint[];
  group_series: FactorGroupPoint[];
  excluded_sections: Record<string, string>;
};

export const factorResultContract = "wealth-os.factor-evaluation-result/v1";
