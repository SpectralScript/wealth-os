import {
  ApiClientError,
  authHeaders,
  createRequestId,
  getApiBaseUrl,
} from "@/lib/api/core";
import type {
  AcceptedDataRunRead,
  AssetCheckResultPageRead,
  AssetReleaseCreate,
  AssetReleasePageRead,
  AutomationPolicyCreate,
  AutomationPolicyPageRead,
  AutomationPolicyRead,
  AutomationPolicyTrigger,
  AutomationPolicyUpdate,
  CachedStandardDataQueryCreate,
  CachedStandardDataRead,
  DataAssetDetailRead,
  DataAssetPageRead,
  DataContractPageRead,
  DataQueryCreate,
  DataQueryRead,
  DataRunCancel,
  DataRunCreate,
  DataRunDetailRead,
  DataRunPageRead,
  DataRunRetry,
  DataSourceCatalogRead,
  DataSourceCreate,
  DataSourcePageRead,
  DataSourceStreamCatalogRead,
  DataSourceUpdate,
  DatasetSnapshotPageRead,
  DatasetSnapshotRead,
  FitnessEvaluationCreate,
  FitnessEvaluationRead,
  LineageGraphRead,
  LiveStandardDataQueryCreate,
  LiveStandardDataRead,
  MaterializationDefinitionPageRead,
  PublishedAssetReleaseRead,
  QualityIssueDisposition,
  QualityIssuePageRead,
  QualityIssueRead,
  SourceConnectorApiCatalogRead,
  SourceConnectorRead,
  SourceConnectionTestCreate,
  SourceConnectionTestRead,
  SourceHealthCheckBatchRead,
  SourceHealthCheckCreate,
  StandardDataCacheDeleteRead,
  StandardDataCacheOverviewRead,
  StandardDataItemPageRead,
  StandardDataItemRead,
} from "@/types/data-platform";

const DATA_PLATFORM_API_PREFIX = "/api/v1/data";

type QueryValue = boolean | number | string | null | undefined;
type QueryParams = Record<string, QueryValue>;

type RequestOptions = {
  body?: unknown;
  headers?: Record<string, string>;
  method?: "DELETE" | "GET" | "PATCH" | "POST";
  query?: QueryParams;
  signal?: AbortSignal;
};

type PageQuery = {
  cursor?: string | null;
  limit?: number;
};

export type AssetListQuery = PageQuery & {
  assetKind?: string | null;
  domain?: string | null;
  lifecycleStatus?: string | null;
  search?: string | null;
};

export type SourceListQuery = PageQuery & {
  connectorCode?: string | null;
  environment?: string | null;
  healthStatus?: string | null;
  search?: string | null;
};

export type AutomationListQuery = PageQuery & {
  assetKey?: string | null;
  lifecycleStatus?: string | null;
  search?: string | null;
  triggerType?: string | null;
};

export type RunListQuery = PageQuery & {
  assetKey?: string | null;
  runStatus?: string | null;
  triggerOrigin?: string | null;
};

export type QualityIssueListQuery = PageQuery & {
  assetKey?: string | null;
  issueStatus?: string | null;
  owner?: string | null;
};

export type SnapshotListQuery = PageQuery & {
  assetKey?: string | null;
  degraded?: boolean | null;
};

export type ReleaseListQuery = PageQuery & {
  assetKey?: string | null;
  channel?: string | null;
};

const dataPlatformErrorMessages: Record<string, string> = {
  access_conflict: "访问证据发生冲突，请刷新固定版本后重试。",
  fitness_blocked: "当前 Snapshot 不满足所选用途的适用性门禁。",
  internal_error: "数据平台暂时无法完成操作，请稍后重试。",
  invalid_cursor: "分页位置已经失效，请从第一页重新查询。",
  invalid_request: "请求不符合数据平台契约，请检查输入。",
  permission_denied: "当前账号没有执行此操作的权限。",
  release_conflict: "版本已被其他操作更新，请刷新后重新确认。",
  resource_not_found: "目标数据资源不存在或已不可见。",
  service_unavailable: "数据平台运行时尚不可用，请稍后重试。",
  source_control_unavailable: "来源控制面暂时不可用，请检查运行环境。",
  source_unavailable: "数据运行依赖的来源或执行器暂时不可用。",
};

export class DataPlatformApiError extends ApiClientError {
  constructor({
    category = "request",
    code,
    diagnostics = {},
    message,
    requestId = null,
    retryable,
    status,
    suggestion = "请检查输入和数据平台运行状态后重试。",
    title = "数据平台请求未完成",
  }: {
    category?: string;
    code: string;
    diagnostics?: Record<string, unknown>;
    message: string;
    requestId?: string | null;
    retryable?: boolean;
    status: number;
    suggestion?: string;
    title?: string;
  }) {
    super(
      {
        category,
        code,
        diagnostics,
        message,
        request_id: requestId,
        retryable: retryable ?? status >= 500,
        suggestion,
        title,
      },
      status,
      dataPlatformErrorMessages[code] ?? message,
    );
    this.name = "DataPlatformApiError";
  }

  static async fromResponse(response: Response) {
    const common = await ApiClientError.fromResponse(response);
    return new DataPlatformApiError({
      category: common.category,
      code: common.code,
      diagnostics: common.diagnostics,
      message: common.serverMessage,
      requestId: common.requestId,
      retryable: common.retryable,
      status: response.status,
      suggestion: common.suggestion,
      title: common.title,
    });
  }
}

export class DataPlatformClient {
  constructor(private readonly accessToken: string) {}

  listAssets(query: AssetListQuery = {}, signal?: AbortSignal) {
    return this.request<DataAssetPageRead>("/assets", {
      query: {
        asset_kind: query.assetKind,
        cursor: query.cursor,
        domain: query.domain,
        lifecycle_status: query.lifecycleStatus,
        limit: query.limit,
        search: query.search,
      },
      signal,
    });
  }

  listStandardData(search?: string, signal?: AbortSignal) {
    return this.request<StandardDataItemPageRead>("/standard-items", {
      query: { search },
      signal,
    });
  }

  getStandardDataItem(itemCode: string, signal?: AbortSignal) {
    return this.request<StandardDataItemRead>(
      `/standard-items/${encodeURIComponent(itemCode)}`,
      { signal },
    );
  }

  readStandardData(
    itemCode: string,
    payload: CachedStandardDataQueryCreate,
    signal?: AbortSignal,
  ) {
    return this.request<CachedStandardDataRead>(
      `/standard-items/${encodeURIComponent(itemCode)}/read`,
      { body: payload, method: "POST", signal },
    );
  }

  listStandardDataCache(
    itemCode: string,
    status: "all" | "expired" | "fresh" = "all",
    signal?: AbortSignal,
  ) {
    return this.request<StandardDataCacheOverviewRead>(
      `/standard-items/${encodeURIComponent(itemCode)}/cache`,
      { query: { status }, signal },
    );
  }

  refreshStandardDataCache(itemCode: string, cacheId: string, signal?: AbortSignal) {
    return this.request<CachedStandardDataRead>(
      `/standard-items/${encodeURIComponent(itemCode)}/cache/${encodeURIComponent(cacheId)}/refresh`,
      { method: "POST", signal },
    );
  }

  deleteExpiredStandardDataCache(itemCode: string, signal?: AbortSignal) {
    return this.request<StandardDataCacheDeleteRead>(
      `/standard-items/${encodeURIComponent(itemCode)}/cache/expired`,
      { method: "DELETE", signal },
    );
  }

  deleteStandardDataCache(itemCode: string, cacheId: string, signal?: AbortSignal) {
    return this.request<StandardDataCacheDeleteRead>(
      `/standard-items/${encodeURIComponent(itemCode)}/cache/${encodeURIComponent(cacheId)}`,
      { method: "DELETE", signal },
    );
  }

  queryLiveStandardData(
    itemCode: string,
    payload: LiveStandardDataQueryCreate,
    signal?: AbortSignal,
  ) {
    return this.request<LiveStandardDataRead>(
      `/standard-items/${encodeURIComponent(itemCode)}/live`,
      { body: payload, method: "POST", signal },
    );
  }

  getAsset(assetKey: string, signal?: AbortSignal) {
    return this.request<DataAssetDetailRead>(`/assets/${encodeURIComponent(assetKey)}`, {
      signal,
    });
  }

  listAssetContracts(
    assetKey: string,
    query: PageQuery & { lifecycleStatus?: string | null } = {},
    signal?: AbortSignal,
  ) {
    return this.request<DataContractPageRead>(
      `/assets/${encodeURIComponent(assetKey)}/contracts`,
      {
        query: {
          cursor: query.cursor,
          lifecycle_status: query.lifecycleStatus,
          limit: query.limit,
        },
        signal,
      },
    );
  }

  listAssetMaterializationDefinitions(
    assetKey: string,
    query: PageQuery & { lifecycleStatus?: string | null } = {},
    signal?: AbortSignal,
  ) {
    return this.request<MaterializationDefinitionPageRead>(
      `/assets/${encodeURIComponent(assetKey)}/materialization-definitions`,
      {
        query: {
          cursor: query.cursor,
          lifecycle_status: query.lifecycleStatus,
          limit: query.limit,
        },
        signal,
      },
    );
  }

  listSourceConnectors(signal?: AbortSignal) {
    return this.request<SourceConnectorRead[]>("/source-connectors", { signal });
  }

  getSourceConnectorApis(
    connectorCode: string,
    connectorRevision: number,
    signal?: AbortSignal,
  ) {
    return this.request<SourceConnectorApiCatalogRead>(
      `/source-connectors/${encodeURIComponent(connectorCode)}/revisions/${connectorRevision}/apis`,
      { signal },
    );
  }

  listSources(query: SourceListQuery = {}, signal?: AbortSignal) {
    return this.request<DataSourcePageRead>("/sources", {
      query: {
        connector_code: query.connectorCode,
        cursor: query.cursor,
        environment: query.environment,
        health_status: query.healthStatus,
        limit: query.limit,
        search: query.search,
      },
      signal,
    });
  }

  createSource(payload: DataSourceCreate, signal?: AbortSignal) {
    return this.request<DataSourceCatalogRead>("/sources", {
      body: payload,
      method: "POST",
      signal,
    });
  }

  testSourceConnection(payload: SourceConnectionTestCreate, signal?: AbortSignal) {
    return this.request<SourceConnectionTestRead>("/source-connections/test", {
      body: payload,
      method: "POST",
      signal,
    });
  }

  getSource(sourceId: string, signal?: AbortSignal) {
    return this.request<DataSourceCatalogRead>(`/sources/${encodeURIComponent(sourceId)}`, {
      signal,
    });
  }

  updateSource(sourceId: string, payload: DataSourceUpdate, signal?: AbortSignal) {
    return this.request<DataSourceCatalogRead>(`/sources/${encodeURIComponent(sourceId)}`, {
      body: payload,
      method: "PATCH",
      signal,
    });
  }

  deleteSource(sourceId: string, expectedLockVersion: number, signal?: AbortSignal) {
    return this.request<void>(`/sources/${encodeURIComponent(sourceId)}`, {
      method: "DELETE",
      query: { expected_lock_version: expectedLockVersion },
      signal,
    });
  }

  listSourceStreams(sourceId: string, signal?: AbortSignal) {
    return this.request<DataSourceStreamCatalogRead[]>(
      `/sources/${encodeURIComponent(sourceId)}/streams`,
      { signal },
    );
  }

  runSourceHealthCheck(
    sourceId: string,
    payload: SourceHealthCheckCreate,
    signal?: AbortSignal,
  ) {
    return this.request<SourceHealthCheckBatchRead>(
      `/sources/${encodeURIComponent(sourceId)}/health-check`,
      { body: payload, method: "POST", signal },
    );
  }

  listAutomations(query: AutomationListQuery = {}, signal?: AbortSignal) {
    return this.request<AutomationPolicyPageRead>("/automations", {
      query: {
        asset_key: query.assetKey,
        cursor: query.cursor,
        lifecycle_status: query.lifecycleStatus,
        limit: query.limit,
        search: query.search,
        trigger_type: query.triggerType,
      },
      signal,
    });
  }

  createAutomation(payload: AutomationPolicyCreate, signal?: AbortSignal) {
    return this.request<AutomationPolicyRead>("/automations", {
      body: payload,
      method: "POST",
      signal,
    });
  }

  getAutomation(policyKey: string, signal?: AbortSignal) {
    return this.request<AutomationPolicyRead>(
      `/automations/${encodeURIComponent(policyKey)}`,
      { signal },
    );
  }

  updateAutomation(
    policyKey: string,
    payload: AutomationPolicyUpdate,
    signal?: AbortSignal,
  ) {
    return this.request<AutomationPolicyRead>(
      `/automations/${encodeURIComponent(policyKey)}`,
      { body: payload, method: "PATCH", signal },
    );
  }

  triggerAutomation(
    policyKey: string,
    payload: AutomationPolicyTrigger,
    signal?: AbortSignal,
  ) {
    return this.request<AcceptedDataRunRead>(
      `/automations/${encodeURIComponent(policyKey)}/runs`,
      {
        body: payload,
        headers: { "Idempotency-Key": createRequestId() },
        method: "POST",
        signal,
      },
    );
  }

  listRuns(query: RunListQuery = {}, signal?: AbortSignal) {
    return this.request<DataRunPageRead>("/runs", {
      query: {
        asset_key: query.assetKey,
        cursor: query.cursor,
        limit: query.limit,
        run_status: query.runStatus,
        trigger_origin: query.triggerOrigin,
      },
      signal,
    });
  }

  getRun(runId: string, signal?: AbortSignal) {
    return this.request<DataRunDetailRead>(`/runs/${encodeURIComponent(runId)}`, {
      signal,
    });
  }

  createRun(assetKey: string, payload: DataRunCreate, signal?: AbortSignal) {
    return this.request<AcceptedDataRunRead>(
      `/assets/${encodeURIComponent(assetKey)}/runs`,
      {
        body: payload,
        headers: { "Idempotency-Key": createRequestId() },
        method: "POST",
        signal,
      },
    );
  }

  cancelRun(runId: string, payload: DataRunCancel, signal?: AbortSignal) {
    return this.request<DataRunDetailRead>(`/runs/${encodeURIComponent(runId)}/cancel`, {
      body: payload,
      method: "POST",
      signal,
    });
  }

  retryRun(runId: string, payload: DataRunRetry, signal?: AbortSignal) {
    return this.request<AcceptedDataRunRead>(`/runs/${encodeURIComponent(runId)}/retry`, {
      body: payload,
      headers: { "Idempotency-Key": createRequestId() },
      method: "POST",
      signal,
    });
  }

  listAssetCheckResults(
    assetKey: string,
    query: PageQuery & {
      checkStatus?: string | null;
      runId?: string | null;
      severity?: string | null;
    } = {},
    signal?: AbortSignal,
  ) {
    return this.request<AssetCheckResultPageRead>(
      `/assets/${encodeURIComponent(assetKey)}/check-results`,
      {
        query: {
          check_status: query.checkStatus,
          cursor: query.cursor,
          limit: query.limit,
          run_id: query.runId,
          severity: query.severity,
        },
        signal,
      },
    );
  }

  listQualityIssues(query: QualityIssueListQuery = {}, signal?: AbortSignal) {
    return this.request<QualityIssuePageRead>("/quality-issues", {
      query: {
        asset_key: query.assetKey,
        cursor: query.cursor,
        issue_status: query.issueStatus,
        limit: query.limit,
        owner: query.owner,
      },
      signal,
    });
  }

  getQualityIssue(issueId: string, signal?: AbortSignal) {
    return this.request<QualityIssueRead>(
      `/quality-issues/${encodeURIComponent(issueId)}`,
      { signal },
    );
  }

  disposeQualityIssue(
    issueId: string,
    payload: QualityIssueDisposition,
    signal?: AbortSignal,
  ) {
    return this.request<QualityIssueRead>(
      `/quality-issues/${encodeURIComponent(issueId)}/dispositions`,
      { body: payload, method: "POST", signal },
    );
  }

  listSnapshots(query: SnapshotListQuery = {}, signal?: AbortSignal) {
    return this.request<DatasetSnapshotPageRead>("/snapshots", {
      query: {
        asset_key: query.assetKey,
        cursor: query.cursor,
        degraded: query.degraded,
        limit: query.limit,
      },
      signal,
    });
  }

  getSnapshot(snapshotId: string, signal?: AbortSignal) {
    return this.request<DatasetSnapshotRead>(
      `/snapshots/${encodeURIComponent(snapshotId)}`,
      { signal },
    );
  }

  evaluateFitness(
    assetKey: string,
    payload: FitnessEvaluationCreate,
    signal?: AbortSignal,
  ) {
    return this.request<FitnessEvaluationRead>(
      `/assets/${encodeURIComponent(assetKey)}/fitness-evaluations`,
      { body: payload, method: "POST", signal },
    );
  }

  listReleases(query: ReleaseListQuery = {}, signal?: AbortSignal) {
    return this.request<AssetReleasePageRead>("/releases", {
      query: {
        asset_key: query.assetKey,
        channel: query.channel,
        cursor: query.cursor,
        limit: query.limit,
      },
      signal,
    });
  }

  publishRelease(
    snapshotId: string,
    payload: AssetReleaseCreate,
    signal?: AbortSignal,
  ) {
    return this.request<PublishedAssetReleaseRead>(
      `/snapshots/${encodeURIComponent(snapshotId)}/releases`,
      { body: payload, method: "POST", signal },
    );
  }

  query(payload: DataQueryCreate, signal?: AbortSignal) {
    return this.request<DataQueryRead>("/query", {
      body: payload,
      method: "POST",
      signal,
    });
  }

  getLineage(
    {
      includeConsumers = false,
      maxNodes = 200,
      snapshotId,
    }: {
      includeConsumers?: boolean;
      maxNodes?: number;
      snapshotId: string;
    },
    signal?: AbortSignal,
  ) {
    return this.request<LineageGraphRead>("/lineage", {
      query: {
        include_consumers: includeConsumers,
        max_nodes: maxNodes,
        snapshot_id: snapshotId,
      },
      signal,
    });
  }

  private async request<TResponse>(
    path: string,
    { body, headers, method = "GET", query, signal }: RequestOptions = {},
  ): Promise<TResponse> {
    const queryString = buildQueryString(query);
    const response = await fetch(
      `${getApiBaseUrl()}${DATA_PLATFORM_API_PREFIX}${path}${queryString}`,
      {
        body: body === undefined ? undefined : JSON.stringify(body),
        cache: "no-store",
        headers: {
          ...authHeaders(this.accessToken),
          ...(body === undefined ? {} : { "Content-Type": "application/json" }),
          ...headers,
        },
        method,
        signal,
      },
    );
    if (!response.ok) {
      throw await DataPlatformApiError.fromResponse(response);
    }
    if (response.status === 204) {
      return undefined as TResponse;
    }
    return response.json() as Promise<TResponse>;
  }
}

export function createDataPlatformClient(accessToken: string) {
  return new DataPlatformClient(accessToken);
}

function buildQueryString(query: QueryParams | undefined) {
  if (!query) {
    return "";
  }
  const params = new URLSearchParams();
  Object.entries(query).forEach(([key, value]) => {
    if (value !== null && value !== undefined && value !== "") {
      params.set(key, String(value));
    }
  });
  const encoded = params.toString();
  return encoded ? `?${encoded}` : "";
}
