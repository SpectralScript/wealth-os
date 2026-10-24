import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DataPreparationForm } from "./data-preparation-form";
import { fetchDataPreparationOptions, fetchRunDetail, fetchRunEnvironments, submitDataPreparation } from "@/lib/api/program-runs";
import type { ExecutionRead, RunDetail, RunEnvironment } from "@/types/program-run";

vi.mock("@/features/auth/session-context", () => ({ useSession: () => ({ accessToken: "test-session", user: { id: "alice", roles: ["operator"] } }) }));
vi.mock("@/lib/api/program-runs", () => ({ fetchDataPreparationOptions: vi.fn(), fetchRunDetail: vi.fn(), fetchRunEnvironments: vi.fn(), submitDataPreparation: vi.fn() }));
vi.mock("@/components/ui/date-picker", () => ({ DatePicker: ({ value, onChange, ...props }: { value: string; onChange: (value: string) => void; "aria-label": string }) => <input {...props} value={value} onChange={(e) => onChange(e.target.value)} /> }));

const options = vi.mocked(fetchDataPreparationOptions), environments = vi.mocked(fetchRunEnvironments), submit = vi.mocked(submitDataPreparation), detail = vi.mocked(fetchRunDetail);
const onBrowse = vi.fn();
beforeEach(() => {
  vi.clearAllMocks();
  options.mockResolvedValue({ can_submit: true, mode: "cache_only", sources: [{ id: "source-1", name: "受控归档", revision: 2 }] });
  environments.mockResolvedValue([{ operation: "risk.calculate", profile_id: "risk-profile" }, { operation: "data.prepare", profile_id: "data-profile", execution_enabled: true, dispatch_enabled: true, execution_environment_id: "sha256:source", wealth_quant_version: "0.2.0", platform: "linux-aarch64" }] as RunEnvironment[]);
  submit.mockResolvedValue({ run: { run_id: "run-1" } } as ExecutionRead);
  detail.mockResolvedValue({ summary: { phase: "succeeded", status: "SUCCEEDED", attempt_number: 1 }, result_projection: { version_id: "sha256:version" } } as unknown as RunDetail);
});
function view() {
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}><DataPreparationForm onBrowse={onBrowse} /></QueryClientProvider>);
}
async function fill(symbols = "000001.SZ,600000.SH") {
  fireEvent.change(await screen.findByLabelText("证券代码"), { target: { value: symbols } });
  fireEvent.change(screen.getByLabelText("准备开始日期"), { target: { value: "2026-09-01" } });
  fireEvent.change(screen.getByLabelText("准备结束日期"), { target: { value: "2026-09-04" } });
}
describe("有限范围数据准备", () => {
  it("只读账号没有提交表单", async () => {
    options.mockResolvedValue({ can_submit: false, sources: [], mode: "cache_only" }); view();
    expect(await screen.findByText("当前账号仅可浏览数据")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "提交数据准备" })).toBeNull();
  });
  it("来源缺失提供恢复入口", async () => {
    options.mockResolvedValue({ can_submit: true, sources: [], mode: "cache_only" }); view();
    expect((await screen.findByRole("link", { name: "配置来源" })).getAttribute("href")).toBe("/data/sources");
  });
  it("阻止重复证券与跨月输入", async () => {
    view(); await fill("000001.SZ,000001.SZ");
    fireEvent.click(screen.getByRole("button", { name: "提交数据准备" }));
    expect(await screen.findByText(/请输入 1 至 2 个不同的证券代码/)).toBeTruthy(); expect(submit).not.toHaveBeenCalled();
    await fill(); fireEvent.change(screen.getByLabelText("准备结束日期"), { target: { value: "2026-10-04" } });
    fireEvent.click(screen.getByRole("button", { name: "提交数据准备" }));
    expect(await screen.findByText(/请选择左闭右开/)).toBeTruthy(); expect(submit).not.toHaveBeenCalled();
  });
  it("选择数据环境并冻结共享意图，成功后进入固定版本", async () => {
    view(); await fill(); fireEvent.click(screen.getByLabelText("成功后共享只读版本"));
    fireEvent.click(screen.getByRole("button", { name: "提交数据准备" }));
    expect(await screen.findByText("标准版本已保存并登记")).toBeTruthy();
    expect(submit).toHaveBeenCalledWith("test-session", { source_id: "source-1", environment_profile_id: "data-profile", symbols: ["000001.SZ", "600000.SH"], start: "2026-09-01", end: "2026-09-04", shared: true }, expect.any(String));
    fireEvent.click(screen.getByRole("button", { name: "查看准备后的固定版本" })); expect(onBrowse).toHaveBeenCalledOnce();
    expect(screen.getByRole("link", { name: /打开运行控制台/ }).getAttribute("href")).toBe("/tasks/runs?runId=run-1#run-detail");
  });
  it("显示归档缺失并给出控制台恢复入口", async () => {
    detail.mockResolvedValue({ summary: { phase: "failed", status: "FAILED", attempt_number: 1, failure_code: "data_archive_missing" } } as unknown as RunDetail);
    view(); await fill(); fireEvent.click(screen.getByRole("button", { name: "提交数据准备" }));
    expect(await screen.findByText(/原始归档未覆盖该证券或月份/)).toBeTruthy();
    expect(screen.queryByText("标准版本已保存并登记")).toBeNull();
  });
  it("网络重试保留幂等键，修改范围后使用新键", async () => {
    submit.mockRejectedValue(new Error("网络中断")); view(); await fill();
    fireEvent.click(screen.getByRole("button", { name: "提交数据准备" })); await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    await screen.findByText("网络中断"); fireEvent.click(screen.getByRole("button", { name: "提交数据准备" })); await waitFor(() => expect(submit).toHaveBeenCalledTimes(2));
    await waitFor(() => expect((screen.getByRole("button", { name: "提交数据准备" }) as HTMLButtonElement).disabled).toBe(false));
    expect(submit.mock.calls[0][2]).toBe(submit.mock.calls[1][2]);
    fireEvent.change(screen.getByLabelText("证券代码"), { target: { value: "000001.SZ" } }); fireEvent.click(screen.getByRole("button", { name: "提交数据准备" })); await waitFor(() => expect(submit).toHaveBeenCalledTimes(3));
    expect(submit.mock.calls[2][2]).not.toBe(submit.mock.calls[1][2]);
  });
});
