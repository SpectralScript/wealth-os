import {
  ApiClientError,
  authHeaders,
  getApiBaseUrl,
} from "@/lib/api/core";
import type {
  DataSourceCatalogRead,
  DataSourceConfiguration,
  DataSourceEnabledUpdate,
  DataSourcePageRead,
  SourceConnectorApiCatalogRead,
  SourceConnectorRead,
  SourceConnectionTestCreate,
  SourceConnectionTestRead,
  SourceHealthCheckBatchRead,
  SourceHealthCheckCreate,
  StandardDataItemPageRead,
  StandardDataItemRead,
  FixedDataPageRead,
  FixedDataVersionRead,
  FixedDataPreviewCreate,
  FixedDataPreviewRead,
  InputConfigurationCreate,
  InputConfigurationRead,
  InputConfigurationOptionsRead,
  InputConfigurationPageRead,
  InputInspectionRead,
  DatasetMaterializationRead,
  QuantDataSnapshotRead,
} from "@/types/data-platform";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type QueryValue = boolean | number | string | null | undefined;
type QueryParams = Record<string, QueryValue | readonly string[]>;

type RequestOptions = {
  body?: unknown;
  headers?: Record<string, string>;
  method?: "GET" | "PATCH" | "POST" | "PUT";
  query?: QueryParams;
  signal?: AbortSignal;
};

type PageQuery = {
  cursor?: string | null;
  limit?: number;
};

export type SourceListQuery = PageQuery & {
  connectorCode?: string | null;
  environment?: string | null;
  healthStatus?: string | null;
  search?: string | null;
};

const dataPlatformErrorMessages: Record<string, string> = {
  access_conflict: "访问证据发生冲突，请刷新固定版本后重试。",
  fitness_blocked: "当前 Snapshot 不满足所选用途的适用性门禁。",
  fixed_data_invalid: "固定版本或上游、分区缺失或损坏，请联系管理员恢复受管数据。",
  internal_error: "数据平台暂时无法完成操作，请稍后重试。",
  invalid_cursor: "分页位置已经失效，请从第一页重新查询。",
  invalid_request: "请求不符合数据平台契约，请检查输入。",
  permission_denied: "当前账号没有执行此操作的权限。",
  release_conflict: "版本已被其他操作更新，请刷新后重新确认。",
  resource_not_found: "目标数据资源不存在或已不可见。",
  service_unavailable: "数据平台运行时尚不可用，请稍后重试。",
  source_control_unavailable: "来源控制面暂时不可用，请检查运行环境。",
  source_disabled: "固定数据源已禁用，无法拉取新的标准数据。",
  source_unavailable: "数据运行依赖的来源或执行器暂时不可用。",
  network_unavailable: "浏览器无法连接数据平台 API，请检查本地服务和访问地址。",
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

  listStandardData(search?: string, signal?: AbortSignal) {
    return this.request<StandardDataItemPageRead>("/api/v1/data/standard-items", {
      query: { search },
      signal,
    });
  }

  listFixedDataVersions(itemCode: string, cursor?: string | null, signal?: AbortSignal) {
    return this.request<FixedDataPageRead>("/api/v1/data/versions", {
      query: { item_code: itemCode, limit: 10, cursor }, signal,
    });
  }

  getInputConfigurationOptions(signal?: AbortSignal, referenceId?: string) {
    return this.request<InputConfigurationOptionsRead>("/api/v1/data/input-configurations/options", { signal, query: { reference_id: referenceId } });
  }

  listInputConfigurations(cursor?: string | null, signal?: AbortSignal) {
    return this.request<InputConfigurationPageRead>("/api/v1/data/input-configurations", {
      query: { cursor, limit: 20 }, signal,
    });
  }

  freezeInputConfiguration(body: InputConfigurationCreate) {
    return this.request<InputConfigurationRead>("/api/v1/data/input-configurations", { method: "POST", body });
  }

  getInputConfiguration(id: string, signal?: AbortSignal) {
    return this.request<InputConfigurationRead>(`/api/v1/data/input-configurations/${encodeURIComponent(id)}`, { signal });
  }

  materializeInputConfiguration(id: string, key: string) {
    return this.request<DatasetMaterializationRead>(`/api/v1/data/input-configurations/${encodeURIComponent(id)}/materialize`, { method: "POST", headers: { "Idempotency-Key": key } });
  }

  getFactorValues(
    configuration: string, factor: string, signal?: AbortSignal,
    query?: { start?: string; end?: string; symbols?: readonly string[]; cursor?: string | null },
  ) {
    return this.request<OpenApiSchemas["FactorValuesRead"]>(
      `/api/v1/data/input-configurations/${encodeURIComponent(configuration)}/factor-values/${encodeURIComponent(factor)}`,
      { signal, query },
    );
  }

  submitFactorEvaluation(id: string, body: OpenApiSchemas["FactorEvaluationCreate"], key: string) {
    return this.request<DatasetMaterializationRead>(`/api/v1/data/input-configurations/${encodeURIComponent(id)}/factor-evaluations`, {
      method: "POST", body, headers: { "Idempotency-Key": key },
    });
  }

  getInputDatasetRun(id: string, signal?: AbortSignal) {
    return this.request<OpenApiSchemas["RiskExecutionRead"]>(`/api/v1/program-runs/${encodeURIComponent(id)}`, { signal });
  }

  checkInputReadiness(id: string, key: string) {
    return this.request<DatasetMaterializationRead>(`/api/v1/data/input-configurations/${encodeURIComponent(id)}/readiness-checks`, { method: "POST", headers: { "Idempotency-Key": key } });
  }

  inspectInputConfiguration(id: string, cursor?: string | null, signal?: AbortSignal, runCursor?: string | null) {
    return this.request<InputInspectionRead>(`/api/v1/data/input-configurations/${encodeURIComponent(id)}/inspection`, {
      query: { cursor, run_cursor: runCursor, limit: 10 }, signal,
    });
  }

  getFixedDataVersion(referenceId: string, signal?: AbortSignal) {
    return this.request<FixedDataVersionRead>(`/api/v1/data/versions/${encodeURIComponent(referenceId)}`, { signal });
  }

  getMarketChart(referenceId: string, query: { symbol: string; start: string; end: string }, signal?: AbortSignal, trend?: Record<string, string>) {
    return this.request<OpenApiSchemas["MarketChartRead"]>(
      `/api/v1/data/versions/${encodeURIComponent(referenceId)}/market-chart`, { query: { ...query, ...trend }, signal },
    );
  }

  getMarketChartHistory(referenceId: string, query: { symbol: string; before: string; period: string }, signal?: AbortSignal, trend?: Record<string, string>) {
    return this.request<OpenApiSchemas["MarketChartHistoryRead"]>(
      `/api/v1/data/versions/${encodeURIComponent(referenceId)}/market-chart/history`, { query: { ...query, ...trend }, signal },
    );
  }

  previewFixedDataVersion(referenceId: string, body: FixedDataPreviewCreate, signal?: AbortSignal) {
    return this.request<FixedDataPreviewRead>(`/api/v1/data/versions/${encodeURIComponent(referenceId)}/preview`, {
      method: "POST", body, signal,
    });
  }

  listQuantDataSnapshots(itemCode: string, signal?: AbortSignal) {
    return this.request<QuantDataSnapshotRead[]>("/api/v1/quant/data/snapshots", {
      query: {
        asset_key: itemCode,
        include_quarantine: false,
        layer: "standard",
        limit: 100,
      },
      signal,
    });
  }

  getStandardDataItem(itemCode: string, signal?: AbortSignal) {
    return this.request<StandardDataItemRead>(
      `/api/v1/data/standard-items/${encodeURIComponent(itemCode)}`,
      { signal },
    );
  }

  listSourceConnectors(signal?: AbortSignal) {
    return this.request<SourceConnectorRead[]>("/api/v1/data/source-connectors", { signal });
  }

  getSourceConnectorApis(
    connectorCode: string,
    connectorRevision: number,
    signal?: AbortSignal,
  ) {
    return this.request<SourceConnectorApiCatalogRead>(
      `/api/v1/data/source-connectors/${encodeURIComponent(connectorCode)}/revisions/${connectorRevision}/apis`,
      { signal },
    );
  }

  listSources(query: SourceListQuery = {}, signal?: AbortSignal) {
    return this.request<DataSourcePageRead>("/api/v1/data/sources", {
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

  configureSource(
    connectorCode: string,
    payload: DataSourceConfiguration,
    signal?: AbortSignal,
  ) {
    return this.request<DataSourceCatalogRead>(
      `/api/v1/data/source-connectors/${encodeURIComponent(connectorCode)}/configuration`,
      {
        body: payload,
        method: "PUT",
        signal,
      },
    );
  }

  testSourceConnection(payload: SourceConnectionTestCreate, signal?: AbortSignal) {
    return this.request<SourceConnectionTestRead>("/api/v1/data/source-connections/test", {
      body: payload,
      method: "POST",
      signal,
    });
  }

  getSource(sourceId: string, signal?: AbortSignal) {
    return this.request<DataSourceCatalogRead>(
      `/api/v1/data/sources/${encodeURIComponent(sourceId)}`,
      { signal },
    );
  }

  setSourceEnabled(
    sourceId: string,
    payload: DataSourceEnabledUpdate,
    signal?: AbortSignal,
  ) {
    return this.request<DataSourceCatalogRead>(
      `/api/v1/data/sources/${encodeURIComponent(sourceId)}/enabled`,
      { body: payload, method: "PATCH", signal },
    );
  }

  runSourceHealthCheck(
    sourceId: string,
    payload: SourceHealthCheckCreate,
    signal?: AbortSignal,
  ) {
    return this.request<SourceHealthCheckBatchRead>(
      `/api/v1/data/sources/${encodeURIComponent(sourceId)}/health-check`,
      { body: payload, method: "POST", signal },
    );
  }

  private async request<TResponse>(
    path: string,
    {
      body,
      headers,
      method = "GET",
      query,
      signal,
    }: RequestOptions = {},
  ): Promise<TResponse> {
    const queryString = buildQueryString(query);
    const apiBaseUrl = getApiBaseUrl();
    let response: Response;
    try {
      response = await fetch(
        `${apiBaseUrl}${path}${queryString}`,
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
    } catch (error) {
      if (signal?.aborted || (error instanceof DOMException && error.name === "AbortError")) {
        throw error;
      }
      throw new DataPlatformApiError({
        category: "network",
        code: "network_unavailable",
        diagnostics: { api_base_url: apiBaseUrl },
        message:
          "浏览器无法通过 Web 同源代理连接数据平台 API。请确认 Web 与 API 服务已经启动，并检查 Web 的 API_INTERNAL_BASE_URL 是否可达。",
        retryable: true,
        status: 0,
        suggestion: `请检查 ${apiBaseUrl}/health；开发容器中的代理目标应为 http://api:8000。`,
        title: "数据平台 API 无法连接",
      });
    }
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
    if (Array.isArray(value)) {
      value.forEach((item) => params.append(key, item));
    } else if (value !== null && value !== undefined && value !== "") {
      params.set(key, String(value));
    }
  });
  const encoded = params.toString();
  return encoded ? `?${encoded}` : "";
}
