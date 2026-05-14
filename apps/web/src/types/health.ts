export type HealthStatus = "OK" | "DEGRADED" | "FAILED";

export type ComponentHealth = {
  name: string;
  display_name: string;
  status: HealthStatus;
  status_text: string;
  message: string;
};

export type HealthResponse = {
  service: string;
  environment: string;
  status: HealthStatus;
  status_text: string;
  version: string;
  checked_at: string;
  components: ComponentHealth[];
};
