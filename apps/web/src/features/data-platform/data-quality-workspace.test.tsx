import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DataQualityIssueDetailWorkspace } from "@/features/data-platform/data-quality-issue-detail-workspace";
import { DataQualityWorkspace } from "@/features/data-platform/data-quality-workspace";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import type {
  AssetCheckResultRead,
  DataAssetRead,
  QualityIssueRead,
} from "@/types/data-platform";

const notify = vi.fn();
const replace = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => "/data/quality",
  useRouter: () => ({ replace }),
  useSearchParams: () => new URLSearchParams("asset=cn_a_daily_bars"),
}));

vi.mock("@/components/ui/notification", () => ({
  useNotifications: () => ({ notify }),
}));

vi.mock("@/features/data-platform/use-data-platform-client", () => ({
  useDataPlatformClient: vi.fn(),
}));

const mockedUseDataPlatformClient = vi.mocked(useDataPlatformClient);

beforeEach(() => {
  notify.mockReset();
  replace.mockReset();
});

describe("DM-35A 质量检查与问题处置", () => {
  it("将 QualityIssue 治理状态与不可变检查结果分区展示", async () => {
    useClient({
      listAssetCheckResults: vi.fn().mockResolvedValue({
        items: [checkResult],
        next_cursor: null,
        total: 1,
      }),
      listAssets: vi.fn().mockResolvedValue({
        items: [asset],
        next_cursor: null,
        total: 1,
      }),
      listQualityIssues: vi.fn().mockResolvedValue({
        items: [qualityIssue],
        next_cursor: null,
        total: 1,
      }),
    });

    renderWithQuery(<DataQualityWorkspace />);

    expect(await screen.findByText("缺失交易日")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "首次检查结果" })).toBeTruthy();
    expect(screen.getByText(checkResult.result_hash)).toBeTruthy();
    expect(screen.getByText(/处理问题不会改写首次生成的检查记录/)).toBeTruthy();
  });

  it("豁免强制收集用途、独立批准确认与期限，并保留原证据", async () => {
    const disposeQualityIssue = vi.fn().mockResolvedValue({
      ...qualityIssue,
      allowed_actions: ["reopen"],
      applicable_purposes: ["research"],
      approved_by: "admin:approver",
      status: "waived",
      waived_at: "2026-07-30T07:00:00Z",
      waiver_expires_at: "2026-08-30T08:00:00Z",
    } satisfies QualityIssueRead);
    useClient({
      disposeQualityIssue,
      getQualityIssue: vi.fn().mockResolvedValue(qualityIssue),
      listAssetCheckResults: vi.fn().mockResolvedValue({
        items: [checkResult],
        next_cursor: null,
        total: 1,
      }),
    });

    renderWithQuery(<DataQualityIssueDetailWorkspace issueId={qualityIssue.id} />);

    const waiveButton = await screen.findByRole("button", { name: "批准有期豁免" });
    expect((waiveButton as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(checkResult.result_hash)).toBeTruthy();

    fireEvent.change(screen.getByLabelText("处置说明"), {
      target: { value: "仅研究回测临时接受缺口" },
    });
    fireEvent.click(screen.getByText("研究").closest("label")!);
    fireEvent.change(screen.getByLabelText("豁免到期时间"), {
      target: { value: "2026-08-30T16:00" },
    });
    fireEvent.click(
      screen.getByText(/我确认当前登录身份是独立批准人/).closest("label")!,
    );
    expect((waiveButton as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(waiveButton);

    await waitFor(() => expect(disposeQualityIssue).toHaveBeenCalledOnce());
    expect(disposeQualityIssue.mock.calls[0][1]).toMatchObject({
      action: "waive",
      applicable_purposes: ["research"],
      expected_lock_version: 4,
      resolution: "仅研究回测临时接受缺口",
    });
    expect(disposeQualityIssue.mock.calls[0][1].waiver_expires_at).toBeTruthy();
    expect(notify).toHaveBeenCalledWith(
      expect.objectContaining({ message: expect.stringContaining("首次检查证据保持不变") }),
    );
    expect(screen.getByText(checkResult.result_hash)).toBeTruthy();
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

const asset: DataAssetRead = {
  allowed_actions: ["create_run"],
  asset_key: "cn_a_daily_bars",
  asset_kind: "fact",
  asset_subtype: null,
  classification: "market_data",
  created_at: "2026-07-30T06:00:00Z",
  data_layer: "standard",
  description: "中国 A 股日 K。",
  domain: "market",
  id: "11111111-1111-4111-8111-111111111111",
  lifecycle_status: "active",
  name: "中国 A 股日 K",
  owner: "data-platform",
  visibility: "internal",
};

const checkResult: AssetCheckResultRead = {
  asset_check_definition_id: "22222222-2222-4222-8222-222222222222",
  asset_materialization_id: "33333333-3333-4333-8333-333333333333",
  completed_at: "2026-07-30T06:10:00Z",
  data_asset_id: asset.id,
  data_contract_id: "44444444-4444-4444-8444-444444444444",
  evidence_refs: [{ partition: "2026-07-29" }],
  findings: [{ missing_date: "2026-07-29" }],
  id: "55555555-5555-4555-8555-555555555555",
  metrics: { missing_count: 1 },
  partition_key: { trade_date: "2026-07-29" },
  quality_policy_version_id: "66666666-6666-4666-8666-666666666666",
  result_hash: "sha256:immutable-check-result",
  result_message: "缺少目标交易日。",
  run_id: "77777777-7777-4777-8777-777777777777",
  severity: "error",
  started_at: "2026-07-30T06:09:00Z",
  status: "failed",
};

const qualityIssue: QualityIssueRead = {
  acknowledged_at: null,
  allowed_actions: ["acknowledge", "resolve", "waive"],
  applicable_purposes: [],
  approved_by: null,
  created_at: "2026-07-30T06:10:00Z",
  created_by: "operator:creator",
  data_asset_id: asset.id,
  data_contract_id: checkResult.data_contract_id,
  description: "日 K 覆盖缺少一个交易日。",
  id: "88888888-8888-4888-8888-888888888888",
  lock_version: 4,
  owner: null,
  resolution: null,
  resolved_at: null,
  result_ids: [checkResult.id],
  status: "open",
  title: "缺失交易日",
  updated_at: "2026-07-30T06:10:00Z",
  waived_at: null,
  waiver_expires_at: null,
};
