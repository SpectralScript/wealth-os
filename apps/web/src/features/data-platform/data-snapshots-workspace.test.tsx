import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DataSnapshotDetailWorkspace } from "@/features/data-platform/data-snapshot-detail-workspace";
import { DataSnapshotsWorkspace } from "@/features/data-platform/data-snapshots-workspace";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import type {
  AssetReleaseRead,
  DataAssetRead,
  DatasetSnapshotRead,
  FitnessEvaluationRead,
  LineageGraphRead,
} from "@/types/data-platform";

const notify = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => "/data/snapshots",
  useSearchParams: () => new URLSearchParams("asset=cn_a_daily_bars"),
}));

vi.mock("@/components/ui/notification", () => ({
  useNotifications: () => ({ notify }),
}));

vi.mock("@/features/data-platform/use-data-platform-client", () => ({
  useDataPlatformClient: vi.fn(),
}));

const mockedUseDataPlatformClient = vi.mocked(useDataPlatformClient);

beforeEach(() => notify.mockReset());

describe("DM-35B Snapshot、Release 与发布", () => {
  it("分别展示 Snapshot 证据和 Release channel/generation", async () => {
    useClient({
      listAssets: vi.fn().mockResolvedValue({ items: [asset], next_cursor: null, total: 1 }),
      listReleases: vi.fn().mockResolvedValue({
        items: [release],
        next_cursor: null,
        total: 1,
      }),
      listSnapshots: vi.fn().mockResolvedValue({
        items: [snapshot],
        next_cursor: null,
        total: 1,
      }),
    });

    renderWithQuery(<DataSnapshotsWorkspace />);

    expect((await screen.findAllByText(snapshot.id)).length).toBeGreaterThan(0);
    expect(screen.getByText("generation 1")).toBeTruthy();
    expect(screen.getByText(/Release 只表示某个 channel/)).toBeTruthy();
    expect(screen.getByText(/degraded 是版本证据/)).toBeTruthy();
  });

  it("支持固定 Snapshot 比较，并展示覆盖、质量与消费者影响", async () => {
    const getSnapshot = vi.fn((id: string) =>
      Promise.resolve(id === comparedSnapshot.id ? comparedSnapshot : snapshot),
    );
    useDetailClient({ getSnapshot });

    renderWithQuery(<DataSnapshotDetailWorkspace snapshotId={snapshot.id} />);

    expect(await screen.findByText("研究策略 A")).toBeTruthy();
    expect(document.body.textContent).toContain(snapshot.manifest_hash);
    fireEvent.change(screen.getByLabelText("对比 Snapshot ID"), {
      target: { value: comparedSnapshot.id },
    });
    fireEvent.click(screen.getByRole("button", { name: "加载对比" }));

    await waitFor(() => {
      expect(document.body.textContent).toContain(comparedSnapshot.manifest_hash);
    });
    expect(getSnapshot).toHaveBeenCalledWith(comparedSnapshot.id, expect.anything());
  });

  it("production 发布要求 Fitness allowed 和显式危险确认", async () => {
    const evaluateFitness = vi.fn().mockResolvedValue(fitness);
    const publishRelease = vi.fn().mockResolvedValue({
      head_generation: 1,
      head_lock_version: 1,
      idempotent_replay: false,
      release,
    });
    useDetailClient({ evaluateFitness, publishRelease });

    renderWithQuery(<DataSnapshotDetailWorkspace snapshotId={snapshot.id} />);

    const channel = await screen.findByRole("combobox", { name: "Release channel" });
    fireEvent.pointerDown(channel, {
      button: 0,
      ctrlKey: false,
      pointerId: 1,
      pointerType: "mouse",
    });
    fireEvent.click(await screen.findByRole("option", { name: "production" }));
    fireEvent.change(screen.getByLabelText("发布原因 key"), {
      target: { value: "daily_close_verified" },
    });
    const publishButton = screen.getByRole("button", { name: "确认发布到 production" });
    expect((publishButton as HTMLButtonElement).disabled).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "评估 Fitness" }));
    expect(await screen.findByText("Fitness：allowed")).toBeTruthy();
    fireEvent.click(
      screen.getByText(/我确认将此固定 Snapshot 发布到 production/).closest("label")!,
    );
    expect((publishButton as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(publishButton);

    await waitFor(() => expect(publishRelease).toHaveBeenCalledOnce());
    expect(publishRelease.mock.calls[0][1]).toMatchObject({
      channel: "production",
      confirmation: "publish_production",
      expected_fitness_evaluation_hash: fitness.evaluation_hash,
      expected_generation: 0,
      expected_lock_version: 0,
      publication_reason: "daily_close_verified",
    });
  });

  it("以可恢复表单错误拦截无效的 Fitness JSON", async () => {
    const evaluateFitness = vi.fn();
    useDetailClient({ evaluateFitness });

    renderWithQuery(<DataSnapshotDetailWorkspace snapshotId={snapshot.id} />);

    await screen.findByRole("button", { name: "评估 Fitness" });
    fireEvent.change(screen.getByLabelText("请求口径 JSON"), {
      target: { value: "not-json" },
    });
    fireEvent.click(screen.getByRole("button", { name: "评估 Fitness" }));

    expect(await screen.findByText("发布表单无效")).toBeTruthy();
    expect(screen.getByText("请求口径必须是有效的 JSON object。")).toBeTruthy();
    expect(evaluateFitness).not.toHaveBeenCalled();
  });
});

function renderWithQuery(children: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { mutations: { retry: false }, queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>,
  );
}

function useClient(methods: Partial<DataPlatformClient>) {
  mockedUseDataPlatformClient.mockReturnValue({
    client: methods as DataPlatformClient,
    isAuthenticated: true,
  });
}

function useDetailClient(methods: Partial<DataPlatformClient> = {}) {
  useClient({
    getLineage: vi.fn().mockResolvedValue(lineage),
    getSnapshot: vi.fn().mockResolvedValue(snapshot),
    listAssets: vi.fn().mockResolvedValue({ items: [asset], next_cursor: null, total: 1 }),
    listReleases: vi.fn().mockResolvedValue({
      items: [release],
      next_cursor: null,
      total: 1,
    }),
    ...methods,
  });
}

const asset: DataAssetRead = {
  allowed_actions: ["create_run"],
  asset_key: "cn_a_daily_bars",
  asset_kind: "fact",
  classification: "market_data",
  created_at: "2026-07-30T06:00:00Z",
  description: "中国 A 股日 K。",
  domain: "market",
  id: "11111111-1111-4111-8111-111111111111",
  lifecycle_status: "active",
  name: "中国 A 股日 K",
  owner: "data-platform",
  visibility: "internal",
};

const snapshot: DatasetSnapshotRead = {
  allowed_actions: ["publish_research", "publish_production"],
  as_of: "2026-07-30T06:00:00Z",
  asset_materialization_id: "22222222-2222-4222-8222-222222222222",
  byte_count: 4096,
  coverage: { end: "2026-07-29", start: "2026-07-01" },
  created_at: "2026-07-30T06:00:00Z",
  created_by_run_id: "33333333-3333-4333-8333-333333333333",
  data_asset_id: asset.id,
  data_contract_id: "44444444-4444-4444-8444-444444444444",
  data_contract_version: 1,
  degradation_reasons: [],
  degraded: false,
  file_count: 2,
  id: "55555555-5555-4555-8555-555555555555",
  manifest_hash: "sha256:manifest-current",
  materialization_definition_id: "66666666-6666-4666-8666-666666666666",
  quality_summary: { status: "passed" },
  row_count: 5000,
  schema_hash: "sha256:schema-v1",
};

const comparedSnapshot: DatasetSnapshotRead = {
  ...snapshot,
  coverage: { end: "2026-07-28", start: "2026-07-01" },
  id: "77777777-7777-4777-8777-777777777777",
  manifest_hash: "sha256:manifest-compared",
  row_count: 4800,
};

const release: AssetReleaseRead = {
  approved_by: "admin:approver",
  channel: "production",
  data_asset_id: asset.id,
  fitness_evidence: { decision: "allowed" },
  generation: 1,
  id: "88888888-8888-4888-8888-888888888888",
  previous_generation: null,
  previous_release_id: null,
  publication_reason: "daily_close_verified",
  published_at: "2026-07-30T06:30:00Z",
  published_by: "admin:approver",
  requested_by: "admin:approver",
  snapshot_id: snapshot.id,
};

const lineage: LineageGraphRead = {
  edges: [],
  generated_at: "2026-07-30T06:40:00Z",
  include_consumers: true,
  nodes: [
    {
      attributes: { status: "active" },
      id: "consumer:research-a",
      label: "研究策略 A",
      node_type: "consumer",
    },
  ],
  root_node_id: `snapshot:${snapshot.id}`,
  truncated: false,
};

const fitness: FitnessEvaluationRead = {
  data_asset_id: asset.id,
  decision: "allowed",
  decision_time: "2026-07-30T08:00:00Z",
  degraded: false,
  evaluated_at: "2026-07-30T08:00:00Z",
  evaluation_hash: "sha256:fitness",
  findings: [],
  manifest_hash: snapshot.manifest_hash,
  purpose: "trading",
  release_channel: "production",
  release_generation: null,
  release_id: null,
  requested_semantics: { adjustment: "raw", timezone: "Asia/Shanghai" },
  required_scope: { end: "2026-07-30T08:00:00Z", start: "2026-07-29T00:00:00Z" },
  snapshot_id: snapshot.id,
};
