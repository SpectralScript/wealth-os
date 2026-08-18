import {
  ApiClientError,
  authHeaders,
  getApiBaseUrl,
} from "@/lib/api/core";
import type {
  DataAssetDetailRead,
  DataAssetPageRead,
  DataContractPageRead,
  DataSourceCatalogRead,
  DataSourceConfiguration,
  DataSourceEnabledUpdate,
  DataSourcePageRead,
  DataSourceStreamCatalogRead,
  LiveStandardDataQueryCreate,
  LiveStandardDataRead,
  MaterializationDefinitionPageRead,
  SourceConnectorApiCatalogRead,
  SourceConnectorRead,
  SourceConnectionTestCreate,
  SourceConnectionTestRead,
  SourceHealthCheckBatchRead,
  SourceHealthCheckCreate,
  StandardDataItemPageRead,
  StandardDataItemRead,
  QuantDataSnapshotRead,
} from "@/types/data-platform";

const DATA_PLATFORM_API_PREFIX = "/api/v1/data";
const QUANT_RUNTIME_API_PREFIX = "/api/v1/quant";

type QueryValue = boolean | number | string | null | undefined;
type QueryParams = Record<string, QueryValue>;

type RequestOptions = {
  apiPrefix?: string;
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

  listQuantDataSnapshots(itemCode: string, signal?: AbortSignal) {
    return this.request<QuantDataSnapshotRead[]>("/data/snapshots", {
      apiPrefix: QUANT_RUNTIME_API_PREFIX,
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
      `/standard-items/${encodeURIComponent(itemCode)}`,
      { signal },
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

  configureSource(
    connectorCode: string,
    payload: DataSourceConfiguration,
    signal?: AbortSignal,
  ) {
    return this.request<DataSourceCatalogRead>(
      `/source-connectors/${encodeURIComponent(connectorCode)}/configuration`,
      {
      body: payload,
      method: "PUT",
      signal,
      },
    );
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

  setSourceEnabled(
    sourceId: string,
    payload: DataSourceEnabledUpdate,
    signal?: AbortSignal,
  ) {
    return this.request<DataSourceCatalogRead>(
      `/sources/${encodeURIComponent(sourceId)}/enabled`,
      { body: payload, method: "PATCH", signal },
    );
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

  private async request<TResponse>(
    path: string,
    {
      apiPrefix = DATA_PLATFORM_API_PREFIX,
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
        `${apiBaseUrl}${apiPrefix}${path}${queryString}`,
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
    if (value !== null && value !== undefined && value !== "") {
      params.set(key, String(value));
    }
  });
  const encoded = params.toString();
  return encoded ? `?${encoded}` : "";
}
