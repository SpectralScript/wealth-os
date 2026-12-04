import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { InputConfigurationWorkbench } from "./input-configuration-workbench";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import type { InputConfigurationRead, InputDefinitionRead } from "@/types/data-platform";

const mocks = vi.hoisted(() => ({
  options: vi.fn(), versions: vi.fn(), detail: vi.fn(), list: vi.fn(), freeze: vi.fn(), get: vi.fn(),
  getRun: vi.fn(),
}));
vi.mock("@/features/data-platform/use-data-platform-client", () => ({ useDataPlatformClient: () => ({
  client: { getInputConfigurationOptions: mocks.options, listFixedDataVersions: mocks.versions,
    getFixedDataVersion: mocks.detail, listInputConfigurations: mocks.list,
    freezeInputConfiguration: mocks.freeze, getInputConfiguration: mocks.get, getInputDatasetRun: mocks.getRun } as unknown as DataPlatformClient,
  cacheScope: "alice:admin",
}) }));
vi.mock("@/components/ui/date-picker", () => ({ DatePicker: ({ value, onChange, ...props }: { value: string; onChange: (value: string) => void }) => <input {...props} value={value} onChange={(event) => onChange(event.target.value)} /> }));

const definitions: InputDefinitionRead[] = [
  { kind: "universes", name: "explicit", description: "明确候选集合", definition_hash: "sha256:universe", fields: [], declaration_reason: null, input_assets: ["trading_calendar"] },
  { kind: "features", name: "total_return_1d", description: "公共收益定义", definition_hash: "sha256:feature", fields: [{ name: "total_return_1d", type: "double", nullable: true, unit: null }], declaration_reason: null, input_assets: ["daily_prices", "adjustment_factors"] },
  { kind: "labels", name: "forward_adjusted_return_1d", description: "公共标签定义", definition_hash: "sha256:label", fields: [], declaration_reason: null, input_assets: ["daily_prices", "adjustment_factors", "trading_calendar"] },
];
const result = {
  id: "configuration-1", name: "daily_input", configuration_hash: "sha256:frozen", created_at: "2026-10-24T08:00:00Z", reused: false,
  dataset_id: null, dataset_status: "blocked", blockers: [{ code: "INPUT-BINDINGS", owner: "WealthOS", message: "旧配置未冻结完整依赖。" }],
  snapshot: { name: "daily_input", selection: { symbols: ["000001.SZ"], start: "2026-09-01", end: "2026-09-04" }, history_mode: "current_restated", data_name: "daily_prices", version_id: "sha256:version", item_code: "cn_a_daily_bars", source_names: ["tushare"], query_hash: "sha256:query", source_identity: "sha256:source", source_binding: { preparation_run_id: "run-1" }, definitions: definitions.slice(0, 2), schema_hash: "sha256:schema" },
} as InputConfigurationRead;
const onPrepare = vi.fn(), onBrowse = vi.fn();
beforeEach(() => {
  vi.clearAllMocks();
  mocks.options.mockResolvedValue({ source_identity: "sha256:source", items: definitions, can_freeze: true, dataset_status: "blocked", blockers: result.blockers });
  mocks.versions.mockResolvedValue({ items: [{ id: "ref-1", label: "受控归档", version_id: "sha256:version" }], next_cursor: null });
  mocks.detail.mockResolvedValue({ reference: { id: "ref-1", item_code: "cn_a_daily_bars" }, data_name: "daily_prices", source_identity: "sha256:source", source_names: ["tushare"], business_time_start: "2026-09-01", business_time_end: "2026-09-04", history_mode: "current_restated" });
  mocks.list.mockResolvedValue({ items: [], next_cursor: null });
  mocks.freeze.mockResolvedValue(result); mocks.get.mockResolvedValue(result);
});
function view(...initialFactors: string[]) {
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}><InputConfigurationWorkbench onPrepare={onPrepare} onBrowse={onBrowse} initialFactors={initialFactors} /></QueryClientProvider>);
}
describe("输入配置与版本锁定", () => {
  it("保留比较页拟选的可用因子，并逐项说明当前准备组的缺口", async () => {
    const second = { ...definitions[1], name: "total_return_5d", description: "五日收益" };
    mocks.options.mockResolvedValue({ source_identity: "sha256:source", items: [...definitions, second], can_freeze: true });
    view("total_return_1d", "total_return_5d", "missing_factor");
    await screen.findByText("missing_factor · 暂无可冻结的定义");
    const first = screen.getByRole("checkbox", { name: "单日总收益" });
    expect(first.getAttribute("aria-checked")).toBe("true");
    expect(screen.getByRole("checkbox", { name: /total_return_5d/ }).getAttribute("aria-checked")).toBe("true");
    expect(screen.getByText("missing_factor · 暂无可冻结的定义")).toBeTruthy();
  });
  it("加载定义与来源时不显示可提交表单", async () => {
    mocks.options.mockReturnValue(new Promise(() => {})); view();
    expect(await screen.findByText("正在读取公共定义和授权版本")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "保存并锁定配置" })).toBeNull();
  });
  it("缺少授权来源时提供准备动作", async () => {
    mocks.versions.mockResolvedValue({ items: [], next_cursor: null }); view();
    fireEvent.click(await screen.findByRole("button", { name: "准备日行情" })); expect(onPrepare).toHaveBeenCalledOnce();
    expect(screen.queryByRole("button", { name: "保存并锁定配置" })).toBeNull();
  });
  it("只读账号只能查看本人配置", async () => {
    mocks.options.mockResolvedValue({ can_freeze: false, items: definitions }); view();
    expect(await screen.findByText("当前账号只能查看自己的配置")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "保存并锁定配置" })).toBeNull();
  });
  it("日行情版本相同时仍可按授权引用区分输入组", async () => {
    const shared = { label: "同一日行情与依赖", version_id: "sha256:version" };
    mocks.versions.mockResolvedValue({
      items: [{ id: "11111111-original", ...shared }, { id: "22222222-corrected", ...shared }],
      next_cursor: null,
    });
    view();
    fireEvent.keyDown(await screen.findByRole("combobox", { name: "固定来源版本" }), { key: "ArrowDown" });
    expect(await screen.findByRole("option", { name: /^引用 11111111/ })).toBeTruthy();
    const revised = screen.getByRole("option", { name: /^引用 22222222/ });
    fireEvent.click(revised);
    await waitFor(() => expect(mocks.detail).toHaveBeenCalledWith("22222222-corrected", expect.any(AbortSignal)));
  });
  it("按所选授权版本展示均线和财报项的固定评估条件", async () => {
    const added: InputDefinitionRead[] = [
      { kind: "features", name: "sma_20d", description: "二十日均线", definition_hash: "sha256:sma", fields: [], declaration_reason: null, input_assets: ["adjustment_factors", "daily_prices"] },
      { kind: "features", name: "return_on_equity", description: "报告期归母净资产收益率", definition_hash: "sha256:roe", fields: [], declaration_reason: null, evaluation_reason: "评估需选择含收益标签的固定数据集。", input_assets: ["fundamental_metrics"] },
      { kind: "features", name: "net_money_flow_ratio", description: "资金流", definition_hash: "sha256:flow", fields: [], declaration_reason: "宿主尚未接入固定来源：money_flows", input_assets: ["money_flows"] },
    ];
    mocks.options.mockResolvedValue({ source_identity: "sha256:source", items: [...definitions, ...added], can_freeze: true });
    mocks.detail.mockResolvedValue({
      reference: { id: "ref-1", item_code: "cn_a_daily_bars", prepared_assets: ["adjustment_factors", "daily_prices", "fundamental_metrics", "trading_calendar"] },
      data_name: "daily_prices", source_identity: "sha256:source", source_names: ["tushare"],
      business_time_start: "2026-08-03", business_time_end: "2026-08-28", history_mode: "current_restated",
    });
    view();
    fireEvent.change(await screen.findByLabelText("输入证券代码"), { target: { value: "000002.SZ,000423.SZ" } });
    fireEvent.click(screen.getByLabelText("二十日均线（SMA20）"));
    fireEvent.click(screen.getByLabelText("净资产收益率"));
    expect(screen.getByText("评估需选择含收益标签的固定数据集。")).toBeTruthy();
    expect(screen.queryByRole("checkbox", { name: "net_money_flow_ratio" })).toBeNull();
    expect(screen.getByText("宿主尚未接入固定来源：money_flows")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "保存并锁定配置" }));
    await waitFor(() => expect(mocks.freeze).toHaveBeenCalledWith(expect.objectContaining({
      reference_id: "ref-1", features: ["sma_20d", "return_on_equity"],
      start: "2026-08-03", end: "2026-08-28",
    })));
  });
  it("重复证券和跨月输入在提交前被拒绝", async () => {
    view(); const symbols = await screen.findByLabelText("输入证券代码");
    fireEvent.change(symbols, { target: { value: "000001.SZ,000001.SZ" } });
    fireEvent.click(screen.getByRole("button", { name: "保存并锁定配置" }));
    expect(await screen.findByText(/请填写有效配置名称和/)).toBeTruthy(); expect(mocks.freeze).not.toHaveBeenCalled();
    fireEvent.change(symbols, { target: { value: "000001.SZ" } });
    fireEvent.change(screen.getByLabelText("输入结束日期（不含）"), { target: { value: "2026-10-04" } });
    fireEvent.click(screen.getByRole("button", { name: "保存并锁定配置" }));
    expect(await screen.findByText("请选择左闭右开的有效单月日期范围。")).toBeTruthy(); expect(mocks.freeze).not.toHaveBeenCalled();
  });
  it("在既有因子上选择窗口变换并随输入冻结", async () => {
    mocks.detail.mockResolvedValue({
      reference: { id: "ref-1", item_code: "cn_a_daily_bars", prepared_assets: ["daily_prices", "adjustment_factors", "trading_calendar"] },
      data_name: "daily_prices", source_identity: "sha256:source", source_names: ["tushare"],
      business_time_start: "2026-09-01", business_time_end: "2026-09-04", history_mode: "current_restated",
    });
    view("total_return_1d");
    fireEvent.change(await screen.findByLabelText("输入证券代码"), { target: { value: "000001.SZ" } });
    fireEvent.click(await screen.findByRole("button", { name: "添加变换" }));
    fireEvent.keyDown(screen.getByRole("combobox", { name: "变换方式" }), { key: "ArrowDown" });
    fireEvent.click(await screen.findByRole("option", { name: "滚动均值 · TS_MEAN" }));
    fireEvent.change(screen.getByRole("spinbutton", { name: "交易日窗口" }), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "保存并锁定配置" }));
    await waitFor(() => expect(mocks.freeze).toHaveBeenCalledWith(expect.objectContaining({
      features: ["total_return_1d"], factor_transforms: [expect.objectContaining({
        factor: "total_return_1d", method: "TS_MEAN", lookback: 2,
      })],
    })));
  });
  it("为同一模板选择两个时间周期并冻结对应定义", async () => {
    const variants = [1, 5, 20].map((window) => ({
      value: `${window}d`, label: `${window} 日`, field: `total_return_${window}d`,
      code: "MOM_N", name: "多周期动量",
    }));
    mocks.options.mockResolvedValue({
      source_identity: "sha256:source",
      can_freeze: true,
      items: [definitions[0], ...variants.map(({ field }) => ({ ...definitions[1], name: field }))],
      window_templates: [{ key: "momentum", default_field: "total_return_20d", variants }],
    });
    view();
    fireEvent.change(await screen.findByLabelText("输入证券代码"), { target: { value: "000001.SZ" } });
    for (const label of ["5 日", "20 日"]) {
      fireEvent.keyDown(await screen.findByRole("combobox", { name: "多周期动量的时间周期" }), { key: "ArrowDown" });
      fireEvent.click(await screen.findByRole("option", { name: label }));
      fireEvent.click(screen.getByRole("button", { name: "添加此周期" }));
    }
    fireEvent.click(screen.getByRole("button", { name: "保存并锁定配置" }));
    await waitFor(() => expect(mocks.freeze).toHaveBeenCalledWith(expect.objectContaining({
      features: ["total_return_5d", "total_return_20d"],
    })));
  });
  it("保存公共定义选择后回读同一配置并保留Dataset阻断", async () => {
    view(); fireEvent.change(await screen.findByLabelText("输入证券代码"), { target: { value: "000001.SZ" } });
    fireEvent.click(screen.getByLabelText("单日总收益"));
    fireEvent.click(screen.getByRole("button", { name: "保存并锁定配置" }));
    expect(await screen.findByText("输入配置已锁定 · daily_input")).toBeTruthy();
    expect(mocks.freeze).toHaveBeenCalledWith(expect.objectContaining({ reference_id: "ref-1", features: ["total_return_1d"], labels: [], start: "2026-09-01", end: "2026-09-04", required_history_mode: "current_restated", revision_view: "latest_within_version" }));
    expect(mocks.get).toHaveBeenCalledWith("configuration-1", expect.any(AbortSignal));
    expect((screen.getByRole("button", { name: "创建并保存数据集" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/旧配置未冻结完整依赖/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "浏览固定来源数据" })); expect(onBrowse).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByRole("button", { name: "重新读取配置" }));
    await waitFor(() => expect(mocks.get).toHaveBeenCalledTimes(2));
  });
  it("冻结期间禁用重复提交和来源切换", async () => {
    mocks.freeze.mockReturnValue(new Promise(() => {})); view();
    fireEvent.change(await screen.findByLabelText("输入证券代码"), { target: { value: "000001.SZ" } });
    fireEvent.click(screen.getByRole("button", { name: "保存并锁定配置" }));
    expect(await screen.findByText("正在校验精确来源与公共定义")).toBeTruthy();
    expect((screen.getByLabelText("固定来源版本") as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "正在校验并冻结…" }) as HTMLButtonElement).disabled).toBe(true);
  });
  it("网络失败后保留选择并可按相同请求恢复", async () => {
    mocks.freeze.mockRejectedValueOnce(new Error("网络中断")).mockResolvedValueOnce(result); view();
    fireEvent.change(await screen.findByLabelText("输入证券代码"), { target: { value: "000001.SZ" } });
    fireEvent.click(screen.getByRole("button", { name: "保存并锁定配置" }));
    expect(await screen.findByText("网络中断")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "保存并锁定配置" }));
    expect(await screen.findByText("输入配置已锁定 · daily_input")).toBeTruthy();
    expect(mocks.freeze.mock.calls[0]).toEqual(mocks.freeze.mock.calls[1]);
  });
  it("回读失效不继续显示缓存成功状态", async () => {
    mocks.get.mockRejectedValue(new Error("冻结来源已失效")); view();
    fireEvent.change(await screen.findByLabelText("输入证券代码"), { target: { value: "000001.SZ" } });
    fireEvent.click(screen.getByRole("button", { name: "保存并锁定配置" }));
    expect(await screen.findByText("冻结来源已失效")).toBeTruthy();
    expect(screen.queryByText("输入配置已锁定 · daily_input")).toBeNull();
    expect(screen.queryByRole("button", { name: "创建数据集（尚未准入）" })).toBeNull();
  });
  it("失败运行刷新配置时保持详情挂载且只触发一次终态回读", async () => {
    const failed = { ...result, dataset_status: "ready_to_build", dataset_run_id: "failed-run", blockers: [] } as InputConfigurationRead;
    mocks.freeze.mockResolvedValue(failed); mocks.get.mockResolvedValue(failed);
    mocks.getRun.mockResolvedValue({ run: { status: "FAILED" } });
    view();
    fireEvent.change(await screen.findByLabelText("输入证券代码"), { target: { value: "000001.SZ" } });
    fireEvent.click(screen.getByRole("button", { name: "保存并锁定配置" }));
    expect(await screen.findByText("未能创建数据集")).toBeTruthy();
    await waitFor(() => expect(mocks.get).toHaveBeenCalledTimes(2));
    expect(mocks.getRun).toHaveBeenCalledOnce();
    expect((screen.getByRole("button", { name: "创建并保存数据集" }) as HTMLButtonElement).disabled).toBe(false);
  });
});
