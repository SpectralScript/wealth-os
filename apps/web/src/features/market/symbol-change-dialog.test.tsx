import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { NotificationProvider } from "@/components/ui/notification";
import { createCorporateActionSymbolChange } from "@/lib/api/corporate-actions";

import { SymbolChangeDialog } from "./symbol-change-dialog";

vi.mock("@/lib/api/corporate-actions", () => ({
  createCorporateActionSymbolChange: vi.fn(),
}));

const createSymbolChangeMock = vi.mocked(
  createCorporateActionSymbolChange,
);

describe("SymbolChangeDialog", () => {
  beforeEach(() => {
    createSymbolChangeMock.mockReset();
    createSymbolChangeMock.mockResolvedValue({
      id: "application-1",
      corporate_action_id: "action-1",
      instrument_id: "instrument-1",
      event_type: "symbol_change",
      effective_date: "2026-07-20",
      status: "scheduled",
      input_hash: "a".repeat(64),
      attempt_count: 0,
      last_error: null,
      evidence: {},
      applied_at: null,
      created_at: "2026-07-20T08:00:00+08:00",
      updated_at: "2026-07-20T08:00:00+08:00",
      corporate_action: {
        id: "action-1",
        instrument_id: "instrument-1",
        action_type: "symbol_change",
        provider_code: "official_document_import",
        source_event_id: "symbol-change:fixture",
        source_hash: "a".repeat(64),
        ex_date: "2026-07-20",
        record_date: null,
        payable_date: null,
        effective_at: "2026-07-20T00:00:00+08:00",
        known_at: "2026-07-20T08:00:00+08:00",
        ingested_at: "2026-07-20T08:00:00+08:00",
        status: "confirmed",
        terms: {
          old_symbol: "600000.SH",
          new_symbol: "600001.SH",
        },
      },
    });
  });

  it("要求权威证据并登记代码变更排程", async () => {
    const onCreated = vi.fn();
    render(
      <NotificationProvider>
        <SymbolChangeDialog
          accessToken="access-token"
          currentSymbol="600000.SH"
          market="CN_A"
          onCreated={onCreated}
        />
      </NotificationProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "登记代码变更" }));
    expect(screen.getByText("活动订单会阻断身份切换")).toBeTruthy();
    expect(
      screen.getByDisplayValue("CN_A / 600000.SH").hasAttribute("disabled"),
    ).toBe(true);
    fireEvent.change(screen.getByLabelText("生效后新代码"), {
      target: { value: "600001.sh" },
    });
    fireEvent.change(screen.getByLabelText("权威发布机构"), {
      target: { value: "上海证券交易所" },
    });
    fireEvent.change(screen.getByLabelText("文件编号"), {
      target: { value: "SSE-SYMBOL-001" },
    });
    fireEvent.change(screen.getByLabelText("权威原文 HTTPS 地址"), {
      target: {
        value: "https://www.sse.com.cn/disclosure/symbol-001",
      },
    });
    fireEvent.click(
      screen.getByText(/我已对照权威原文核对永久证券身份/),
    );
    fireEvent.click(
      screen.getByRole("button", { name: "登记权威事件" }),
    );

    await waitFor(() => {
      expect(createSymbolChangeMock).toHaveBeenCalledTimes(1);
    });
    expect(createSymbolChangeMock).toHaveBeenCalledWith(
      "access-token",
      expect.objectContaining({
        market: "CN_A",
        current_symbol: "600000.SH",
        new_symbol: "600001.SH",
        source_authority: "上海证券交易所",
        source_document_id: "SSE-SYMBOL-001",
        source_reference:
          "https://www.sse.com.cn/disclosure/symbol-001",
        confirm_authoritative_terms: true,
      }),
    );
    expect(onCreated).toHaveBeenCalledTimes(1);
  });
});
