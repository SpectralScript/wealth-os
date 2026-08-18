export type SystemStatusCode = "ok" | "warning" | "failed" | "unknown";

export type SystemComponentStatus = {
  status: SystemStatusCode;
  status_text: string;
  message: string;
};

export type SystemStatusResponse = {
  service: string;
  version: string;
  environment: string;
  checked_at: string;
  database: SystemComponentStatus;
  backups: SystemComponentStatus;
  deployment: SystemComponentStatus;
  strategy_health_alerting: SystemComponentStatus;
  quant_runtime: SystemComponentStatus;
};
