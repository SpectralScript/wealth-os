import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DataAccessWorkspace } from "@/features/data-platform/data-access-workspace";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import type { DataQueryRead, LineageGraphRead } from "@/types/data-platform";

const notify = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => "/data/access",
}));

vi.mock("@/components/ui/notification", () => ({
  useNotifications: () => ({ notify }),
}));

vi.mock("@/features/data-platform/use-data-platform-client", () => ({
  useDataPlatformClient: vi.fn(),
}));

const mockedUseDataPlatformClient = vi.mocked(useDataPlatformClient);

beforeEach(() => notify.mockReset());

describe("DM-35C 查询预览、QueryReceipt 与消费者影响", () => {
  it("使用显式 Snapshot、口径和硬预算执行有界预览", async () => {
    const query = vi.fn().mockResolvedValue(queryResult);
    useClient({
      getLineage: vi.fn().mockResolvedValue(lineage),
      query,
    });

    renderWithQuery(<DataAccessWorkspace />);

    expect(screen.getByText(/最多 100 行、16 个字段、64 MiB/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "执行有界预览" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
    fireEvent.change(screen.getByLabelText("固定 Snapshot ID"), {
      target: { value: queryResult.snapshot_id },
    });
    fireEvent.click(screen.getByRole("button", { name: "执行有界预览" }));

    await waitFor(() => expect(query).toHaveBeenCalledOnce());
    expect(query.mock.calls[0][0]).toMatchObject({
      limit: 100,
      max_scan_bytes: 64 * 1024 * 1024,
      selected_fields: [
        "instrument_id",
        "trade_date",
        "open",
        "high",
        "low",
        "close",
        "volume",
      ],
      selector: {
        asset_key: "cn_a_daily_bars",
        release_channel: "research",
        snapshot_id: queryResult.snapshot_id,
      },
      semantics: {
        adjustment: "raw",
        currency: "CNY",
        timezone: "Asia/Shanghai",
      },
    });
    expect(await screen.findByText("600000.SH")).toBeTruthy();
  });

  it("展示完整回执关键证据、消费者影响和无密钥代码示例", async () => {
    useClient({
      getLineage: vi.fn().mockResolvedValue(lineage),
      query: vi.fn().mockResolvedValue(queryResult),
    });

    renderWithQuery(<DataAccessWorkspace />);
    fireEvent.change(screen.getByLabelText("固定 Snapshot ID"), {
      target: { value: queryResult.snapshot_id },
    });

    expect(document.body.textContent).toContain(queryResult.snapshot_id);
    expect(document.body.textContent).toContain("SnapshotSelector.snapshot");
    expect(document.body.textContent).toContain("WEALTH_QUANT_ACCESS_TOKEN");
    expect(document.body.textContent).not.toContain("Bearer sk-");

    fireEvent.click(screen.getByRole("button", { name: "执行有界预览" }));
    expect(await screen.findByText("研究策略 A")).toBeTruthy();
    expect(document.body.textContent).toContain(queryResult.receipt.receipt_hash);
    expect(document.body.textContent).toContain(queryResult.receipt.signature.key_id);
    expect(document.body.textContent).toContain(queryResult.receipt.manifest_hash);
  });
});

function renderWithQuery(children: React.ReactNode) {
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

const queryResult: DataQueryRead = {
  columns: ["instrument_id", "trade_date", "close"],
  data_asset_id: "11111111-1111-4111-8111-111111111111",
  data_contract_id: "22222222-2222-4222-8222-222222222222",
  data_contract_version: 1,
  delivery_format: "json_records",
  manifest_hash: "sha256:manifest",
  partition_count: 1,
  receipt: {
    consumer_id: "user:researcher",
    consumer_type: "user",
    created_at: "2026-07-30T08:00:00Z",
    data_asset_id: "11111111-1111-4111-8111-111111111111",
    data_contract_id: "22222222-2222-4222-8222-222222222222",
    data_contract_version: 1,
    decision_time: "2026-07-30T08:00:00Z",
    degraded: false,
    fallback_details: {},
    id: "33333333-3333-4333-8333-333333333333",
    manifest_hash: "sha256:manifest",
    persistence: "ephemeral_preview",
    purpose: "research",
    quality_findings: [],
    query_hash: "sha256:query",
    receipt_hash: "sha256:receipt",
    release_channel: "research",
    release_generation: 1,
    release_hash: "sha256:release",
    release_id: "44444444-4444-4444-8444-444444444444",
    result_hash: "sha256:result",
    result_row_count: 1,
    result_truncated: false,
    scope: { end: "2026-07-30T08:00:00Z", start: "2026-07-29T00:00:00Z" },
    selected_fields: ["instrument_id", "trade_date", "close"],
    semantics: { adjustment: "raw", currency: "CNY", timezone: "Asia/Shanghai" },
    signature: {
      algorithm: "Ed25519",
      key_id: "query-receipt-2026",
      signature: "base64:signature",
      signed_at: "2026-07-30T08:00:00Z",
      signed_payload_hash: "sha256:signed",
    },
    snapshot_id: "55555555-5555-4555-8555-555555555555",
  },
  release_channel: "research",
  release_generation: 1,
  release_id: "44444444-4444-4444-8444-444444444444",
  row_count: 1,
  rows: [
    {
      close: 10.5,
      instrument_id: "600000.SH",
      trade_date: "2026-07-29",
    },
  ],
  scanned_bytes: 4096,
  snapshot_id: "55555555-5555-4555-8555-555555555555",
  truncated: false,
};

const lineage: LineageGraphRead = {
  edges: [],
  generated_at: "2026-07-30T08:01:00Z",
  include_consumers: true,
  nodes: [
    {
      attributes: { status: "active" },
      id: "consumer:research-a",
      label: "研究策略 A",
      node_type: "consumer",
    },
  ],
  root_node_id: `snapshot:${queryResult.snapshot_id}`,
  truncated: false,
};
