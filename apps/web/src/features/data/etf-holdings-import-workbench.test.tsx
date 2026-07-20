import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchEtfHoldingSnapshots: vi.fn(),
  importEtfHoldingSnapshot: vi.fn(),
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

import { EtfHoldingsImportWorkbench } from "./etf-holdings-import-workbench";

const providerRecord: DataProviderWithHealthRead = {
  id: "provider-etf-disclosure",
  code: "official_etf_disclosure",
  name: "ETF 正式披露",
  provider_type: "official_disclosure",
  config: {},
  configured_secret_keys: [],
  is_active: true,
  operational_status: "ready",
  next_action: "导入前核对原始来源与披露时间。",
  health: {
    id: "health-etf-disclosure",
    provider_code: "official_etf_disclosure",
    status: "OK",
    message: "ETF 正式披露受控导入入口可用。",
    checked_at: "2026-07-20T08:00:00+08:00",
    last_success_at: "2026-07-20T08:00:00+08:00",
    last_failure_at: null,
    failure_reason: null,
    latency_ms: 1,
    details: { network_probe_performed: false },
  },
};

describe("EtfHoldingsImportWorkbench", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchEtfHoldingSnapshots.mockResolvedValue([]);
    apiMocks.importEtfHoldingSnapshot.mockResolvedValue({
      id: "etf-snapshot-1",
      imported_by_user_id: "user-1",
      etf_instrument_id: "etf-1",
      etf_market: "CN",
      etf_symbol: "510300.SH",
      etf_name: "沪深300ETF",
      provider_code: "official_etf_disclosure",
      source_type: "daily_portfolio_holdings",
      source_reference: "https://fund.example/510300/holdings",
      source_document_id: "issuer-510300-20260719",
      source_file_name: "510300-holdings.csv",
      file_hash: "a".repeat(64),
      as_of: "2026-07-19",
      published_at: "2026-07-20T08:00:00+08:00",
      status: "completed",
      row_count: 2,
      resolved_component_count: 2,
      total_weight: "1.0000000000",
      resolved_weight_coverage: "1.0000000000",
      lookthrough_eligible: true,
      findings: [],
      created_at: "2026-07-20T08:05:00+08:00",
    });
  });

  it("imports official daily holdings and shows the actual-lookthrough gate", async () => {
    render(
      <NotificationProvider>
        <EtfHoldingsImportWorkbench
          accessToken="access-token"
          providerRecord={providerRecord}
        />
      </NotificationProvider>,
    );

    expect(await screen.findByText("暂无 ETF 正式披露记录")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("ETF 代码"), {
      target: { value: "510300.SH" },
    });
    fireEvent.change(screen.getByLabelText("原始披露地址"), {
      target: { value: "https://fund.example/510300/holdings" },
    });
    fireEvent.change(screen.getByLabelText("来源文档 ID"), {
      target: { value: "issuer-510300-20260719" },
    });
    const csvContent = (
      "component_type,identifier_type,identifier_value,market_code,holding_name," +
      "quantity,weight,market_value,currency,source_record_id,cash_substitution_flag," +
      "creation_cash_amount,redemption_cash_amount\n" +
      "security,ticker,600000.SH,CN,银行股,600,0.6,600000,CNY,row-001,,,\n"
    );
    fireEvent.change(screen.getByLabelText("标准化 CSV 文件"), {
      target: {
        files: [new File([csvContent], "510300-holdings.csv", { type: "text/csv" })],
      },
    });
    fireEvent.click(
      screen.getByLabelText("确认文件来自发行人、交易所或监管机构正式披露"),
    );
    const importButton = screen.getByRole("button", {
      name: "校验并导入",
    }) as HTMLButtonElement;
    await waitFor(() => expect(importButton.disabled).toBe(false));
    fireEvent.click(importButton);

    await waitFor(() => expect(apiMocks.importEtfHoldingSnapshot).toHaveBeenCalledTimes(1));
    expect(apiMocks.importEtfHoldingSnapshot).toHaveBeenCalledWith(
      "access-token",
      expect.objectContaining({
        etf_identifier_type: "ticker",
        etf_identifier_value: "510300.SH",
        etf_market_code: "CN",
        source_type: "daily_portfolio_holdings",
        official_source_attested: true,
        csv_content: csvContent,
      }),
    );
    expect(await screen.findAllByText("可用于穿透")).toHaveLength(2);
    expect(screen.getAllByText("发行人每日组合持仓").length).toBeGreaterThan(0);
    expect(screen.queryByText(/component_type,identifier_type/)).toBeNull();
    expect(sonnerMock.toast.success).toHaveBeenCalledWith(
      "ETF 正式持仓已导入，可用于 2 个成分的实际穿透。",
      expect.any(Object),
    );
  });
});
