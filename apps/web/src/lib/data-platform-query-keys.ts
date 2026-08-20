import type { SourceListQuery } from "@/lib/api/data-platform";

export const dataPlatformQueryKeys = {
  all: ["data-platform"] as const,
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
  },
} as const;
