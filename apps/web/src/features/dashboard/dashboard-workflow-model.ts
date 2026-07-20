export type DashboardWorkflowIconKey =
  | "data"
  | "ledger"
  | "research"
  | "risk"
  | "execution"
  | "review";

export type DashboardWorkflowStatus = "completed" | "action" | "waiting" | "blocked";

export type DashboardWorkflowActionType = "link" | "portfolio-setup";

export type DashboardWorkflowStep = {
  key: string;
  title: string;
  description: string;
  evidence: string;
  href: string;
  iconKey: DashboardWorkflowIconKey;
  status: DashboardWorkflowStatus;
  statusLabel: string;
  actionLabel?: string;
  actionType: DashboardWorkflowActionType;
  isCurrent: boolean;
};

export type DashboardWorkflow = {
  completedCount: number;
  totalCount: number;
  currentStep: DashboardWorkflowStep | null;
  steps: DashboardWorkflowStep[];
};
