import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchGicsClassificationImports: vi.fn(),
  importGicsClassifications: vi.fn(),
}));

const sonnerMock = vi.hoisted(() => {
  const toast = Object.assign(vi.fn(), {
    error: vi.fn(),
    info: vi.fn(),
    success: vi.fn(),
  });
  return { toast };
});

vi.mock("@/lib/api-client", () => apiMocks);
vi.mock("sonner", () => ({
  Toaster: () => <div data-testid="sonner-toaster" />,
  toast: sonnerMock.toast,
}));

import { NotificationProvider } from "@/components/ui/notification";
import type { DataProviderWithHealthRead } from "@/types/datahub";

import { GicsImportWorkbench } from "./gics-import-workbench";

const providerRecord: DataProviderWithHealthRead = {
  id: "provider-gics",
  code: "sp_global_gics",
  name: "S&P Global GICS",
  provider_type: "licensed",
  config: {
    license_reference: "WQ-GICS-SUBSCRIPTION-001",
    delivery_channel: "manual_export",
  },
  configured_secret_keys: [],
  is_active: true,
  operational_status: "ready",
  next_action: "导入前核对数据包版本、交付时间和永久证券标识。",
  health: {
    id: "health-gics",
    provider_code: "sp_global_gics",
    status: "OK",
    message: "GICS 授权来源已配置，可执行受控文件导入。",
    checked_at: "2026-07-19T09:30:00+08:00",
    last_success_at: "2026-07-19T09:30:00+08:00",
    last_failure_at: null,
    failure_reason: null,
    latency_ms: 1,
    details: { network_probe_performed: false },
  },
};

describe("GicsImportWorkbench", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchGicsClassificationImports.mockResolvedValue([]);
    apiMocks.importGicsClassifications.mockResolvedValue({
      id: "gics-import-1",
      imported_by_user_id: "user-1",
      provider_code: "sp_global_gics",
      source_package: "gics_direct",
      scheme_version: "2026-07",
      source_reference: "WQ-GICS-SUBSCRIPTION-001",
      source_file_name: "gics-direct.csv",
      file_hash: "a".repeat(64),
      as_of: "2026-07-19",
      delivery_at: "2026-07-19T09:30:00+08:00",
      status: "completed",
      row_count: 1,
      resolved_instrument_count: 1,
      inserted_record_count: 4,
      reused_record_count: 0,
      findings: [],
      created_at: "2026-07-19T09:31:00+08:00",
    });
  });

  it("loads audit summaries and submits an authorized CSV without rendering its contents", async () => {
    render(
      <NotificationProvider>
        <GicsImportWorkbench accessToken="access-token" providerRecord={providerRecord} />
      </NotificationProvider>,
    );

    expect(await screen.findByText("暂无 GICS 导入记录")).toBeTruthy();
    expect((screen.getByLabelText("授权参考") as HTMLInputElement).value).toBe(
      "WQ-GICS-SUBSCRIPTION-001",
    );

    const csvContent = (
      "identifier_type,identifier_value,market_code,gics_code,sector_name," +
      "industry_group_name,industry_name,sub_industry_name,source_record_id\n" +
      "ticker,ACME,US,10102030,一级,二级,三级,四级,row-001\n"
    );
    const file = new File([csvContent], "gics-direct.csv", { type: "text/csv" });
    fireEvent.change(screen.getByLabelText("授权 CSV 文件"), {
      target: { files: [file] },
    });
    fireEvent.click(screen.getByLabelText("确认本次数据具备有效使用授权"));
    const importButton = screen.getByRole("button", { name: "校验并导入" }) as HTMLButtonElement;
    await waitFor(() => expect(importButton.disabled).toBe(false));
    fireEvent.click(importButton);

    await waitFor(() => expect(apiMocks.importGicsClassifications).toHaveBeenCalledTimes(1));
    expect(apiMocks.importGicsClassifications).toHaveBeenCalledWith(
      "access-token",
      expect.objectContaining({
        source_package: "gics_direct",
        source_reference: "WQ-GICS-SUBSCRIPTION-001",
        source_file_name: "gics-direct.csv",
        license_attested: true,
        csv_content: csvContent,
      }),
    );
    expect(await screen.findByText("GICS Direct")).toBeTruthy();
    expect(screen.queryByText(/ticker,ACME/)).toBeNull();
    expect(sonnerMock.toast.success).toHaveBeenCalledWith(
      "GICS 导入完成：解析 1 行，写入 4 条分类版本。",
      expect.any(Object),
    );
  });
});
