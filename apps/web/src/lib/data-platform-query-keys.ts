import type {
  AssetListQuery,
  AutomationListQuery,
  QualityIssueListQuery,
  ReleaseListQuery,
  RunListQuery,
  SnapshotListQuery,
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
    checks: (assetKey: string) =>
      [...dataPlatformQueryKeys.assets.detail(assetKey), "checks"] as const,
  },
  standardData: {
    all: () => [...dataPlatformQueryKeys.all, "standard-data"] as const,
    partitions: (itemCode: string, status: "all" | "fresh" | "stale" = "all") =>
      [...dataPlatformQueryKeys.standardData.detail(itemCode), "partitions", status] as const,
    detail: (itemCode: string) =>
      [...dataPlatformQueryKeys.standardData.all(), "detail", itemCode] as const,
    list: (search: string) =>
      [...dataPlatformQueryKeys.standardData.all(), "list", search] as const,
  },
  automations: {
    all: () => [...dataPlatformQueryKeys.all, "automations"] as const,
    detail: (policyKey: string) =>
      [...dataPlatformQueryKeys.automations.all(), "detail", policyKey] as const,
    list: (query: AutomationListQuery) =>
      [...dataPlatformQueryKeys.automations.all(), "list", query] as const,
  },
  lineage: (snapshotId: string, includeConsumers: boolean) =>
    [...dataPlatformQueryKeys.all, "lineage", snapshotId, includeConsumers] as const,
  qualityIssues: {
    all: () => [...dataPlatformQueryKeys.all, "quality-issues"] as const,
    detail: (issueId: string) =>
      [...dataPlatformQueryKeys.qualityIssues.all(), "detail", issueId] as const,
    list: (query: QualityIssueListQuery) =>
      [...dataPlatformQueryKeys.qualityIssues.all(), "list", query] as const,
  },
  releases: {
    all: () => [...dataPlatformQueryKeys.all, "releases"] as const,
    list: (query: ReleaseListQuery) =>
      [...dataPlatformQueryKeys.releases.all(), "list", query] as const,
  },
  runs: {
    all: () => [...dataPlatformQueryKeys.all, "runs"] as const,
    detail: (runId: string) =>
      [...dataPlatformQueryKeys.runs.all(), "detail", runId] as const,
    list: (query: RunListQuery) =>
      [...dataPlatformQueryKeys.runs.all(), "list", query] as const,
  },
  snapshots: {
    all: () => [...dataPlatformQueryKeys.all, "snapshots"] as const,
    detail: (snapshotId: string) =>
      [...dataPlatformQueryKeys.snapshots.all(), "detail", snapshotId] as const,
    list: (query: SnapshotListQuery) =>
      [...dataPlatformQueryKeys.snapshots.all(), "list", query] as const,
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
