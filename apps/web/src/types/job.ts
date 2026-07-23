export type JobStatus =
  | "queued"
  | "running"
  | "succeeded"
  | "failed"
  | "cancelled"
  | "timed_out";

export type JobType =
  | "data_sync"
  | "python_backtest"
  | "python_parameter_scan"
  | "python_vectorized_scan"
  | "python_strategy_validation"
  | "qlib_workflow";

export type JobStepRead = {
  id: string;
  name: string;
  sequence: number;
  status: JobStatus;
  progress: number;
  attempt: number;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string;
};

export type JobRunRead = {
  id: string;
  job_type: JobType;
  queue: string;
  status: JobStatus;
  progress: number;
  current_step: string | null;
  attempt: number;
  max_attempts: number;
  error_code: string | null;
  error_message: string | null;
  domain_run_id: string | null;
  result: Record<string, unknown> | null;
  queued_at: string;
  started_at: string | null;
  heartbeat_at: string | null;
  finished_at: string | null;
  cancel_requested_at: string | null;
  created_at: string;
  updated_at: string;
  steps: JobStepRead[];
};
