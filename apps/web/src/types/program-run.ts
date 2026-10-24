import type { OpenApiSchemas } from "./openapi.generated";

export type RunSummary = OpenApiSchemas["RunConsoleSummary"];
export type RunDetail = OpenApiSchemas["RunConsoleDetail"];
export type RunPage = OpenApiSchemas["RunConsolePage"];
export type RunEvents = OpenApiSchemas["RunConsoleEvents"];
export type RunEnvironment = OpenApiSchemas["ExecutionEnvironmentRead"];
export type RunSubmission = OpenApiSchemas["RiskExecutionCreate"];
export type ExecutionRead = OpenApiSchemas["RiskExecutionRead"];
export type SavedResult = {
  contract: string;
  reference: Record<string, unknown>;
  result: Record<string, unknown>;
};
export type DataPreparationSubmission = OpenApiSchemas["DataPreparationCreate"];
export type DataPreparationOptions = OpenApiSchemas["DataPreparationOptionsRead"];
