import type {
  AssetListQuery,
  SourceListQuery,
} from "@/lib/api/data-platform";

export const dataPlatformQueryKeys = {
  all: ["data-platform"] as const,
  assets: {
    all: () => [...dataPlatformQueryKeys.all, "assets"] as const,
    detail: (assetKey: string) =>
      [...dataPlatformQueryKeys.assets.all(), "detail", assetKey] as const,
    list: (query: AssetListQuery) =>
      [...dataPlatformQueryKeys.assets.all(), "list", query] as const,
    contracts: (assetKey: string) =>
      [...dataPlatformQueryKeys.assets.detail(assetKey), "contracts"] as const,
    materializations: (assetKey: string) =>
      [...dataPlatformQueryKeys.assets.detail(assetKey), "materializations"] as const,
  },
  standardData: {
    all: () => [...dataPlatformQueryKeys.all, "standard-data"] as const,
    partitions: (itemCode: string, status: "all" | "fresh" | "stale" = "all") =>
      [...dataPlatformQueryKeys.standardData.detail(itemCode), "partitions", status] as const,
    detail: (itemCode: string) =>
      [...dataPlatformQueryKeys.standardData.all(), "detail", itemCode] as const,
    list: (search: string) =>
      [...dataPlatformQueryKeys.standardData.all(), "list", search] as const,
    snapshots: (itemCode: string) =>
      [...dataPlatformQueryKeys.standardData.detail(itemCode), "wealth-quant-snapshots"] as const,
  },
  sources: {
    all: () => [...dataPlatformQueryKeys.all, "sources"] as const,
    connectorApis: (connectorCode: string, connectorRevision: number) =>
      [
        ...dataPlatformQueryKeys.sources.all(),
        "connector-apis",
        connectorCode,
        connectorRevision,
      ] as const,
    connectors: () => [...dataPlatformQueryKeys.sources.all(), "connectors"] as const,
    detail: (sourceId: string) =>
      [...dataPlatformQueryKeys.sources.all(), "detail", sourceId] as const,
    list: (query: SourceListQuery) =>
      [...dataPlatformQueryKeys.sources.all(), "list", query] as const,
    streams: (sourceId: string) =>
      [...dataPlatformQueryKeys.sources.detail(sourceId), "streams"] as const,
  },
} as const;
