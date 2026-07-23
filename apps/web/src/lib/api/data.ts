import type {
  AshareBootstrapRunRead,
  AshareBootstrapRunRequest,
  AshareBootstrapStatusRead,
  DataDimensionCatalogRead,
  DataDimensionSourceSelectionUpdate,
  DataItemRecordListRead,
  DataJobRead,
  DataJobRunRequest,
  DataJobWorkbenchRead,
  DataOverviewRead,
  DataProviderCatalogRead,
  DataProviderConfigUpdate,
  DataProviderHealthRead,
  DataProviderWithHealthRead,
  DataQualityIssueRead,
  DataSourceSelectionBulkRead,
  DataWorkspaceOverviewRead,
  EtfHoldingSnapshotImportRequest,
  EtfHoldingSnapshotRead,
  GicsClassificationImportRead,
  GicsClassificationImportRequest,
} from "@/types/datahub";

import { getJson, postJson, putJson } from "./core";

export function fetchDataProviders(
  accessToken: string | null | undefined,
  filters?: { enabled?: boolean },
): Promise<DataProviderWithHealthRead[]> {
  const params = new URLSearchParams();
  if (filters?.enabled !== undefined) {
    params.set("enabled", String(filters.enabled));
  }
  const query = params.toString();
  return getJson<DataProviderWithHealthRead[]>(
    `/api/v1/data/providers${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchDataProviderCatalog(
  accessToken: string | null | undefined,
): Promise<DataProviderCatalogRead> {
  return getJson<DataProviderCatalogRead>("/api/v1/data/provider-catalog", accessToken);
}

export function fetchDataOverview(
  accessToken: string | null | undefined,
): Promise<DataOverviewRead> {
  return getJson<DataOverviewRead>("/api/v1/data/overview", accessToken);
}

export function fetchDataWorkspaceOverview(
  accessToken: string | null | undefined,
  workspace: "items" | "sources" | "runs",
): Promise<DataWorkspaceOverviewRead> {
  const params = new URLSearchParams({ workspace });
  return getJson<DataWorkspaceOverviewRead>(
    `/api/v1/data/workspace-overview?${params.toString()}`,
    accessToken,
  );
}

export function fetchDataDimensions(
  accessToken: string | null | undefined,
  filters?: {
    q?: string;
    category?: string;
    statusFilter?: string;
    importance?: string;
    qualityStatus?: string;
    issueType?: string;
  },
): Promise<DataDimensionCatalogRead> {
  const params = new URLSearchParams();
  if (filters?.q) {
    params.set("q", filters.q);
  }
  if (filters?.category) {
    params.set("category", filters.category);
  }
  if (filters?.statusFilter) {
    params.set("status_filter", filters.statusFilter);
  }
  if (filters?.importance) {
    params.set("importance", filters.importance);
  }
  if (filters?.qualityStatus) {
    params.set("quality_status", filters.qualityStatus);
  }
  if (filters?.issueType) {
    params.set("issue_type", filters.issueType);
  }
  const query = params.toString();
  return getJson<DataDimensionCatalogRead>(
    `/api/v1/data/dimensions${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function saveDataProviderConfig(
  accessToken: string,
  code: string,
  payload: DataProviderConfigUpdate,
): Promise<DataProviderWithHealthRead> {
  return putJson<DataProviderWithHealthRead, DataProviderConfigUpdate>(
    `/api/v1/data/providers/${code}/config`,
    payload,
    accessToken,
  );
}

export function testDataProviderConnection(
  accessToken: string,
  code: string,
): Promise<DataProviderHealthRead> {
  return postJson<DataProviderHealthRead, Record<string, never>>(
    `/api/v1/data/providers/${code}/health-check`,
    {},
    accessToken,
  );
}

export function testAllDataProviderConnections(
  accessToken: string,
): Promise<DataProviderHealthRead[]> {
  return postJson<DataProviderHealthRead[], Record<string, never>>(
    "/api/v1/data/providers/health-checks",
    {},
    accessToken,
  );
}

export function fetchGicsClassificationImports(
  accessToken: string,
  limit = 20,
): Promise<GicsClassificationImportRead[]> {
  const params = new URLSearchParams({ limit: String(limit) });
  return getJson<GicsClassificationImportRead[]>(
    `/api/v1/data/gics/imports?${params.toString()}`,
    accessToken,
  );
}

export function importGicsClassifications(
  accessToken: string,
  payload: GicsClassificationImportRequest,
): Promise<GicsClassificationImportRead> {
  return postJson<GicsClassificationImportRead, GicsClassificationImportRequest>(
    "/api/v1/data/gics/imports",
    payload,
    accessToken,
  );
}

export function fetchEtfHoldingSnapshots(
  accessToken: string,
  limit = 20,
): Promise<EtfHoldingSnapshotRead[]> {
  const params = new URLSearchParams({ limit: String(limit) });
  return getJson<EtfHoldingSnapshotRead[]>(
    `/api/v1/data/etf-holdings/snapshots?${params.toString()}`,
    accessToken,
  );
}

export function importEtfHoldingSnapshot(
  accessToken: string,
  payload: EtfHoldingSnapshotImportRequest,
): Promise<EtfHoldingSnapshotRead> {
  return postJson<EtfHoldingSnapshotRead, EtfHoldingSnapshotImportRequest>(
    "/api/v1/data/etf-holdings/snapshots",
    payload,
    accessToken,
  );
}

export function saveDataDimensionSourceSelections(
  accessToken: string,
  dimensionCode: string,
  payload: DataDimensionSourceSelectionUpdate,
): Promise<DataSourceSelectionBulkRead> {
  return putJson<DataSourceSelectionBulkRead, DataDimensionSourceSelectionUpdate>(
    `/api/v1/data/dimensions/${encodeURIComponent(dimensionCode)}/source-selections`,
    payload,
    accessToken,
  );
}

export function fetchDataJobs(
  accessToken: string | null | undefined,
  filters?: {
    providerCode?: string;
    dataset?: string;
    statusFilter?: string;
    limit?: number;
  },
): Promise<DataJobRead[]> {
  const params = new URLSearchParams();
  if (filters?.providerCode) {
    params.set("provider_code", filters.providerCode);
  }
  if (filters?.dataset) {
    params.set("dataset", filters.dataset);
  }
  if (filters?.statusFilter) {
    params.set("status_filter", filters.statusFilter);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  const query = params.toString();
  return getJson<DataJobRead[]>(`/api/v1/data/jobs${query ? `?${query}` : ""}`, accessToken);
}

export function fetchDataJobWorkbench(
  accessToken: string | null | undefined,
  filters?: {
    providerCode?: string;
    dataset?: string;
    statusFilter?: string;
    jobType?: string;
    search?: string;
    limit?: number;
    offset?: number;
  },
): Promise<DataJobWorkbenchRead> {
  const params = new URLSearchParams();
  if (filters?.providerCode) {
    params.set("provider_code", filters.providerCode);
  }
  if (filters?.dataset) {
    params.set("dataset", filters.dataset);
  }
  if (filters?.statusFilter) {
    params.set("status_filter", filters.statusFilter);
  }
  if (filters?.jobType) {
    params.set("job_type", filters.jobType);
  }
  if (filters?.search) {
    params.set("search", filters.search);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset != null) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<DataJobWorkbenchRead>(
    `/api/v1/data/jobs/workbench${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchDataItemRecords(
  accessToken: string | null | undefined,
  dataItemCode: string,
  filters?: {
    providerCode?: string;
    key?: Record<string, string>;
    limit?: number;
    offset?: number;
  },
): Promise<DataItemRecordListRead> {
  const params = new URLSearchParams();
  if (filters?.providerCode) {
    params.set("provider_code", filters.providerCode);
  }
  if (filters?.key) {
    for (const [field, value] of Object.entries(filters.key)) {
      params.append("key", `${field}=${value}`);
    }
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset != null) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<DataItemRecordListRead>(
    `/api/v1/data/items/${encodeURIComponent(dataItemCode)}/records${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function runDataJob(
  accessToken: string,
  payload: DataJobRunRequest,
): Promise<DataJobRead> {
  return postJson<DataJobRead, DataJobRunRequest>("/api/v1/data/jobs/run", payload, accessToken);
}

export function fetchAshareBootstrapStatus(
  accessToken: string,
): Promise<AshareBootstrapStatusRead> {
  return getJson<AshareBootstrapStatusRead>("/api/v1/data/bootstrap/ashare", accessToken);
}

export function runAshareBootstrap(
  accessToken: string,
  payload: AshareBootstrapRunRequest,
): Promise<AshareBootstrapRunRead> {
  return postJson<AshareBootstrapRunRead, AshareBootstrapRunRequest>(
    "/api/v1/data/bootstrap/ashare/run",
    payload,
    accessToken,
  );
}

export function fetchDataQualityIssues(
  accessToken: string | null | undefined,
  filters?: {
    statusFilter?: string;
    severity?: string;
    dataset?: string;
    symbol?: string;
    limit?: number;
  },
): Promise<DataQualityIssueRead[]> {
  const params = new URLSearchParams();
  if (filters?.statusFilter) {
    params.set("status_filter", filters.statusFilter);
  }
  if (filters?.severity) {
    params.set("severity", filters.severity);
  }
  if (filters?.dataset) {
    params.set("dataset", filters.dataset);
  }
  if (filters?.symbol) {
    params.set("symbol", filters.symbol);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  const query = params.toString();
  return getJson<DataQualityIssueRead[]>(
    `/api/v1/data/quality/issues${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function resolveDataQualityIssue(
  accessToken: string,
  issueId: string,
): Promise<DataQualityIssueRead> {
  return postJson<DataQualityIssueRead, Record<string, never>>(
    `/api/v1/data/quality/issues/${encodeURIComponent(issueId)}/resolve`,
    {},
    accessToken,
  );
}
