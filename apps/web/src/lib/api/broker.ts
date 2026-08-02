import type {
  BrokerCredentialRead,
  BrokerCredentialRewrapRead,
  BrokerCredentialWrite,
  BrokerLiveAdmissionCreate,
  BrokerLiveAdmissionRead,
  BrokerShadowObservationRead,
  BrokerShadowReadinessRead,
  ReconciliationIssueRead,
  ReconciliationIssueResolve,
} from "@/types/broker";

import { ApiClientError, getApiBaseUrl, getJson, patchJson, postJson } from "./core";

export function fetchBrokerCredentials(
  accessToken: string,
  connectionId: string,
): Promise<BrokerCredentialRead[]> {
  return getJson<BrokerCredentialRead[]>(
    `/api/v1/brokers/connections/${encodeURIComponent(connectionId)}/credentials`,
    accessToken,
  );
}

export function saveBrokerCredential(
  accessToken: string,
  connectionId: string,
  payload: BrokerCredentialWrite,
): Promise<BrokerCredentialRead> {
  return postJson<BrokerCredentialRead, BrokerCredentialWrite>(
    `/api/v1/brokers/connections/${encodeURIComponent(connectionId)}/credentials`,
    payload,
    accessToken,
  );
}

export function rewrapBrokerCredentials(
  accessToken: string,
  connectionId: string,
): Promise<BrokerCredentialRewrapRead> {
  return postJson<BrokerCredentialRewrapRead, Record<string, never>>(
    `/api/v1/brokers/connections/${encodeURIComponent(connectionId)}/credentials/rewrap`,
    {},
    accessToken,
  );
}

export async function revokeBrokerCredential(
  accessToken: string,
  connectionId: string,
  credentialId: string,
): Promise<BrokerCredentialRead> {
  const response = await fetch(
    `${getApiBaseUrl()}/api/v1/brokers/connections/${encodeURIComponent(
      connectionId,
    )}/credentials/${encodeURIComponent(credentialId)}`,
    {
      method: "DELETE",
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    },
  );
  if (!response.ok) {
    throw await ApiClientError.fromResponse(response);
  }
  return response.json() as Promise<BrokerCredentialRead>;
}

export function fetchBrokerShadowObservations(
  accessToken: string,
  bindingId: string,
  limit = 100,
): Promise<BrokerShadowObservationRead[]> {
  return getJson<BrokerShadowObservationRead[]>(
    `/api/v1/brokers/account-bindings/${encodeURIComponent(
      bindingId,
    )}/shadow-observations?limit=${limit}`,
    accessToken,
  );
}

export function fetchBrokerShadowReadiness(
  accessToken: string,
  bindingId: string,
  market: "CN" | "HK" | "US",
): Promise<BrokerShadowReadinessRead> {
  return getJson<BrokerShadowReadinessRead>(
    `/api/v1/brokers/account-bindings/${encodeURIComponent(
      bindingId,
    )}/shadow-readiness?market=${market}&minimum_shadow_days=20`,
    accessToken,
  );
}

export function fetchBrokerLiveAdmissions(
  accessToken: string,
): Promise<BrokerLiveAdmissionRead[]> {
  return getJson<BrokerLiveAdmissionRead[]>("/api/v1/brokers/live-admissions", accessToken);
}

export function approveBrokerLiveAdmission(
  accessToken: string,
  payload: BrokerLiveAdmissionCreate,
): Promise<BrokerLiveAdmissionRead> {
  return postJson<BrokerLiveAdmissionRead, BrokerLiveAdmissionCreate>(
    "/api/v1/brokers/live-admissions",
    payload,
    accessToken,
  );
}

export function revokeBrokerLiveAdmission(
  accessToken: string,
  admissionId: string,
  reason: string,
): Promise<BrokerLiveAdmissionRead> {
  return postJson<BrokerLiveAdmissionRead, { reason: string }>(
    `/api/v1/brokers/live-admissions/${encodeURIComponent(admissionId)}/revoke`,
    { reason },
    accessToken,
  );
}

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
