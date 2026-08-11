import type {
  ReconciliationIssueRead,
  ReconciliationIssueResolve,
} from "@/types/broker";

import { patchJson } from "./core";

export function resolveReconciliationIssue(
  accessToken: string,
  issueId: string,
  payload: ReconciliationIssueResolve,
): Promise<ReconciliationIssueRead> {
  return patchJson<ReconciliationIssueRead, ReconciliationIssueResolve>(
    `/api/v1/brokers/reconciliation-issues/${encodeURIComponent(issueId)}`,
    payload,
    accessToken,
  );
}
