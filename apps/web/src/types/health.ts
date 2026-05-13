export type HealthStatus = "OK" | "DEGRADED" | "FAILED";

export type ComponentHealth = {
  name: string;
  status: HealthStatus;
  message: string;
};

export type HealthResponse = {
  service: string;
  environment: string;
  status: HealthStatus;
  version: string;
  checked_at: string;
  components: ComponentHealth[];
};
