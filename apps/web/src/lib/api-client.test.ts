import { afterEach, describe, expect, it, vi } from "vitest";
import { gzipSync } from "node:zlib";

import {
  approveBrokerLiveAdmission,
  cancelJob,
  captureLedgerSnapshot,
  checkStrategyVersionHealth,
  confirmBrokerFxConversionSubmission,
  createCorporateActionSymbolChange,
  createFutuOpenDCashDividendImport,
  createFxRate,
  createIbkrFlexCorporateActionImport,
  createPortfolioAccount,
  createPythonBacktestJob,
  createPythonVectorizedScanJob,
  createQlibWorkflowJob,
  fetchBrokerCredentials,
  fetchBrokerLiveAdmissions,
  fetchBrokerShadowObservations,
  fetchBrokerShadowReadiness,
  fetchCorporateActionEntitlements,
  fetchInstrumentLifecycleEvents,
  fetchJob,
  fetchJobs,
  fetchLedgerSnapshots,
  fetchFxRates,
  fetchFactorModelReleases,
  fetchPerformanceAnalytics,
  fetchResearchArtifactJson,
  fetchResearchHistory,
  fetchResearchRun,
  fetchResearchRuns,
  fetchStrategyVersionHealthChecks,
  publishFactorModelRelease,
  promoteStrategyVersion,
  processCorporateActions,
  processInstrumentLifecycleEvents,
  previewFutuOpenDCashFlow,
  register,
  rewrapBrokerCredentials,
  resolveCorporateActionBrokerSettlement,
  revokeBrokerCredential,
  revokeBrokerLiveAdmission,
  reviewResearchRun,
  saveBrokerCredential,
  syncFxRates,
  submitBrokerFxConversionPlan,
  updateStrategyVersionLifecycle,
} from "./api-client";

describe("api-client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("注册接口返回结构化校验错误时展示可读字段和原因", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: [
              {
                loc: ["body", "password"],
                msg: "String should have at least 8 characters",
                type: "string_too_short",
              },
            ],
          }),
          {
            headers: { "Content-Type": "application/json" },
            status: 422,
          },
        ),
      ),
    );

    await expect(
      register({
        display_name: "Chrome 核验用户",
        email: "chrome@example.com",
        password: "short",
      }),
    ).rejects.toThrow("password：String should have at least 8 characters");
  });

  it("Python 回测通过持久化任务端点提交并携带幂等键", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "job-1", status: "queued" }), {
        headers: { "Content-Type": "application/json" },
        status: 202,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await createPythonBacktestJob("access-token", {
      name: "异步回测",
      code: "def handle_data(context, data):\n    pass",
      market: "CN",
      symbols: ["600000.SS"],
      start_date: "2026-01-01",
      end_date: "2026-05-15",
      initial_cash: "100000",
      data_items: ["cn_a_daily_bars"],
      parameters: {},
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/backtests/python/runs",
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({
          Authorization: "Bearer access-token",
          "Content-Type": "application/json",
          "Idempotency-Key": expect.any(String),
        }),
      }),
    );
  });

  it("IBKR Flex 公司行动使用独立原生适配端点并保留原始格式", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          id: "statement-import-ibkr-1",
          status: "review",
          entries: [],
        }),
        {
          headers: { "Content-Type": "application/json" },
          status: 201,
        },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const payload = {
      portfolio_id: "portfolio-1",
      account_id: "account-1",
      market: "US",
      environment: "historical_import" as const,
      external_account_id: "U1234567",
      entitlement_id: null,
      content_format: "xml" as const,
      source_file_name: "activity-flex.xml",
      content: "<FlexQueryResponse />",
      idempotency_key: "ibkr-flex-test-001",
    };
    await createIbkrFlexCorporateActionImport("access-token", payload);

    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/broker-statement-imports/ibkr-flex-corporate-actions",
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({
          Authorization: "Bearer access-token",
          "Content-Type": "application/json",
        }),
        body: JSON.stringify(payload),
      }),
    );
  });

  it("富途 OpenD 资金流水先预览再按显式 ID 导入", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            adapter_version: "futu-opend-cash-flow-v1",
            source_sha256: "a".repeat(64),
            source_row_count: 2,
            rows: [],
          }),
          {
            headers: { "Content-Type": "application/json" },
            status: 200,
          },
        ),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await previewFutuOpenDCashFlow("access-token", {
      content: "cashflow_id,...",
    });
    const payload = {
      portfolio_id: "portfolio-1",
      account_id: "account-1",
      environment: "historical_import" as const,
      external_account_id: "281756457888247915",
      entitlement_id: "entitlement-1",
      source_file_name: "futu-cash-flow.csv",
      content: "cashflow_id,...",
      gross_cashflow_ids: ["910001"],
      tax_cashflow_ids: ["910002"],
      idempotency_key: "futu-cash-flow-test-001",
    };
    await createFutuOpenDCashDividendImport("access-token", payload);

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/api/v1/broker-statement-imports/futu-opend-cash-flow/preview",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ content: "cashflow_id,..." }),
      }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/api/v1/broker-statement-imports/futu-opend-cash-dividends",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify(payload),
      }),
    );
  });

  it("券商换汇提交与警告确认使用独立受审计端点", async () => {
    const submission = {
      id: "submission-1",
      status: "confirmation_required",
    };
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify(submission), {
          headers: { "Content-Type": "application/json" },
          status: 202,
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await submitBrokerFxConversionPlan(
      "access-token",
      "portfolio-1",
      "plan-1",
      {
        expected_version: 2,
        idempotency_key: "broker-fx-plan-1",
      },
    );
    await confirmBrokerFxConversionSubmission(
      "access-token",
      "portfolio-1",
      "submission-1",
      {
        expected_version: 3,
        confirmation_id: "reply-1",
        confirmed: true,
      },
    );

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/api/v1/portfolios/portfolio-1/fx-conversions/plan-1/broker-submissions",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          expected_version: 2,
          idempotency_key: "broker-fx-plan-1",
        }),
      }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/api/v1/portfolios/portfolio-1/fx-conversions/broker-submissions/submission-1/confirm",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          expected_version: 3,
          confirmation_id: "reply-1",
          confirmed: true,
        }),
      }),
    );
  });

  it("Qlib 原生工作流使用研究端点并携带受控分段配置", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "job-qlib", status: "queued" }), {
        headers: { "Content-Type": "application/json" },
        status: 202,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await createQlibWorkflowJob("access-token", {
      name: "Qlib Ridge 因子研究",
      market: "CN",
      symbols: ["600000.SS", "000001.SZ"],
      start_date: "2024-01-01",
      end_date: "2026-05-15",
      train: { start_date: "2024-02-01", end_date: "2025-05-01" },
      valid: { start_date: "2025-05-12", end_date: "2025-11-01" },
      test: { start_date: "2025-11-12", end_date: "2026-05-15" },
      model: "linear_ridge",
      model_parameters: { alpha: 1, fit_intercept: false },
      feature_set: "wealthquant_price_volume_v1",
      label_horizon_sessions: 1,
      purge_sessions: 3,
      seed: 42,
      data_items: ["cn_a_daily_bars"],
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/research/qlib/workflows",
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({
          Authorization: "Bearer access-token",
          "Content-Type": "application/json",
          "Idempotency-Key": expect.any(String),
        }),
        body: expect.stringContaining('"model":"linear_ridge"'),
      }),
    );
  });

  it("纯目标权重扫描使用独立异步端点并携带短名单配置", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "job-vector", status: "queued" }), {
        headers: { "Content-Type": "application/json" },
        status: 202,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await createPythonVectorizedScanJob("access-token", {
      name: "向量化快速扫描",
      code: "def build_target_weights(data, parameters):\n    pass",
      market: "CN",
      symbols: ["600000.SS"],
      start_date: "2026-01-01",
      end_date: "2026-05-15",
      initial_cash: "100000",
      data_items: ["cn_a_daily_bars"],
      parameters: {},
      parameter_grid: { lookback: [20, 60] },
      sort_metric: "sharpe_ratio",
      shortlist_size: 2,
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/backtests/python/vectorized-scans",
      expect.objectContaining({
        method: "POST",
        body: expect.stringContaining('"shortlist_size":2'),
        headers: expect.objectContaining({
          "Idempotency-Key": expect.any(String),
        }),
      }),
    );
  });

  it("策略晋级绑定样本外验收与双路径扫描证据", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          id: "promotion-1",
          status: "promoted",
          strategy_version_id: "version-1",
        }),
        {
          headers: { "Content-Type": "application/json" },
          status: 201,
        },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await promoteStrategyVersion("access-token", "validation / 1", {
      exploration_research_run_id: "exploration-1",
      strategy_code: "medium_frequency",
      strategy_name: "中低频策略",
      version: "1.0.0",
      note: "双路径与样本外证据均已人工复核。",
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/research/runs/validation%20%2F%201/strategy-promotions",
      expect.objectContaining({
        method: "POST",
        body: expect.stringContaining(
          '"exploration_research_run_id":"exploration-1"',
        ),
      }),
    );
  });

  it("策略健康检查、历史与生命周期更新使用版本级 API", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            id: "version / 1",
            lifecycle_status: "paused",
            lifecycle_version: 2,
            health_status: "blocked",
          }),
          {
            headers: { "Content-Type": "application/json" },
            status: 200,
          },
        ),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await checkStrategyVersionHealth(
      "access-token",
      "strategy / 1",
      "version / 1",
    );
    await fetchStrategyVersionHealthChecks(
      "access-token",
      "strategy / 1",
      "version / 1",
    );
    await updateStrategyVersionLifecycle(
      "access-token",
      "strategy / 1",
      "version / 1",
      {
        target_status: "paused",
        reason: "等待最新样本外验收完成。",
        expected_version: 1,
      },
    );

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/api/v1/strategies/strategy%20%2F%201/versions/version%20%2F%201/health-check",
      expect.objectContaining({ method: "POST", body: "{}" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/api/v1/strategies/strategy%20%2F%201/versions/version%20%2F%201/health-checks?limit=20",
      expect.objectContaining({
        cache: "no-store",
        headers: expect.objectContaining({
          Authorization: "Bearer access-token",
        }),
      }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      3,
      "http://localhost:8000/api/v1/strategies/strategy%20%2F%201/versions/version%20%2F%201/lifecycle",
      expect.objectContaining({
        method: "POST",
        body: expect.stringContaining('"expected_version":1'),
      }),
    );
  });

  it("任务查询、详情和取消使用统一 JobRun API", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify([]), {
          headers: { "Content-Type": "application/json" },
          status: 200,
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await fetchJobs("access-token", {
      jobType: "python_backtest",
      status: "running",
      limit: 20,
    });
    await fetchJob("access-token", "job / 1");
    await fetchResearchRun("access-token", "research / 1");
    await fetchResearchRuns("access-token", {
      reviewStatus: "pending",
      limit: 20,
    });
    await fetchResearchHistory("access-token", {
      sourceType: "legacy",
      limit: 20,
    });
    await reviewResearchRun("access-token", "research / 1", {
      review_status: "approved",
      expected_review_version: 3,
    });
    await fetchFactorModelReleases("access-token");
    await publishFactorModelRelease("access-token", "research / 1", {
      name: "质量模型",
      version: "v1",
      as_of: "2026-07-18",
    });
    await cancelJob("access-token", "job / 1");

    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/jobs?job_type=python_backtest&status=running&limit=20",
    );
    expect(fetchMock.mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/jobs/job%20%2F%201",
    );
    expect(fetchMock.mock.calls[2][0]).toBe(
      "http://localhost:8000/api/v1/research/runs/research%20%2F%201",
    );
    expect(fetchMock.mock.calls[3][0]).toBe(
      "http://localhost:8000/api/v1/research/runs?review_status=pending&limit=20",
    );
    expect(fetchMock.mock.calls[4][0]).toBe(
      "http://localhost:8000/api/v1/research/history?source_type=legacy&limit=20",
    );
    expect(fetchMock.mock.calls[5][0]).toBe(
      "http://localhost:8000/api/v1/research/runs/research%20%2F%201/review",
    );
    expect(fetchMock.mock.calls[5][1]).toEqual(
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({
          review_status: "approved",
          expected_review_version: 3,
        }),
      }),
    );
    expect(fetchMock.mock.calls[6][0]).toBe(
      "http://localhost:8000/api/v1/research/factor-models",
    );
    expect(fetchMock.mock.calls[7][0]).toBe(
      "http://localhost:8000/api/v1/research/runs/research%20%2F%201/factor-model-release",
    );
    expect(fetchMock.mock.calls[7][1]).toEqual(
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          name: "质量模型",
          version: "v1",
          as_of: "2026-07-18",
        }),
      }),
    );
    expect(fetchMock.mock.calls[8][0]).toBe(
      "http://localhost:8000/api/v1/jobs/job%20%2F%201/cancel",
    );
    expect(fetchMock.mock.calls[8][1]).toEqual(
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("券商凭证接口编码连接标识且只在写请求中发送明文", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({}), {
          headers: { "Content-Type": "application/json" },
          status: 200,
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await fetchBrokerCredentials("access-token", "broker / 1");
    await saveBrokerCredential("access-token", "broker / 1", {
      key_name: "api_secret",
      secret_value: "temporary-secret",
    });
    await rewrapBrokerCredentials("access-token", "broker / 1");
    await revokeBrokerCredential(
      "access-token",
      "broker / 1",
      "credential / 1",
    );

    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/brokers/connections/broker%20%2F%201/credentials",
    );
    expect(fetchMock.mock.calls[0][1]).not.toHaveProperty("body");
    expect(fetchMock.mock.calls[1][1]).toEqual(
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          key_name: "api_secret",
          secret_value: "temporary-secret",
        }),
      }),
    );
    expect(fetchMock.mock.calls[2][0]).toBe(
      "http://localhost:8000/api/v1/brokers/connections/broker%20%2F%201/credentials/rewrap",
    );
    expect(fetchMock.mock.calls[3][0]).toBe(
      "http://localhost:8000/api/v1/brokers/connections/broker%20%2F%201/credentials/credential%20%2F%201",
    );
    expect(fetchMock.mock.calls[3][1]).toEqual(
      expect.objectContaining({ method: "DELETE" }),
    );
  });

  it("绩效分析接口传递明确组合和日期区间", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ points: [] }), {
        headers: { "Content-Type": "application/json" },
        status: 200,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await fetchPerformanceAnalytics("access-token", {
      portfolioId: "portfolio / 1",
      start: "2026-01-01",
      end: "2026-06-30",
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/reviews/performance/analytics?portfolio_id=portfolio+%2F+1&start=2026-01-01&end=2026-06-30",
      {
        headers: { Authorization: "Bearer access-token" },
        cache: "no-store",
      },
    );
  });

  it("FX 与多币种账户接口传递版本化估值输入", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify([]), {
          headers: { "Content-Type": "application/json" },
          status: 200,
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await fetchFxRates("access-token", {
      baseCurrency: "USD",
      quoteCurrency: "CNY",
      limit: 20,
    });
    await createFxRate("access-token", {
      provider_code: "manual_fx",
      base_currency: "USD",
      quote_currency: "CNY",
      rate_date: "2026-07-19",
      rate: "7.12",
      known_at: "2026-07-19T16:00:00+08:00",
      source_reference: "中国外汇交易中心",
    });
    await syncFxRates("access-token", {
      start: "2025-07-19",
      end: "2026-07-19",
      pairs: ["USD/CNY", "USD/HKD", "HKD/CNY"],
    });
    await createPortfolioAccount("access-token", "portfolio / 1", {
      name: "美元账户",
      currency: "USD",
      initial_cash: "1000",
    });

    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/market-data/fx-rates?base_currency=USD&quote_currency=CNY&limit=20",
    );
    expect(fetchMock.mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/market-data/fx-rates",
    );
    expect(fetchMock.mock.calls[1][1]).toEqual(
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock.mock.calls[2][0]).toBe(
      "http://localhost:8000/api/v1/market-data/fx-rates/sync",
    );
    expect(fetchMock.mock.calls[2][1]).toEqual(
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          start: "2025-07-19",
          end: "2026-07-19",
          pairs: ["USD/CNY", "USD/HKD", "HKD/CNY"],
        }),
      }),
    );
    expect(fetchMock.mock.calls[3][0]).toBe(
      "http://localhost:8000/api/v1/portfolios/portfolio%20%2F%201/accounts",
    );
  });

  it("每日账本快照接口支持查询与幂等冻结", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify([]), {
          headers: { "Content-Type": "application/json" },
          status: 200,
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await fetchLedgerSnapshots("access-token", {
      portfolioId: "portfolio / 1",
      limit: 30,
    });
    await captureLedgerSnapshot("access-token", {
      portfolio_id: "portfolio-1",
      snapshot_date: "2026-06-30",
    });

    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/reviews/performance/ledger-snapshots?portfolio_id=portfolio+%2F+1&limit=30",
    );
    expect(fetchMock.mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/reviews/performance/ledger-snapshots/capture",
    );
    expect(fetchMock.mock.calls[1][1]).toEqual(
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          portfolio_id: "portfolio-1",
          snapshot_date: "2026-06-30",
        }),
      }),
    );
  });

  it("影子运行和有限实盘准入接口保持账户、市场与审批边界", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({}), {
          headers: { "Content-Type": "application/json" },
          status: 200,
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const approval = {
      binding_id: "binding / 1",
      automation_level: "L2" as const,
      market: "US" as const,
      allowed_symbols: ["AAPL", "SPY"],
      allowed_strategy_version_ids: ["strategy-version-1"],
      max_order_notional: "1000",
      max_daily_notional: "2000",
      window_timezone: "America/New_York",
      window_start: "09:30",
      window_end: "16:00",
      minimum_shadow_days: 20,
      approval_reason: "已完成二十个交易日影子运行和紧急停止演练。",
      expires_at: "2026-08-18T00:00:00.000Z",
    };

    await fetchBrokerShadowObservations("access-token", "binding / 1", 20);
    await fetchBrokerShadowReadiness("access-token", "binding / 1", "US");
    await fetchBrokerLiveAdmissions("access-token");
    await approveBrokerLiveAdmission("access-token", approval);
    await revokeBrokerLiveAdmission(
      "access-token",
      "admission / 1",
      "账户维护期间暂停真实提交。",
    );

    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/brokers/account-bindings/binding%20%2F%201/shadow-observations?limit=20",
    );
    expect(fetchMock.mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/brokers/account-bindings/binding%20%2F%201/shadow-readiness?market=US&minimum_shadow_days=20",
    );
    expect(fetchMock.mock.calls[2][0]).toBe(
      "http://localhost:8000/api/v1/brokers/live-admissions",
    );
    expect(fetchMock.mock.calls[3][1]).toEqual(
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify(approval),
      }),
    );
    expect(fetchMock.mock.calls[4][0]).toBe(
      "http://localhost:8000/api/v1/brokers/live-admissions/admission%20%2F%201/revoke",
    );
    expect(fetchMock.mock.calls[4][1]).toEqual(
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ reason: "账户维护期间暂停真实提交。" }),
      }),
    );
  });

  it("公司行动接口保持组合路径编码、筛选条件和处理日期", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify([]), {
          headers: { "Content-Type": "application/json" },
          status: 200,
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await fetchCorporateActionEntitlements(
      "access-token",
      "portfolio / 1",
      {
        accountId: "account / 1",
        status: "reconciliation_required",
        limit: 20,
      },
    );
    await processCorporateActions(
      "access-token",
      "portfolio / 1",
      "2026-07-20",
    );
    await resolveCorporateActionBrokerSettlement(
      "access-token",
      "settlement / 1",
      {
        expected_review_version: 2,
        resolution: "accepted_actual",
        reason: "已与券商原始报表逐项核对并接受实际结果。",
      },
    );

    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/portfolios/portfolio%20%2F%201/corporate-actions/entitlements?account_id=account+%2F+1&status=reconciliation_required&limit=20",
    );
    expect(fetchMock.mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/portfolios/portfolio%20%2F%201/corporate-actions/process",
    );
    expect(fetchMock.mock.calls[1][1]).toEqual(
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ as_of: "2026-07-20" }),
      }),
    );
    expect(fetchMock.mock.calls[2][0]).toBe(
      "http://localhost:8000/api/v1/corporate-actions/broker-settlements/settlement%20%2F%201/resolve",
    );
    expect(fetchMock.mock.calls[2][1]).toEqual(
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          expected_review_version: 2,
          resolution: "accepted_actual",
          reason: "已与券商原始报表逐项核对并接受实际结果。",
        }),
      }),
    );
  });

  it("证券代码变更使用管理员生命周期端点并保留筛选条件", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify([]), {
          headers: { "Content-Type": "application/json" },
          status: 200,
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const payload = {
      market: "CN_A",
      current_symbol: "600000.SH",
      new_symbol: "600001.SH",
      effective_date: "2026-07-20",
      source_authority: "上海证券交易所",
      source_document_id: "SSE-SYMBOL-001",
      source_reference: "https://www.sse.com.cn/disclosure/symbol-001",
      source_published_at: "2026-07-19T18:00:00+08:00",
      confirm_authoritative_terms: true as const,
    };

    await createCorporateActionSymbolChange("access-token", payload);
    await fetchInstrumentLifecycleEvents("access-token", {
      status: "blocked",
      limit: 50,
    });
    await processInstrumentLifecycleEvents("access-token", "2026-07-20");

    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/corporate-actions/symbol-changes",
    );
    expect(fetchMock.mock.calls[0][1]).toEqual(
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify(payload),
      }),
    );
    expect(fetchMock.mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/corporate-actions/instrument-lifecycle-events?status=blocked&limit=50",
    );
    expect(fetchMock.mock.calls[2][0]).toBe(
      "http://localhost:8000/api/v1/corporate-actions/instrument-lifecycle-events/process",
    );
    expect(fetchMock.mock.calls[2][1]).toEqual(
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ as_of: "2026-07-20" }),
      }),
    );
  });

  it("研究结果从权威 gzip 制品读取并核对 ETag", async () => {
    const artifactPayload = {
      status: "completed",
      engine: "python_research_v1",
    };
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(gzipSync(JSON.stringify(artifactPayload)), {
        headers: {
          "Content-Type": "application/gzip",
          ETag: `"${"a".repeat(64)}"`,
        },
        status: 200,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await fetchResearchArtifactJson<typeof artifactPayload>(
      "access-token",
      {
        id: "artifact / 1",
        sha256: "a".repeat(64),
        content_encoding: "gzip",
      },
    );

    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/research/artifacts/artifact%20%2F%201/content",
      {
        headers: { Authorization: "Bearer access-token" },
        cache: "no-store",
      },
    );
    expect(result).toEqual(artifactPayload);
  });
});
