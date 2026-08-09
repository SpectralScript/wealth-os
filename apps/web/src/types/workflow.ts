export type WorkflowId =
  | "WA-WF-01"
  | "WA-WF-02"
  | "WA-WF-03"
  | "WA-WF-04"
  | "WA-WF-05"
  | "WA-WF-06"
  | "WA-WF-07"
  | "WA-WF-08"
  | "WA-WF-09"
  | "WA-WF-10"
  | "WA-WF-11";

export type WorkflowRunStatus =
  | "OPEN"
  | "IN_REVIEW"
  | "WAITING_HUMAN"
  | "BLOCKED"
  | "COMPLETED"
  | "CANCELLED";

export type WorkflowTaskStatus =
  | "PENDING"
  | "IN_PROGRESS"
  | "WAITING_HUMAN"
  | "BLOCKED"
  | "COMPLETED"
  | "CANCELLED";

export type ExecutionMode = "AUTOMATED" | "HUMAN_IN_LOOP" | "MANUAL";
export type ObjectStatus =
  | "DRAFT"
  | "CANDIDATE"
  | "VALIDATED"
  | "APPROVED"
  | "REJECTED"
  | "SUPERSEDED";
export type ResultWriteStatus = "NOT_STARTED" | "WRITTEN" | "VERIFIED" | "FAILED";

export type WorkflowCatalogStepRead = {
  sequence: number;
  title: string;
  description: string;
  execution_mode: ExecutionMode;
  planned_actor: string;
};

export type WorkflowCatalogItemRead = {
  workflow_id: WorkflowId;
  name: string;
  purpose: string;
  default_result_location: string;
  steps: WorkflowCatalogStepRead[];
};

export type WorkflowRunCreate = {
  workflow_id: WorkflowId;
  object_type: string;
  object_title: string;
  object_status: ObjectStatus;
  execution_mode: ExecutionMode;
  trigger_reason: string;
  expected_outcome: string;
  allowed_scope: string;
  completion_criteria: string;
  as_of: string;
  source_ids: string[];
  input_versions: Record<string, string>;
  unknowns: string[];
  result_location?: string;
  next_action: string;
};

export type WorkflowTaskRead = WorkflowCatalogStepRead & {
  id: string;
  actual_actor: string | null;
  status: WorkflowTaskStatus;
  completion_evidence: string | null;
  output_refs: string[];
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
};

export type WorkflowApprovalRead = {
  id: string;
  task_id: string | null;
  question: string;
  requested_by: string;
  approver_user_id: string | null;
  decision: "PENDING" | "APPROVED" | "REJECTED" | "REVISION_REQUIRED";
  decision_note: string | null;
  conditions: string[];
  expires_at: string | null;
  decided_at: string | null;
  created_at: string;
};

export type WorkflowAuditEventRead = {
  id: string;
  task_id: string | null;
  actor_type: string;
  actor_id: string;
  action: string;
  message: string;
  details: Record<string, unknown>;
  occurred_at: string;
};

export type WorkflowRunListItemRead = {
  id: string;
  run_number: string;
  workflow_id: WorkflowId;
  workflow_name: string;
  object_type: string;
  object_id: string | null;
  object_title: string;
  object_status: ObjectStatus;
  status: WorkflowRunStatus;
  execution_mode: ExecutionMode;
  as_of: string;
  result_location: string;
  result_write_status: ResultWriteStatus;
  next_action: string;
  review_at: string | null;
  created_at: string;
  updated_at: string;
};

export type WorkflowRunRead = WorkflowRunListItemRead & {
  trigger_reason: string;
  expected_outcome: string;
  allowed_scope: string;
  completion_criteria: string;
  source_ids: string[];
  input_versions: Record<string, string>;
  unknowns: string[];
  result_object_id: string | null;
  result_object_version: string | null;
  result_object_status: ObjectStatus | null;
  result_read_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  tasks: WorkflowTaskRead[];
  approvals: WorkflowApprovalRead[];
  audit_events: WorkflowAuditEventRead[];
};

export type WorkflowRunSummaryRead = {
  total: number;
  open: number;
  in_review: number;
  waiting_human: number;
  blocked: number;
  completed_today: number;
};
