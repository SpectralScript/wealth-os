import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchBacktests: vi.fn(),
  fetchInstrumentProfile: vi.fn(),
  fetchInstruments: vi.fn(),
  fetchMarketCalendar: vi.fn(),
  fetchMarketRules: vi.fn(),
  fetchMarketSessions: vi.fn(),
  fetchMarkets: vi.fn(),
  fetchNewsArticles: vi.fn(),
  fetchSignals: vi.fn(),
  fetchStrategies: vi.fn(),
  fetchStrategyRuns: vi.fn(),
  fetchWatchlists: vi.fn(),
  createPythonBacktestJob: vi.fn(),
  createQlibWorkflowJob: vi.fn(),
  createPythonParameterScanJob: vi.fn(),
  createPythonStrategyValidationJob: vi.fn(),
  createPythonVectorizedScanJob: vi.fn(),
  fetchJobs: vi.fn(),
  fetchFactorModelReleases: vi.fn(),
  fetchJob: vi.fn(),
  fetchResearchArtifactJson: vi.fn(),
  fetchResearchHistory: vi.fn(),
  fetchResearchRun: vi.fn(),
  fetchResearchRuns: vi.fn(),
  cancelJob: vi.fn(),
  reviewResearchRun: vi.fn(),
  publishFactorModelRelease: vi.fn(),
  promoteStrategyVersion: vi.fn(),
  createPythonStrategy: vi.fn(),
  checkStrategyVersionHealth: vi.fn(),
  fetchStrategyVersionHealthChecks: vi.fn(),
  updateStrategyVersionLifecycle: vi.fn(),
  runDataJob: vi.fn(),
}));

const researchApiMocks = vi.hoisted(() => ({
  fetchResearchDataContext: vi.fn(),
  fetchResearchOverview: vi.fn(),
}));

vi.mock("@/lib/api/data", () => apiMocks);
vi.mock("@/lib/api/market", () => apiMocks);
vi.mock("@/lib/api/research", () => ({ ...apiMocks, ...researchApiMocks }));

import type { ResearchDataContextRead, ResearchOverviewRead } from "@/types/research";
import type { StrategyRead } from "@/types/strategy";
import { ResearchCenter } from "./research-center";

function openSelect(name: string) {
  fireEvent.pointerDown(screen.getByRole("combobox", { name }), {
    button: 0,
    ctrlKey: false,
    pointerId: 1,
    pointerType: "mouse",
  });
}

function expectUnifiedWorkspaceFrame() {
  const workspaceCard = screen.getByTestId("research-workspace-card");
  const marketSelect = screen.getByRole("combobox", { name: "市场" });
  const symbolInput = screen.getByLabelText("标的代码");
  const strategySelect = screen.getByRole("combobox", { name: "策略" });

  expect(screen.getAllByTestId("research-workspace-card")).toHaveLength(1);
  expect(workspaceCard.contains(screen.getByRole("heading", { name: "研究上下文" }))).toBe(true);
  expect(workspaceCard.contains(symbolInput)).toBe(true);
  expect(marketSelect.getAttribute("id")).toBe("research-market");
  expect(symbolInput.getAttribute("name")).toBe("research_symbol");
  expect(strategySelect.getAttribute("id")).toBe("research-strategy");
  expect(workspaceCard.querySelector('select[name="research_market"]')).toBeTruthy();
  expect(workspaceCard.querySelector('select[name="research_strategy"]')).toBeTruthy();
}

const market = {
  id: "market-cn",
  code: "CN",
  name: "中国 A 股",
  country_code: "CN",
  currency: "CNY",
  timezone: "Asia/Shanghai",
  exchanges: [{ id: "exchange-sse", code: "SSE", name: "上海证券交易所" }],
};

const instrument = {
  id: "instrument-1",
  symbol: "600000.SS",
  name: "浦发银行",
  instrument_type: "stock",
  lot_size: 100,
  tick_size: "0.01",
  listing_status: "listed",
  listed_on: null,
  delisted_on: null,
  market,
  exchange: market.exchanges[0],
};

const watchlist = {
  id: "watchlist-1",
  name: "核心观察",
  description: "优先跟踪。",
  items: [
    {
      id: "watchlist-item-1",
      market: "CN",
      symbol: "600000.SS",
      note: "银行样本。",
      priority: 8,
      target_price: "11.00",
      stop_loss_price: "9.20",
      created_at: "2026-05-15T00:00:00Z",
      updated_at: "2026-05-15T00:00:00Z",
    },
  ],
  created_at: "2026-05-15T00:00:00Z",
  updated_at: "2026-05-15T00:00:00Z",
};

const profile = {
  instrument,
  daily_bars: [
    {
      id: "bar-1",
      market: "CN",
      symbol: "600000.SS",
      trade_date: "2026-05-15",
      open: "10.00",
      high: "10.20",
      low: "9.90",
      close: "10.10",
      volume: 1200000,
      amount: "12100000",
    },
  ],
  data_freshness: {
    latest_trade_date: "2026-05-15",
    latest_provider_code: "tushare",
    expected_latest_trade_date: "2026-05-15",
    status: "fresh",
    open_quality_issue_count: 0,
    worst_quality_severity: null,
    quality_issue_types: [],
  },
};

const strategy: StrategyRead = {
  id: "strategy-1",
  code: "simple_momentum",
  name: "简单动量",
  description: "观察趋势延续。",
  is_active: true,
  created_at: "2026-05-17T09:00:00Z",
  current_version: {
    id: "version-1",
    strategy_id: "strategy-1",
    version: "v1",
    parameters: { lookback: 20, threshold: 0.03 },
    description: "默认参数。",
    language: "builtin",
    source_code: null,
    runtime: "signal_engine_v1",
    data_items: ["cn_a_daily_bars"],
    is_active: true,
    lifecycle_status: "active",
    lifecycle_version: 0,
    lifecycle_reason: null,
    lifecycle_updated_at: null,
    health_status: "healthy",
    health_policy_version: "personal-strategy-health-v1",
    health_findings: [],
    health_checked_at: "2026-05-17T09:00:00Z",
    promotion_status: "not_promoted",
    promotion_id: null,
    exploration_research_run_id: null,
    validation_research_run_id: null,
    promotion_policy_version: null,
    promoted_at: null,
    created_at: "2026-05-17T09:00:00Z",
  },
};

const signal = {
  id: "signal-1",
  strategy_version_id: "version-1",
  strategy_run_id: "run-1",
  strategy_code: "simple_momentum",
  strategy_version: "v1",
  market: "CN",
  symbol: "600000.SS",
  signal_date: "2026-05-15",
  signal_type: "strategy_signal",
  direction: "buy",
  confidence: "0.72",
  status: "active",
  reason: "突破近 20 日高点。",
  expires_at: null,
  details: {
    suggested_limit_price: "10.50",
    suggested_quantity: "1000",
  },
  created_at: "2026-05-15T15:00:00Z",
};

const article = {
  id: "article-1",
  title: "浦发银行发布经营公告",
  summary: "资产质量保持稳定。",
  published_at: "2026-05-15T08:00:00Z",
  canonical_url: null,
  content_hash: "hash-1",
  event_type: "announcement",
  importance: 7,
  source: {
    id: "source-1",
    code: "akshare",
    name: "AKShare",
    source_type: "announcement",
  },
  source_document: {
    id: "doc-1",
    external_id: "doc-1",
    title: "公告原文",
    published_at: "2026-05-15T08:00:00Z",
    canonical_url: "https://example.test/announcements/doc-1",
    content_hash: "doc-hash",
    document_url: "https://example.test/announcements/doc-1.pdf",
    evidence_record_id: "data-record-1",
    evidence_data_item_code: "cn_stock_announcements",
    evidence_known_at: "2026-05-15T08:00:00Z",
    evidence_ingested_at: "2026-05-15T08:05:00Z",
    content_excerpt: "资产质量保持稳定。",
    archive_status: "completed",
    archive_sha256: "a".repeat(64),
    archive_media_type: "application/pdf",
    archive_size_bytes: 2048,
    archive_fetched_at: "2026-05-15T08:06:00Z",
    extraction_status: "completed",
    extraction_excerpt: "年度报告显示资产质量保持稳定。",
    extraction_page_count: 12,
    extraction_char_count: 2000,
    extraction_text_sha256: "b".repeat(64),
    extraction_requires_ocr: false,
    extraction_truncated: false,
    extraction_parser: "pypdf:5-text-v1",
  },
  instrument_links: [{ market: "CN", symbol: "600000.SS" }],
};

const strategyRun = {
  id: "run-1",
  strategy_version_id: "version-1",
  strategy_code: "simple_momentum",
  strategy_version: "v1",
  run_type: "daily_signal",
  status: "completed",
  universe: { symbols: ["600000.SS"] },
  start_date: "2026-05-15",
  end_date: "2026-05-15",
  started_at: "2026-05-15T15:00:00Z",
  finished_at: "2026-05-15T15:01:00Z",
  message: "生成 1 条信号。",
  created_at: "2026-05-15T15:00:00Z",
};

const backtest = {
  id: "backtest-1",
  strategy_version_id: "version-1",
  strategy_code: "simple_momentum",
  strategy_version: "v1",
  name: "简单动量 CN 回测",
  status: "completed",
  market: "CN",
  universe: { symbols: ["600000.SS"] },
  start_date: "2026-01-01",
  end_date: "2026-05-15",
  initial_cash: "100000",
  cash: "110000",
  holdings: {},
  parameters: { lookback: 20 },
  fee_model: {},
  slippage_model: {},
  rule_snapshot: {},
  started_at: "2026-05-15T15:00:00Z",
  finished_at: "2026-05-15T15:01:00Z",
  message: null,
  created_at: "2026-05-15T15:00:00Z",
  report: {
    id: "report-1",
    backtest_run_id: "backtest-1",
    metrics: {
      final_equity: "110000",
      total_return: "0.10",
      max_drawdown: "0.05",
      trade_count: 8,
    },
    summary: "收益稳定。",
    created_at: "2026-05-15T15:01:00Z",
  },
};

const pythonBacktest = {
  id: "python-backtest-1",
  name: "Python 动量验证",
  status: "completed",
  engine: "python_research_v1",
  market: "CN",
  symbols: ["600000.SS"],
  start_date: "2026-01-01",
  end_date: "2026-05-15",
  initial_cash: "100000",
  final_cash: "1200",
  final_equity: "110000",
  parameters: { lookback: 2, target_weight: 1 },
  data_items: ["cn_a_daily_bars", "llm_announcement_factors"],
  data_dependencies: [
    {
      data_item_code: "cn_a_daily_bars",
      status: "ready",
      record_count: 120,
      latest_observed_at: "2026-05-15",
      coverage: { by_symbol: { "600000.SS": 120 }, missing_symbols: [] },
      message: "A 股日 K 数据覆盖当前回测标的。",
    },
    {
      data_item_code: "llm_announcement_factors",
      status: "missing",
      record_count: 0,
      latest_observed_at: null,
      coverage: { by_symbol: { "600000.SS": 0 }, missing_symbols: ["600000.SS"] },
      message: "请先同步或导入 llm_announcement_factors，再运行依赖该数据项的 Python 策略。",
    },
  ],
  metrics: {
    alpha: 0.18,
    annualized_return: 0.36,
    annualized_volatility: 0.08,
    benchmark_annualized_return: 0.08,
    benchmark_observation_count: 4,
    benchmark_return: "0.0050",
    benchmark_symbol: "000300.SH",
    beta: 0.72,
    average_daily_turnover: 0.41,
    calmar_ratio: 7.2,
    daily_cvar_95: 0.018,
    daily_var_95: 0.012,
    excess_return: "0.0950",
    final_equity: "110000",
    information_ratio: 1.88,
    max_drawdown: "0.05",
    max_market_exposure: 0.98,
    profit_factor: 2.5,
    return_drawdown_ratio: 2,
    sharpe_ratio: 1.42,
    trade_count: 1,
    total_commission: "1.0050",
    total_return: "0.10",
    win_rate: 0.67,
  },
  summary: "Python 回测完成，交易 1 笔，最终权益 110000。",
  equity: [
    {
      trade_date: "2026-05-11",
      cash: "100000",
      positions_value: "0",
      total_equity: "100000",
      daily_return: "0",
      market_exposure: "0",
      cumulative_return: "0",
      drawdown: "0",
      benchmark_equity: "100000",
      benchmark_cumulative_return: "0",
    },
    {
      trade_date: "2026-05-12",
      cash: "98979",
      positions_value: "1020",
      total_equity: "99999",
      daily_return: "-0.00001",
      market_exposure: "0.0102",
      cumulative_return: "-0.00001",
      drawdown: "-0.00001",
      benchmark_equity: "100100",
      benchmark_cumulative_return: "0.001",
    },
    {
      trade_date: "2026-05-15",
      cash: "98979",
      positions_value: "11021",
      total_equity: "110000",
      daily_return: "0.100011",
      market_exposure: "0.1002",
      cumulative_return: "0.10",
      drawdown: "0",
      benchmark_equity: "100500",
      benchmark_cumulative_return: "0.005",
    },
  ],
  trades: [
    {
      trade_date: "2026-05-12",
      market: "CN",
      symbol: "600000.SS",
      side: "buy",
      price: "10.20",
      quantity: 100,
      gross_amount: "1020.00",
      commission: "1.0050",
      slippage_bps: "50",
      reason: "python_order_target_percent",
    },
  ],
  records: [
    {
      trade_date: "2026-05-12",
      values: { history_count: 2, llm_score: 0.91 },
    },
  ],
};

const pythonParameterScan = {
  id: "python-parameter-scan-1",
  name: "Python 参数扫描",
  status: "completed",
  sort_metric: "total_return",
  candidate_count: 2,
  best_parameters: { lookback: 2, target_weight: 1 },
  data_items: ["cn_a_daily_bars", "llm_announcement_factors"],
  summary: "参数扫描完成，共验证 2 组参数。",
  results: [
    {
      rank: 1,
      parameters: { lookback: 2, target_weight: 1 },
      metrics: {
        alpha: 0.18,
        annualized_return: 0.36,
        annualized_volatility: 0.08,
        benchmark_annualized_return: 0.08,
        benchmark_observation_count: 4,
        benchmark_return: "0.0050",
    benchmark_symbol: "000300.SH",
    beta: 0.72,
        average_daily_turnover: 0.41,
        calmar_ratio: 7.2,
        daily_cvar_95: 0.018,
        daily_var_95: 0.012,
        excess_return: "0.0950",
        final_equity: "110000",
        information_ratio: 1.88,
        max_drawdown: "0.05",
        max_market_exposure: 0.98,
        profit_factor: 2.5,
        return_drawdown_ratio: 2,
        sharpe_ratio: 1.42,
        trade_count: 1,
        total_commission: "1.0050",
        total_return: "0.10",
        win_rate: 0.67,
      },
      summary: "Python 回测完成，交易 1 笔，最终权益 110000。",
      run: pythonBacktest,
    },
    {
      rank: 2,
      parameters: { lookback: 2, target_weight: 0.3 },
      metrics: {
        alpha: 0.06,
        annualized_return: 0.12,
        annualized_volatility: 0.04,
        benchmark_annualized_return: 0.08,
        benchmark_observation_count: 4,
        benchmark_return: "0.0050",
        benchmark_symbol: "000300.SH",
        beta: 0.4,
        excess_return: "0.0250",
        final_equity: "103000",
        information_ratio: 0.8,
        max_drawdown: "0.02",
        profit_factor: 1.5,
        sharpe_ratio: 0.9,
        trade_count: 1,
        total_commission: "0.3050",
        total_return: "0.03",
        win_rate: 0.5,
      },
      summary: "Python 回测完成，交易 1 笔，最终权益 103000。",
      run: {
        ...pythonBacktest,
        id: "python-backtest-2",
        final_equity: "103000",
        parameters: { lookback: 2, target_weight: 0.3 },
      },
    },
  ],
};

const pythonVectorizedScan = {
  id: "python-vectorized-scan-1",
  name: "Python 纯目标权重快速扫描",
  status: "completed",
  engine: "vectorbt-target-weight-scan-v1",
  contract: "wealthquant-vectorized-target-weights-v1",
  market: "CN",
  symbols: ["600000.SS"],
  start_date: "2026-01-01",
  end_date: "2026-05-15",
  initial_cash: "100000",
  data_items: ["cn_a_daily_bars"],
  data_dependencies: pythonBacktest.data_dependencies,
  parameters: { slow_window: 60, target_weight: 0.8 },
  parameter_grid: {
    slow_window: [40, 60, 90],
    target_weight: [0.5, 0.8],
  },
  sort_metric: "total_return",
  shortlist_size: 5,
  candidate_count: 6,
  exact_candidate_count: 5,
  best_parameters: { slow_window: 60, target_weight: 0.8 },
  cost_model: {
    fast_stage: { status: "screening_approximation" },
    exact_stage: { status: "canonical" },
  },
  point_in_time_audit: {
    contract: "wealthquant-point-in-time-prefix-audit-v1",
    status: "passed",
    audited_date_count: 90,
    total_date_count: 90,
    maximum_absolute_difference: "0",
    mismatch_dates: [],
    tolerance: "0.00000001",
    disclosure: "逐日前缀审计。",
  },
  signal_comparison: {
    contract: "wealthquant-target-weight-signal-comparison-v1",
    status: "passed",
    expected_signal_count: 4,
    event_signal_count: 4,
    matched_signal_count: 4,
    maximum_absolute_weight_difference: "0",
    missing_signals: [],
    unexpected_signals: [],
    invalid_phase_signals: [],
    duplicate_signals: [],
    tolerance: "0.00000001",
    disclosure: "目标权重对账。",
  },
  order_replay: {
    contract: "wealthquant-engine-comparison-v1",
    status: "passed",
    canonical_engine: "python_research_v1",
    candidate_engine: "vectorbt-order-replay-v1",
    candidate_package: "vectorbt",
    candidate_version: "1.1.0",
    replay_mode: "canonical-filled-order-tape",
    event_trade_count: 2,
    candidate_order_count: 2,
    event_final_equity: "108000",
    candidate_final_equity: "108000",
    differences: {},
    tolerances: {},
    checks: {},
    unsupported_reasons: [],
    disclosure: "订单重放。",
  },
  contract_status: "passed",
  promotion_eligible: false,
  findings: [
    {
      code: "dual_path_contract_passed",
      severity: "info",
      message: "双路径契约通过。",
    },
  ],
  selected_target_weights: [],
  results: [
    {
      fast_rank: 1,
      exact_rank: 1,
      parameters: { slow_window: 60, target_weight: 0.8 },
      vector_metrics: { total_return: "0.09" },
      event_metrics: { total_return: "0.08" },
      event_run: pythonBacktest,
      signal_comparison: {
        status: "passed",
      },
    },
  ],
  summary: "向量化快速扫描完成：筛选 6 组参数，事件引擎精确复排 5 组。",
  disclosure: "本结果是全样本探索性筛选，不是样本外晋级证据。",
};

const pythonStrategyValidation = {
  id: "python-strategy-validation-1",
  name: "Python 策略滚动验收",
  status: "completed",
  engine: "wealthquant-walk-forward-validation-v2",
  market: "CN",
  symbols: ["600000.SS"],
  start_date: "2024-01-01",
  end_date: "2026-05-15",
  initial_cash: "100000",
  data_items: ["cn_a_daily_bars", "llm_announcement_factors"],
  data_dependencies: pythonBacktest.data_dependencies,
  parameters: { lookback: 2 },
  parameter_grid: { target_weight: [0.3, 0.6, 1] },
  sort_metric: "total_return",
  training_days: 252,
  test_days: 63,
  step_days: 63,
  minimum_folds: 3,
  anchored_training: false,
  cost_multipliers: ["1", "1.5", "2"],
  fold_count: 3,
  aggregate_metrics: {
    observation_count: 189,
    trade_count: 12,
    total_return: "0.18",
    excess_return: "0.11",
    annualized_return: 0.25,
    sharpe_ratio: 1.32,
    max_drawdown: "0.08",
    benchmark_symbol: "000300.SH",
    benchmark_status: "ready",
    total_commission: "120",
  },
  cost_stress: [
    {
      multiplier: "1",
      label: "1x",
      metrics: {
        total_return: "0.18",
        sharpe_ratio: 1.32,
        max_drawdown: "0.08",
        total_commission: "120",
      },
    },
    {
      multiplier: "1.5",
      label: "1.5x",
      metrics: {
        total_return: "0.15",
        sharpe_ratio: 1.12,
        max_drawdown: "0.09",
        total_commission: "180",
      },
    },
    {
      multiplier: "2",
      label: "2x",
      metrics: {
        total_return: "0.12",
        sharpe_ratio: 0.95,
        max_drawdown: "0.10",
        total_commission: "240",
      },
    },
  ],
  parameter_stability: {
    model_version: "fold-selection-mode-share-v1",
    score: "0.66666667",
    fold_count: 3,
    parameters: [],
  },
  engine_comparison: {
    contract: "wealthquant-engine-comparison-v1",
    status: "passed",
    canonical_engine: "python_research_v1",
    candidate_engine: "vectorbt-order-replay-v1",
    candidate_package: "vectorbt",
    candidate_version: "1.1.0",
    replay_mode: "canonical-filled-order-tape",
    fold_count: 3,
    compared_fold_count: 3,
    passed_fold_count: 3,
    blocked_fold_count: 0,
    event_trade_count: 12,
    candidate_order_count: 12,
    maximum_differences: {
      final_equity_relative: "0.00000001",
      total_return_bps: "0.0004",
      maximum_daily_equity_relative: "0.00000002",
      order_count: 0,
    },
    tolerances: {
      final_equity_relative: "0.0001",
      total_return_bps: "1",
      maximum_daily_equity_relative: "0.0001",
      order_count: 0,
    },
    unsupported_reasons: [],
    folds: [],
    disclosure:
      "vectorbt 重放规范成交带，用于发现两套组合记账、费用和逐日估值语义漂移。",
  },
  acceptance_status: "ready",
  findings: [],
  folds: [1, 2, 3].map((fold) => ({
    fold,
    training_start: `2024-0${fold}-01`,
    training_end: `2024-0${fold + 2}-31`,
    test_start: `2024-0${fold + 3}-01`,
    test_end: `2024-0${fold + 4}-30`,
    selected_parameters: { target_weight: fold === 1 ? 0.6 : 1 },
    training_metrics: { total_return: "0.20" },
    test_metrics: { total_return: `0.0${fold + 3}` },
    cost_stress_metrics: {},
    engine_comparison: {
      contract: "wealthquant-engine-comparison-v1",
      status: "passed",
      canonical_engine: "python_research_v1",
      candidate_engine: "vectorbt-order-replay-v1",
      candidate_package: "vectorbt",
      candidate_version: "1.1.0",
      replay_mode: "canonical-filled-order-tape",
      event_trade_count: 4,
      candidate_order_count: 4,
      event_final_equity: "106000",
      candidate_final_equity: "106000.0001",
      differences: {
        final_equity_relative: "0.00000001",
        total_return_bps: "0.0004",
        maximum_daily_equity_relative: "0.00000002",
        order_count: 0,
      },
      tolerances: {
        final_equity_relative: "0.0001",
        total_return_bps: "1",
        maximum_daily_equity_relative: "0.0001",
        order_count: 0,
      },
      checks: {
        final_equity_relative: true,
        total_return_bps: true,
        maximum_daily_equity_relative: true,
        order_count: true,
      },
      unsupported_reasons: [],
      disclosure: "vectorbt 使用事件引擎生成的已成交订单带重放组合记账。",
    },
  })),
  summary: "滚动验证完成：3 个样本外窗口，验收状态为通过。",
};

function completedResearchJob(
  jobType:
    | "python_backtest"
    | "python_parameter_scan"
    | "python_vectorized_scan"
    | "python_strategy_validation",
  result: Record<string, unknown>,
) {
  const timestamp = "2026-05-15T15:05:00Z";
  return {
    id: `job-${jobType}`,
    job_type: jobType,
    queue: "research",
    status: "succeeded",
    progress: 100,
    current_step: "run_sandbox",
    attempt: 1,
    max_attempts: 2,
    error_code: null,
    error_message: null,
    result,
    queued_at: timestamp,
    started_at: timestamp,
    heartbeat_at: timestamp,
    finished_at: timestamp,
    cancel_requested_at: null,
    created_at: timestamp,
    updated_at: timestamp,
    steps: [],
  };
}

const savedPythonStrategy: StrategyRead = {
  id: "strategy-python-1",
  code: "llm_factor_momentum",
  name: "LLM 因子动量",
  description: "融合公告情绪与价格动量的 Python 策略。",
  is_active: true,
  created_at: "2026-06-11T09:00:00Z",
  current_version: {
    id: "version-python-1",
    strategy_id: "strategy-python-1",
    version: "v1",
    parameters: { lookback: 2 },
    description: "LLM 因子动量 Python 源码版本。",
    language: "python",
    source_code: "from wealthquant import history",
    runtime: "python_research_v1",
    data_items: ["cn_a_daily_bars", "llm_announcement_factors"],
    is_active: true,
    lifecycle_status: "active",
    lifecycle_version: 0,
    lifecycle_reason: null,
    lifecycle_updated_at: null,
    health_status: "blocked",
    health_policy_version: "personal-strategy-health-v1",
    health_findings: [
      {
        code: "strategy_promotion_missing",
        severity: "blocking",
        message: "Python 策略版本缺少正式晋级证据。",
      },
    ],
    health_checked_at: "2026-06-11T09:00:00Z",
    promotion_status: "not_promoted",
    promotion_id: null,
    exploration_research_run_id: null,
    validation_research_run_id: null,
    promotion_policy_version: null,
    promoted_at: null,
    created_at: "2026-06-11T09:00:00Z",
  },
};

let researchOverview: ResearchOverviewRead;
let researchDataContext: ResearchDataContextRead;

function updateResearchOverview(overrides: Partial<ResearchOverviewRead>) {
  researchOverview = { ...researchOverview, ...overrides };
}

describe("研究", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    apiMocks.fetchMarkets.mockResolvedValue([market]);
    apiMocks.fetchMarketCalendar.mockResolvedValue([
      { id: "calendar-1", trade_date: "2026-05-15", is_open: true, note: null },
    ]);
    apiMocks.fetchMarketRules.mockResolvedValue([
      {
        id: "rule-1",
        rule_code: "lot_size",
        effective_from: "2026-01-01",
        effective_to: null,
        rules: { lot_size: 100 },
        exchange: market.exchanges[0],
      },
    ]);
    apiMocks.fetchMarketSessions.mockResolvedValue([
      { id: "session-1", name: "morning", start_time: "09:30", end_time: "11:30", order: 1 },
    ]);
    apiMocks.fetchInstruments.mockResolvedValue({
      items: [instrument],
      total: 1,
      limit: 8,
      offset: 0,
      has_next: false,
    });
    apiMocks.fetchInstrumentProfile.mockResolvedValue(profile);
    apiMocks.fetchWatchlists.mockResolvedValue([watchlist]);
    apiMocks.fetchNewsArticles.mockResolvedValue([article]);
    apiMocks.fetchStrategies.mockResolvedValue([strategy]);
    apiMocks.fetchSignals.mockResolvedValue([signal]);
    apiMocks.fetchStrategyRuns.mockResolvedValue([strategyRun]);
    apiMocks.fetchStrategyVersionHealthChecks.mockResolvedValue([]);
    apiMocks.fetchBacktests.mockResolvedValue([backtest]);
    researchOverview = {
      as_of: "2026-07-20T09:00:00+08:00",
      markets: [market],
      instruments: {
        items: [instrument],
        total: 1,
        limit: 8,
        offset: 0,
        has_next: false,
      },
      watchlists: [watchlist],
      news_articles: [article],
      strategies: [strategy],
      signals: [signal],
      strategy_runs: [strategyRun],
      backtests: [backtest],
      findings: [],
    };
    researchApiMocks.fetchResearchOverview.mockImplementation(
      async () => researchOverview,
    );
    researchDataContext = {
      as_of: "2026-07-20T09:00:00+08:00",
      symbol: "600000.SS",
      macro_records: [
        {
          record_id: "macro-record-1",
          data_item_code: "cn_macro_indicators",
          provider_code: "tushare",
          subject: "cn_cpi",
          period: "2026-05",
          values: { nt_val: 102.3, yoy: 0.6 },
          value_field_count: 2,
          values_truncated: false,
          effective_at: "2026-06-10T00:00:00+08:00",
          known_at: "2026-06-10T23:59:59+08:00",
          ingested_at: "2026-06-11T08:00:00+08:00",
          source_hash: "sha256:macro-record-1",
          revision_count: 2,
        },
      ],
      money_flow_records: [
        {
          record_id: "flow-record-1",
          data_item_code: "cn_a_money_flow",
          provider_code: "akshare",
          subject: "600000.SS",
          period: "2026-07-18",
          values: { net_mf_amount: 1200.5 },
          value_field_count: 1,
          values_truncated: false,
          effective_at: "2026-07-18T00:00:00+08:00",
          known_at: "2026-07-18T23:59:59+08:00",
          ingested_at: "2026-07-19T08:00:00+08:00",
          source_hash: "sha256:flow-record-1",
          revision_count: 1,
        },
      ],
      open_quality_issue_count: 1,
      findings: ["宏观与资金流数据存在 1 个开放质量问题，研究判断前应先核对 DataHub。"],
    };
    researchApiMocks.fetchResearchDataContext.mockImplementation(
      async () => researchDataContext,
    );
    apiMocks.fetchJobs.mockResolvedValue([]);
    apiMocks.fetchFactorModelReleases.mockResolvedValue([]);
    apiMocks.fetchResearchHistory.mockResolvedValue([]);
    apiMocks.fetchResearchRuns.mockResolvedValue([]);
    apiMocks.fetchResearchArtifactJson.mockImplementation(
      (_accessToken: string, artifact: { id: string }) => {
        if (artifact.id === "artifact-manifest-1") {
          return Promise.resolve({
            schema_version: 1,
            hashes: {
              dataset_snapshot_sha256: "c".repeat(64),
            },
            symbol_coverage: {
              "600000.SS": { row_count: 120 },
            },
          });
        }
        if (artifact.id === "artifact-log-1") {
          return Promise.resolve({
            schema_version: 1,
            status: "succeeded",
            stdout: "策略日志已捕获",
            stderr: "",
          });
        }
        return Promise.resolve(pythonBacktest);
      },
    );
    apiMocks.fetchResearchRun.mockResolvedValue({
      id: "research-run-1",
      name: "Python 动量验证",
      review_status: "pending",
      review_version: 0,
      review_note: null,
      reviewed_at: null,
      reviewed_by_user_id: null,
      quality_status: "ready",
      quality_findings: [],
      quality_policy_version: "personal-medium-low-frequency-v1",
      quality_policy_snapshot: {},
      environment_hash: "a".repeat(64),
      artifacts: [
        {
          id: "artifact-result-1",
          kind: "result",
          sha256: "b".repeat(64),
          content_encoding: "gzip",
        },
        {
          id: "artifact-manifest-1",
          kind: "dataset_manifest",
          sha256: "c".repeat(64),
          content_encoding: "gzip",
        },
        {
          id: "artifact-log-1",
          kind: "execution_log",
          sha256: "d".repeat(64),
          content_encoding: "gzip",
        },
        {
          id: "artifact-factor-1",
          kind: "factor_exposures",
          sha256: "e".repeat(64),
          content_encoding: "gzip",
          metadata: { last_as_of: "2026-05-15" },
        },
      ],
    });
    apiMocks.reviewResearchRun.mockResolvedValue({
      id: "research-run-1",
      name: "Python 动量验证",
      review_status: "approved",
      review_version: 1,
      review_note: "已核对数据与费用模型",
      reviewed_at: "2026-05-15T15:10:00Z",
      reviewed_by_user_id: "user-1",
      quality_status: "ready",
      quality_findings: [],
      quality_policy_version: "personal-medium-low-frequency-v1",
      quality_policy_snapshot: {},
      environment_hash: "a".repeat(64),
      artifacts: [
        {
          id: "artifact-result-1",
          kind: "result",
          sha256: "b".repeat(64),
          content_encoding: "gzip",
        },
        {
          id: "artifact-manifest-1",
          kind: "dataset_manifest",
          sha256: "c".repeat(64),
          content_encoding: "gzip",
        },
        {
          id: "artifact-log-1",
          kind: "execution_log",
          sha256: "d".repeat(64),
          content_encoding: "gzip",
        },
        {
          id: "artifact-factor-1",
          kind: "factor_exposures",
          sha256: "e".repeat(64),
          content_encoding: "gzip",
          metadata: { last_as_of: "2026-05-15" },
        },
      ],
    });
    apiMocks.publishFactorModelRelease.mockResolvedValue({
      id: "factor-release-1",
      owner_user_id: "user-1",
      research_run_id: "research-run-1",
      artifact_id: "artifact-factor-1",
      model_code: "WQ_RESEARCH_20260515_ABCDEF123456",
      name: "Python 动量验证 因子模型",
      version: "v1",
      status: "published",
      as_of: "2026-05-15",
      known_at: "2026-05-16T09:00:00+08:00",
      normalization: "zscore",
      factor_definitions: [
        {
          code: "quality_zscore",
          name: "质量 Z 分数",
          formula: "zscore(roe - debt_to_assets)",
          normalization: "zscore",
          unit: "sigma",
        },
      ],
      history_start: "2026-04-16",
      exposure_date_count: 30,
      universe_size: 30,
      factor_risk_status: "ready",
      factor_return_model_version: "categorical-controlled-wls-next-session-v3",
      factor_covariance_model_version: "ledoit-wolf-factor-returns-v1",
      factor_return_observation_count: 29,
      factor_returns: [],
      annualized_expected_returns: { quality_zscore: 0.08 },
      annualized_factor_volatility: { quality_zscore: 0.12 },
      factor_covariance: { quality_zscore: { quality_zscore: 0.0144 } },
      factor_correlation: { quality_zscore: { quality_zscore: 1 } },
      regression_weight_scheme: "sqrt-trailing-20-session-amount-v1",
      industry_control_status: "ready",
      industry_classification_scheme: "TUSHARE_INDUSTRY",
      categorical_control_statuses: {
        industry: "ready",
        country: "not_applicable",
        fundamental_profitability: "ready",
        fundamental_leverage: "ready",
      },
      categorical_control_schemes: {
        industry: "TUSHARE_INDUSTRY",
        country: "ISO_3166_1_ALPHA2_MARKET_MASTER_V1",
        fundamental_profitability: "POINT_IN_TIME_ROE_BUCKETS_V1",
        fundamental_leverage: "POINT_IN_TIME_DEBT_TO_ASSETS_BUCKETS_V1",
      },
      specific_risk_model_version: "bayesian-shrunk-residual-volatility-v1",
      specific_risk_status: "ready",
      annualized_specific_volatility: {},
      specific_risk_observation_counts: {},
      factor_risk_findings: [],
      source_hash: "f".repeat(64),
      published_at: "2026-05-16T09:00:00+08:00",
      created_at: "2026-05-16T09:00:00+08:00",
    });
    apiMocks.createPythonBacktestJob.mockResolvedValue(
      completedResearchJob("python_backtest", pythonBacktest),
    );
    apiMocks.createPythonParameterScanJob.mockResolvedValue(
      completedResearchJob("python_parameter_scan", pythonParameterScan),
    );
    apiMocks.createPythonVectorizedScanJob.mockResolvedValue(
      completedResearchJob("python_vectorized_scan", pythonVectorizedScan),
    );
    apiMocks.createPythonStrategyValidationJob.mockResolvedValue(
      completedResearchJob(
        "python_strategy_validation",
        pythonStrategyValidation,
      ),
    );
    apiMocks.createPythonStrategy.mockResolvedValue(savedPythonStrategy);
    apiMocks.runDataJob.mockResolvedValue({
      id: "data-job-1",
      job_code: "manual_cn_a_daily_bars_sync",
      provider_code: "tushare",
      dataset: "cn_a_daily_bars",
      market: "CN_A",
      symbols: ["600000.SH"],
      job_type: "manual_sync",
      status: "completed",
      started_at: "2026-05-15T09:30:00Z",
      finished_at: "2026-05-15T09:30:01Z",
      records_fetched: 2,
      records_inserted: 1,
      records_updated: 1,
      records_failed: 0,
      error_message: null,
      params: { start: "2026-01-01", end: "2026-05-15" },
      lineage: {},
      created_at: "2026-05-15T09:30:00Z",
    });
  });

  it("默认展示研究概览，并一次性加载研究快照", async () => {
    render(<ResearchCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(researchApiMocks.fetchResearchOverview).toHaveBeenCalledWith("access-token", {
        highlightedSignalId: null,
      });
    });
    expect(apiMocks.fetchMarkets).not.toHaveBeenCalled();
    expect(apiMocks.fetchInstruments).not.toHaveBeenCalled();
    expect(apiMocks.fetchBacktests).not.toHaveBeenCalled();
    expect(apiMocks.fetchMarketCalendar).not.toHaveBeenCalled();
    expect(apiMocks.fetchInstrumentProfile).not.toHaveBeenCalled();
    expect(apiMocks.fetchNewsArticles).not.toHaveBeenCalled();
    expect(apiMocks.fetchSignals).not.toHaveBeenCalled();

    expect(screen.getByRole("heading", { name: "研究" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "研究概览" })).toBeTruthy();
    expectUnifiedWorkspaceFrame();
    expect(screen.getByRole("heading", { name: "研究动作" })).toBeTruthy();
    expect(screen.getByRole("link", { name: /有策略信号等待研究确认/ }).getAttribute("href")).toBe(
      "/research/signal-desk?signal_id=signal-1",
    );
    expect(screen.getByRole("link", { name: /有高重要性事件需要评估/ }).getAttribute("href")).toBe(
      "/research/event-radar",
    );
    expect(screen.getAllByText("活跃信号").length).toBeGreaterThan(0);
    expect(screen.getByText("简单动量 CN 回测")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "证券页面" })).toBeNull();
  });

  it("研究概览缺少线索和验证时给出恢复研究流程的下一步", async () => {
    apiMocks.fetchNewsArticles.mockResolvedValue([]);
    apiMocks.fetchSignals.mockResolvedValue([]);
    updateResearchOverview({
      news_articles: [],
      signals: [],
      backtests: [],
    });

    render(<ResearchCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无待处理研究线索" })).toBeTruthy();
    });

    const emptyClueState = screen
      .getByRole("heading", { name: "暂无待处理研究线索" })
      .closest('[data-slot="empty"]');
    expect(emptyClueState).toBeTruthy();
    expect(
      within(emptyClueState as HTMLElement).getByText(
        "暂无待处理研究线索。先同步公告新闻并检查信号台，再决定是否补充观察标的或生成交易意图。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyClueState as HTMLElement)
        .getByRole("link", { name: "同步事件数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(emptyClueState as HTMLElement)
        .getByRole("link", { name: "查看信号台" })
        .getAttribute("href"),
    ).toBe("/research/signal-desk");

    const emptyValidationState = screen
      .getByRole("heading", { name: "暂无回测记录" })
      .closest('[data-slot="empty"]');
    expect(emptyValidationState).toBeTruthy();
    expect(
      within(emptyValidationState as HTMLElement).getByText(
        "暂无回测记录。先补齐行情、市场规则和策略参数，再回到策略验证确认收益、回撤和交易次数。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyValidationState as HTMLElement)
        .getByRole("link", { name: "查看策略验证" })
        .getAttribute("href"),
    ).toBe("/research/strategy-validation");
    expect(
      within(emptyValidationState as HTMLElement)
        .getByRole("link", { name: "配置研究数据" })
        .getAttribute("href"),
    ).toBe("/data/items");
    expect(screen.queryByText("暂无待处理研究线索。")).toBeNull();
    expect(screen.queryByText("暂无回测记录。")).toBeNull();
  });

  it("研究概览已有标的但没有策略时提示先配置研究策略", async () => {
    apiMocks.fetchNewsArticles.mockResolvedValue([]);
    apiMocks.fetchSignals.mockResolvedValue([]);
    updateResearchOverview({
      news_articles: [],
      strategies: [],
      signals: [],
      strategy_runs: [],
      backtests: [],
    });

    render(<ResearchCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("link", { name: /尚未配置研究策略/ })).toBeTruthy();
    });

    expect(
      screen.getByText(
        "已有候选标的但缺少可验证策略，先配置策略版本，再运行回测生成可复查的信号依据。",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: /尚未配置研究策略/ }).getAttribute("href")).toBe(
      "/research/strategy-validation",
    );
    expect(screen.queryByRole("heading", { name: "暂无研究待办" })).toBeNull();
  });

  it("研究概览没有市场规则时提示先补齐基础口径", async () => {
    apiMocks.fetchNewsArticles.mockResolvedValue([]);
    apiMocks.fetchSignals.mockResolvedValue([]);
    updateResearchOverview({
      markets: [],
      news_articles: [],
      signals: [],
    });

    render(<ResearchCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("link", { name: /尚未配置市场规则/ })).toBeTruthy();
    });

    expect(
      screen.getByText(
        "缺少市场、交易日历和交易规则口径，先补齐基础规则，再确认回测区间和信号是否可交易。",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: /尚未配置市场规则/ }).getAttribute("href")).toBe(
      "/research/market-rules",
    );
  });

  it("市场规则页面只展示市场、交易时段、交易日历和规则", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="market-rules" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "市场规则" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(await screen.findByText("中国 A 股")).toBeTruthy();
    expect(await screen.findByText("09:30-11:30")).toBeTruthy();
    expect(screen.getByText("2026-05-15")).toBeTruthy();
    expect(screen.getAllByText("每手股数").length).toBeGreaterThan(0);
    expect(screen.getByText("每手股数: 100")).toBeTruthy();
    expect(screen.queryByText("lot_size")).toBeNull();
    expect(screen.queryByRole("heading", { name: "标的画像" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "研究概览" })).toBeNull();
  });

  it("市场规则页面为空时引导补齐市场基础数据", async () => {
    apiMocks.fetchMarketCalendar.mockResolvedValue([]);
    apiMocks.fetchMarketRules.mockResolvedValue([]);
    apiMocks.fetchMarketSessions.mockResolvedValue([]);
    updateResearchOverview({
      markets: [],
      instruments: {
        items: [],
        total: 0,
        limit: 8,
        offset: 0,
        has_next: false,
      },
    });

    render(<ResearchCenter accessToken="access-token" workspace="market-rules" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "尚未配置市场" })).toBeTruthy();
    });

    const marketState = screen
      .getByRole("heading", { name: "尚未配置市场" })
      .closest('[data-slot="empty"]');
    expect(marketState).toBeTruthy();
    expect(
      within(marketState as HTMLElement).getByText(
        "尚未配置市场。先同步市场、交易所、币种和时区，否则研究筛选、回测区间和下单日历会缺少共同口径。",
      ),
    ).toBeTruthy();
    expect(
      within(marketState as HTMLElement)
        .getByRole("link", { name: "同步市场基础数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(marketState as HTMLElement)
        .getByRole("link", { name: "查看数据项" })
        .getAttribute("href"),
    ).toBe("/data/items");

    const scheduleState = screen
      .getByRole("heading", { name: "暂无交易日程" })
      .closest('[data-slot="empty"]');
    expect(scheduleState).toBeTruthy();
    expect(
      within(scheduleState as HTMLElement).getByText(
        "暂无交易日程记录。先同步交易时段和交易日历，再检查候选标的是否能按有效交易日生成信号。",
      ),
    ).toBeTruthy();
    expect(
      within(scheduleState as HTMLElement)
        .getByRole("link", { name: "同步交易日历" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(scheduleState as HTMLElement)
        .getByRole("link", { name: "查看标的范围" })
        .getAttribute("href"),
    ).toBe("/research/instrument-pool");

    const ruleState = screen
      .getByRole("heading", { name: "暂无生效市场规则" })
      .closest('[data-slot="empty"]');
    expect(ruleState).toBeTruthy();
    expect(
      within(ruleState as HTMLElement).getByText(
        "暂无生效市场规则。先补齐涨跌停、交易单位和价格步长等规则，再回到策略验证确认回测口径。",
      ),
    ).toBeTruthy();
    expect(
      within(ruleState as HTMLElement)
        .getByRole("link", { name: "同步规则数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(ruleState as HTMLElement)
        .getByRole("link", { name: "查看策略验证" })
        .getAttribute("href"),
    ).toBe("/research/strategy-validation");

    expect(screen.queryByText("暂无数据")).toBeNull();
  });

  it("标的管理页面只承载标的画像、候选标的和观察清单", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="instrument-pool" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "标的管理" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getAllByText("600000.SS").length).toBeGreaterThan(0);
    expect(screen.getAllByText("浦发银行").length).toBeGreaterThan(0);
    expect(await screen.findAllByText("数据正常：2026-05-15")).toHaveLength(2);
    expect(screen.getByText("上市")).toBeTruthy();
    expect(screen.queryByText("listed")).toBeNull();
    expect(screen.getByText("核心观察")).toBeTruthy();
    expect(screen.queryByText("浦发银行发布经营公告")).toBeNull();
    expect(screen.queryByText("突破近 20 日高点。")).toBeNull();

    fireEvent.change(screen.getByLabelText("标的代码"), { target: { value: "000001.SZ" } });
    fireEvent.click(screen.getByRole("button", { name: "定位标的" }));

    await waitFor(() => {
      expect(apiMocks.fetchInstrumentProfile).toHaveBeenLastCalledWith(
        "access-token",
        "CN",
        "000001.SZ",
      );
    });
  });

  it("标的画像缺少日 K 时使用统一空态提示", async () => {
    apiMocks.fetchInstrumentProfile.mockResolvedValue({
      ...profile,
      daily_bars: [],
    });

    render(<ResearchCenter accessToken="access-token" workspace="instrument-pool" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无日 K 数据" })).toBeTruthy();
    });

    expect(
      screen.getByText(
        "暂无日 K 数据。先同步行情数据，确认复权、停牌和成交量完整后，再回到标的画像判断近期趋势。",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "同步行情数据" }).getAttribute("href")).toBe(
      "/data/runs",
    );
    expect(screen.getByRole("link", { name: "查看数据项" }).getAttribute("href")).toBe(
      "/data/items",
    );
  });

  it("标的范围为空时引导同步证券主数据并回到候选标的", async () => {
    updateResearchOverview({
      instruments: {
        items: [],
        total: 0,
        limit: 8,
        offset: 0,
        has_next: false,
      },
      watchlists: [],
    });

    render(<ResearchCenter accessToken="access-token" workspace="instrument-pool" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无候选标的" })).toBeTruthy();
    });

    const waitingProfileState = screen
      .getByRole("heading", { name: "等待选择" })
      .closest('[data-slot="empty"]');
    expect(waitingProfileState).toBeTruthy();
    expect(
      screen.getByText(
        "尚未选择研究标的。先输入市场和代码定位标的；如果候选池为空，先同步证券主数据。",
      ),
    ).toBeTruthy();
    expect(
      within(waitingProfileState as HTMLElement)
        .getByRole("link", { name: "定位标的" })
        .getAttribute("href"),
    ).toBe("#research-symbol");
    expect(
      within(waitingProfileState as HTMLElement)
        .getByRole("link", { name: "查看候选标的" })
        .getAttribute("href"),
    ).toBe("#research-candidate-instruments");
    expect(
      within(waitingProfileState as HTMLElement)
        .getByRole("link", { name: "同步证券主数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");

    const emptyCandidateState = screen
      .getByRole("heading", { name: "暂无候选标的" })
      .closest('[data-slot="empty"]');
    expect(emptyCandidateState).toBeTruthy();
    expect(
      screen.getByText(
        "暂无候选标的。先同步证券主数据形成研究池，再回到标的范围筛选适合低频跟踪的证券。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyCandidateState as HTMLElement)
        .getByRole("link", { name: "同步证券主数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(emptyCandidateState as HTMLElement)
        .getByRole("link", { name: "查看数据项" })
        .getAttribute("href"),
    ).toBe("/data/items");

    const emptyWatchlistState = screen
      .getByRole("heading", { name: "暂无观察清单" })
      .closest('[data-slot="empty"]');
    expect(emptyWatchlistState).toBeTruthy();
    expect(
      screen.getByText(
        "暂无观察清单。先从候选标的挑选需要跟踪的证券，再补充目标价、止损和研究备注，形成可复查的低频观察池。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyWatchlistState as HTMLElement)
        .getByRole("link", { name: "查看候选标的" })
        .getAttribute("href"),
    ).toBe("#research-candidate-instruments");
    expect(
      within(emptyWatchlistState as HTMLElement)
        .getByRole("link", { name: "查看数据项" })
        .getAttribute("href"),
    ).toBe("/data/items");
  });

  it("事件监测页面集中展示新闻公告和关联标的，不混入信号操作", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="event-radar" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "事件监测" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getAllByText("浦发银行发布经营公告").length).toBeGreaterThan(0);
    expect(screen.getByText("资产质量保持稳定。")).toBeTruthy();
    expect(screen.getAllByText("公告事件").length).toBeGreaterThan(0);
    expect(screen.queryByText(/announcement/)).toBeNull();
    expect(screen.getByText("CN / 600000.SS")).toBeTruthy();
    expect(screen.getByText("DataHub 证据")).toBeTruthy();
    expect(screen.getByText("原文已归档")).toBeTruthy();
    expect(screen.getByText("正文已提取")).toBeTruthy();
    expect(screen.getByText(/提取正文：年度报告显示资产质量保持稳定/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "查看原文" }).getAttribute("href")).toBe(
      "https://example.test/announcements/doc-1.pdf",
    );
    expect(screen.queryByRole("link", { name: "生成交易意图" })).toBeNull();

    const eventSearchInput = screen.getByRole("textbox", { name: "检索公告正文" });
    expect(eventSearchInput.getAttribute("id")).toBe("research-event-search");
    expect(eventSearchInput.getAttribute("name")).toBe("research_event_search");
    expect(screen.getByRole("table", { name: "事件影响范围" }).className).toContain(
      "min-w-[720px]",
    );

    fireEvent.change(eventSearchInput, {
      target: { value: "风险管理" },
    });
    fireEvent.click(screen.getByRole("button", { name: "检索证据" }));
    await waitFor(() => {
      expect(apiMocks.fetchNewsArticles).toHaveBeenCalledWith("access-token", {
        market: "CN",
        symbol: "600000.SS",
        limit: 20,
        q: "风险管理",
      });
    });
  });

  it("数据证据页面按标的加载宏观与资金流点时证据", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="data-context" />);

    await waitFor(() => {
      expect(researchApiMocks.fetchResearchDataContext).toHaveBeenCalledWith(
        "access-token",
        { symbol: "600000.SS" },
      );
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getByRole("heading", { name: "数据证据" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "宏观指标证据" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "资金流证据" })).toBeTruthy();
    expect(screen.getByText("cn_cpi")).toBeTruthy();
    expect(screen.getByText("nt_val: 102.3；yoy: 0.6")).toBeTruthy();
    expect(screen.getByText("2 个版本")).toBeTruthy();
    expect(screen.getByText("net_mf_amount: 1200.5")).toBeTruthy();
    expect(
      screen.getByText(
        "宏观与资金流数据存在 1 个开放质量问题，研究判断前应先核对 DataHub。",
      ),
    ).toBeTruthy();
  });

  it("事件监测为空时提示同步事件数据", async () => {
    apiMocks.fetchNewsArticles.mockResolvedValue([]);
    updateResearchOverview({ news_articles: [] });

    render(<ResearchCenter accessToken="access-token" workspace="event-radar" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无事件线索" })).toBeTruthy();
    });

    const emptyEventState = screen
      .getByRole("heading", { name: "暂无事件线索" })
      .closest('[data-slot="empty"]');
    expect(emptyEventState).toBeTruthy();
    expect(
      within(emptyEventState as HTMLElement).getByText(
        "暂无事件线索。先同步公告和新闻，再把高重要性事件关联到观察标的，避免研究只看价格不看催化。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyEventState as HTMLElement)
        .getByRole("link", { name: "同步事件数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(emptyEventState as HTMLElement)
        .getByRole("link", { name: "管理标的范围" })
        .getAttribute("href"),
    ).toBe("/research/instrument-pool");
    const emptyImpactState = screen
      .getByRole("heading", { name: "暂无事件影响范围" })
      .closest('[data-slot="empty"]');
    expect(emptyImpactState).toBeTruthy();
    expect(
      within(emptyImpactState as HTMLElement).getByText(
        "暂无事件影响范围记录。先确认事件是否关联到候选标的，再回到标的管理维护观察池。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyImpactState as HTMLElement)
        .getByRole("link", { name: "同步事件数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(emptyImpactState as HTMLElement)
        .getByRole("link", { name: "管理标的范围" })
        .getAttribute("href"),
    ).toBe("/research/instrument-pool");
  });

  it("信号管理集中展示可行动信号，并保留进入交易的动作", async () => {
    render(
      <ResearchCenter
        accessToken="access-token"
        initialSignalId="signal-1"
        workspace="signal-desk"
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "信号管理" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getByText("突破近 20 日高点。")).toBeTruthy();
    expect(screen.getByText("当前待确认")).toBeTruthy();
    expect(screen.getAllByText("买入").length).toBeGreaterThan(0);
    expect(screen.getByText("72.00%")).toBeTruthy();
    expect(screen.getByText("参数完整：买入 600000.SS · 1,000 股 · 限价 10.50")).toBeTruthy();
    const draftHref = screen.getByRole("link", { name: "生成交易意图" }).getAttribute("href");
    expect(draftHref).toContain("/trading/plans?");
    expect(draftHref).toContain("source_type=signal");
    expect(draftHref).toContain("source_id=signal-1");
    expect(draftHref).toContain("market=CN");
    expect(draftHref).toContain("symbol=600000.SS");
    expect(draftHref).toContain("side=buy");
    expect(draftHref).toContain("quantity=1000");
    expect(draftHref).toContain("limit_price=10.50");
    expect(screen.queryByText("浦发银行发布经营公告")).toBeNull();
  });

  it("信号深链指向非默认标的时仍展示并标记目标信号", async () => {
    const targetSignal = {
      ...signal,
      id: "signal-target",
      symbol: "000001.SZ",
      reason: "交易总览带来的信号需要确认。",
      details: {
        suggested_limit_price: "16.20",
        suggested_quantity: "500",
      },
    };
    const defaultSignal = {
      ...signal,
      id: "signal-default",
      reason: "默认标的信号。",
    };
    apiMocks.fetchSignals.mockImplementation((_accessToken: string, params?: { symbol?: string }) =>
      Promise.resolve(params?.symbol ? [defaultSignal] : [targetSignal, defaultSignal]),
    );
    updateResearchOverview({ signals: [targetSignal, defaultSignal] });

    render(
      <ResearchCenter
        accessToken="access-token"
        initialSignalId="signal-target"
        workspace="signal-desk"
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "信号管理" })).toBeTruthy();
    });

    expect(screen.getByText("交易总览带来的信号需要确认。")).toBeTruthy();
    expect(screen.getAllByText("000001.SZ").length).toBeGreaterThan(0);
    expect(screen.getByText("当前待确认")).toBeTruthy();
    expect(screen.getByText("参数完整：买入 000001.SZ · 500 股 · 限价 16.20")).toBeTruthy();
  });

  it("信号深链目标不在活跃信号窗口时由聚合接口补入目标信号", async () => {
    const targetSignal = {
      ...signal,
      id: "signal-target",
      symbol: "000001.SZ",
      reason: "分页外的交易信号需要确认。",
      details: {
        suggested_limit_price: "16.20",
        suggested_quantity: "500",
      },
    };
    const defaultSignal = {
      ...signal,
      id: "signal-default",
      reason: "默认活跃信号。",
    };
    apiMocks.fetchSignals.mockResolvedValue([defaultSignal]);
    researchApiMocks.fetchResearchOverview.mockImplementation(
      async (_accessToken: string, params?: { highlightedSignalId?: string | null }) => ({
        ...researchOverview,
        signals:
          params?.highlightedSignalId === "signal-target"
            ? [targetSignal, defaultSignal]
            : [defaultSignal],
      }),
    );

    render(
      <ResearchCenter
        accessToken="access-token"
        initialSignalId="signal-target"
        workspace="signal-desk"
      />,
    );

    await waitFor(() => {
      expect(researchApiMocks.fetchResearchOverview).toHaveBeenCalledWith("access-token", {
        highlightedSignalId: "signal-target",
      });
    });

    expect(await screen.findByText("分页外的交易信号需要确认。")).toBeTruthy();
    expect(screen.getByText("当前待确认")).toBeTruthy();
    expect(screen.getByText("参数完整：买入 000001.SZ · 500 股 · 限价 16.20")).toBeTruthy();
  });

  it("信号管理为空时提示回到策略验证补充信号依据", async () => {
    apiMocks.fetchSignals.mockResolvedValue([]);
    updateResearchOverview({ signals: [] });

    render(<ResearchCenter accessToken="access-token" workspace="signal-desk" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无信号触发依据" })).toBeTruthy();
    });

    const emptySignalQueueState = screen
      .getByRole("heading", { name: "暂无待处理策略信号" })
      .closest('[data-slot="empty"]');
    expect(emptySignalQueueState).toBeTruthy();
    expect(
      within(emptySignalQueueState as HTMLElement).getByText(
        "暂无待处理策略信号。先回到策略验证确认最近运行与回测结果，再决定是否生成交易意图。",
      ),
    ).toBeTruthy();
    const signalQueueActions = within(emptySignalQueueState as HTMLElement).getByRole("group", {
      name: "待处理策略信号恢复路径",
    });
    expect(
      within(signalQueueActions)
        .getByRole("link", { name: "查看策略验证" })
        .getAttribute("href"),
    ).toBe("/research/strategy-validation");
    expect(
      within(signalQueueActions)
        .getByRole("link", { name: "管理标的范围" })
        .getAttribute("href"),
    ).toBe("/research/instrument-pool");

    const emptySignalEvidenceState = screen
      .getByRole("heading", { name: "暂无信号触发依据" })
      .closest('[data-slot="empty"]');
    expect(emptySignalEvidenceState).toBeTruthy();
    expect(
      within(emptySignalEvidenceState as HTMLElement).getByText(
        "暂无信号触发依据。先补齐策略运行、行情窗口和候选标的，确保每个信号都有可复查的触发原因。",
      ),
    ).toBeTruthy();
    expect(
      within(emptySignalEvidenceState as HTMLElement)
        .getByRole("link", { name: "查看策略验证" })
        .getAttribute("href"),
    ).toBe("/research/strategy-validation");
    expect(
      within(emptySignalEvidenceState as HTMLElement)
        .getByRole("link", { name: "管理标的范围" })
        .getAttribute("href"),
    ).toBe("/research/instrument-pool");
  });

  it("信号缺少建议数量或限价时提示补充交易参数", async () => {
    apiMocks.fetchSignals.mockResolvedValue([
      {
        ...signal,
        details: {},
      },
    ]);

    render(<ResearchCenter accessToken="access-token" workspace="signal-desk" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "信号管理" })).toBeTruthy();
    });

    await waitFor(() => {
      expect(screen.getByText("缺少数量和限价")).toBeTruthy();
    });
    expect(screen.queryByRole("link", { name: "生成交易意图" })).toBeNull();
    const draftHref = screen.getByRole("link", { name: "补充交易参数" }).getAttribute("href");
    expect(draftHref).toContain("/trading/plans?");
    expect(draftHref).toContain("source_type=signal");
    expect(draftHref).toContain("source_id=signal-1");
    expect(draftHref).toContain("market=CN");
    expect(draftHref).toContain("symbol=600000.SS");
    expect(draftHref).toContain("side=buy");
    expect(draftHref).not.toContain("quantity=");
    expect(draftHref).not.toContain("limit_price=");
  });

  it("策略验证页面集中展示策略版本、运行和最近回测，不混入信号队列", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "策略验证" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getAllByText("simple_momentum").length).toBeGreaterThan(0);
    expect(screen.getByText("版本 v1")).toBeTruthy();
    const strategyVersionEvidence = screen
      .getAllByText("版本")
      .find((element) => element.tagName === "DT");
    expect(strategyVersionEvidence?.closest("div")?.className).toContain("bg-muted/20");
    expect(screen.getByText("阈值").closest("dl")?.className).toContain("gap-2");
    expect(screen.getByText(/每日信号生成/)).toBeTruthy();
    expect(screen.queryByText(/daily_signal/)).toBeNull();
    expect(screen.getByText("生成 1 条信号。")).toBeTruthy();
    expect(screen.getByText("总收益率 10.00%")).toBeTruthy();
    expect(screen.queryByText("突破近 20 日高点。")).toBeNull();

    openSelect("策略");
    fireEvent.click(await screen.findByRole("option", { name: "simple_momentum · 简单动量" }));

    expect(apiMocks.fetchSignals).not.toHaveBeenCalled();
    expect(apiMocks.fetchInstrumentProfile).not.toHaveBeenCalled();
    expect(apiMocks.fetchNewsArticles).not.toHaveBeenCalled();
  });

  it("策略验证页面提供 Python 量化研发工作台并可使用数据项发起即时回测", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Python 量化研发工作台" })).toBeTruthy();
    });

    expect(screen.getByLabelText("Python 策略代码")).toBeTruthy();
    expect(screen.getByText("数据项导入")).toBeTruthy();
    expect(screen.getAllByText(/from wealthquant import history/).length).toBeGreaterThan(0);
    expect(screen.getByText("llm_announcement_factors")).toBeTruthy();
    expect(screen.getAllByText(/sentiment_score/).length).toBeGreaterThan(0);
    expect(screen.getByText(/import pandas as pd/)).toBeTruthy();
    expect(screen.getByText(/import numpy as np/)).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "检查 LLM 因子数据项" }).getAttribute("href"),
    ).toBe("/data/items?dataset=llm_announcement_factors");
    expect(
      (screen.getByRole("textbox", { name: "市场" }) as HTMLInputElement).value,
    ).toBe("CN");
    expect((screen.getByLabelText("标的") as HTMLInputElement).value).toBe("600000.SS");

    fireEvent.click(screen.getByRole("button", { name: "运行 Python 回测" }));

    await waitFor(() => {
      expect(apiMocks.createPythonBacktestJob).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          data_items: ["cn_a_daily_bars", "llm_announcement_factors"],
          initial_cash: "100000",
          market: "CN",
          symbols: ["600000.SS"],
        }),
      );
    });
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain(
      "order_target_value",
    );
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain(
      "attribute_history",
    );
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain(
      "get_current_data",
    );
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain("llm_factor");
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain("llm_sentiment");
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain("llm_risk");
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain("run_weekly");
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain("run_monthly");
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain(
      'set_benchmark("000300.SH")',
    );
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain(
      "set_commission",
    );
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain(
      "set_slippage",
    );
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain(
      "after_trading_end",
    );
    expect(apiMocks.createPythonBacktestJob.mock.calls[0][1].code).toContain(
      "context.portfolio.total_value",
    );
    expect(screen.getByText("Python 回测完成，交易 1 笔，最终权益 110000。")).toBeTruthy();
    expect(screen.getByText("总收益率 10.00%")).toBeTruthy();
    expect(screen.getByText("年化收益")).toBeTruthy();
    expect(screen.getByText("36.00%")).toBeTruthy();
    expect(screen.getByText("Sharpe")).toBeTruthy();
    expect(screen.getByText("1.42")).toBeTruthy();
    expect(screen.getByText("胜率")).toBeTruthy();
    expect(screen.getByText("67.00%")).toBeTruthy();
    expect(screen.getByText("Calmar")).toBeTruthy();
    expect(screen.getByText("7.2")).toBeTruthy();
    expect(screen.getByText("收益回撤比")).toBeTruthy();
    expect(screen.getByText("2")).toBeTruthy();
    expect(screen.getByText("日 VaR 95%")).toBeTruthy();
    expect(screen.getByText("1.20%")).toBeTruthy();
    expect(screen.getByText("日 CVaR 95%")).toBeTruthy();
    expect(screen.getByText("1.80%")).toBeTruthy();
    expect(screen.getByText("最大暴露")).toBeTruthy();
    expect(screen.getByText("98.00%")).toBeTruthy();
    expect(screen.getByText("日均换手")).toBeTruthy();
    expect(screen.getByText("41.00%")).toBeTruthy();
    expect(screen.getByText("总手续费")).toBeTruthy();
    expect(screen.getAllByText("1.0050").length).toBeGreaterThan(0);
    expect(screen.getByText("基准")).toBeTruthy();
    expect(screen.getByText("000300.SH")).toBeTruthy();
    expect(screen.getByText("基准收益")).toBeTruthy();
    expect(screen.getByText("0.50%")).toBeTruthy();
    expect(screen.getByText("超额收益")).toBeTruthy();
    expect(screen.getByText("9.50%")).toBeTruthy();
    expect(screen.getByText("信息比率")).toBeTruthy();
    expect(screen.getByText("1.88")).toBeTruthy();
    expect(screen.getByText("Beta")).toBeTruthy();
    expect(screen.getByText("0.72")).toBeTruthy();
    expect(
      screen.getByRole("img", {
        name: "策略累计收益、正式基准、水下回撤、市场暴露与交易点位",
      }),
    ).toBeTruthy();
    expect(
      screen.getByRole("img", { name: "策略月度收益热力图" }),
    ).toBeTruthy();
    expect(screen.getByText("数据依赖核验")).toBeTruthy();
    expect(screen.getAllByText("cn_a_daily_bars").length).toBeGreaterThan(0);
    expect(screen.getAllByText("llm_announcement_factors").length).toBeGreaterThan(0);
    expect(screen.getByText("可用")).toBeTruthy();
    expect(screen.getByText("缺失")).toBeTruthy();
    expect(screen.getByRole("link", { name: "查看 LLM 因子记录" }).getAttribute("href")).toBe(
      "/data/items?dataset=llm_announcement_factors",
    );
    expect(screen.getByText("交易明细")).toBeTruthy();
    expect(screen.getByText("买入")).toBeTruthy();
    expect(screen.getByText("100")).toBeTruthy();
    expect(screen.getByText("1020.00")).toBeTruthy();
    expect(screen.getByText("滑点 bps")).toBeTruthy();
    expect(screen.getByText("50")).toBeTruthy();
    expect(screen.getByText("python_order_target_percent")).toBeTruthy();
    expect(screen.getByText("策略记录")).toBeTruthy();
    expect(screen.getByText("history_count: 2, llm_score: 0.91")).toBeTruthy();
  });

  it("正式研究运行通过质量门禁后可填写说明并批准", async () => {
    apiMocks.fetchJobs.mockResolvedValue([
      {
        ...completedResearchJob("python_backtest", pythonBacktest),
        domain_run_id: "research-run-1",
      },
    ]);

    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    expect((await screen.findAllByText("质量门禁通过")).length).toBeGreaterThan(0);
    expect(screen.getByText(/正式研究记录 research/)).toBeTruthy();
    fireEvent.click(screen.getAllByRole("button", { name: "批准" })[0]);
    expect(screen.getByRole("heading", { name: "批准研究运行" })).toBeTruthy();

    fireEvent.change(screen.getByLabelText("复核说明（可选）"), {
      target: { value: "已核对数据与费用模型" },
    });
    fireEvent.click(screen.getByRole("button", { name: "确认提交" }));

    await waitFor(() => {
      expect(apiMocks.reviewResearchRun).toHaveBeenCalledWith(
        "access-token",
        "research-run-1",
        {
          review_status: "approved",
          note: "已核对数据与费用模型",
          expected_review_version: 0,
        },
      );
    });
    await waitFor(() => {
      expect(
        screen.getByText(/最近研究任务/).closest('[role="alert"]')?.textContent,
      ).toContain("复核说明：已核对数据与费用模型");
      expect(
        screen.getAllByRole("button", { name: "重新打开复核" }).length,
      ).toBeGreaterThan(0);
    });
    fireEvent.click(
      screen.getAllByRole("button", { name: "发布因子模型" })[0],
    );
    expect(
      screen.getByRole("heading", { name: "发布正式因子模型" }),
    ).toBeTruthy();
    expect(
      (screen.getByLabelText("载荷日期") as HTMLButtonElement).textContent,
    ).toContain("2026-05-15");
    fireEvent.click(screen.getByRole("button", { name: "确认发布" }));
    await waitFor(() => {
      expect(apiMocks.publishFactorModelRelease).toHaveBeenCalledWith(
        "access-token",
        "research-run-1",
        {
          name: "Python 动量验证 因子模型",
          version: "v1",
          as_of: "2026-05-15",
        },
      );
    });
    expect(await screen.findAllByText("因子模型已发布")).not.toHaveLength(0);
    expect(screen.getAllByText(/国家\/地区 · 单一类别/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/盈利能力 · 已启用/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/杠杆 · 已启用/).length).toBeGreaterThan(0);
  });

  it("正式研究历史可校验并查看快照清单和执行日志", async () => {
    apiMocks.fetchJobs.mockResolvedValue([
      {
        ...completedResearchJob("python_backtest", pythonBacktest),
        domain_run_id: "research-run-1",
      },
    ]);

    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    const manifestButton = await screen.findByRole("button", {
      name: /查看 .* 快照清单/,
    });
    fireEvent.click(manifestButton);

    expect(
      await screen.findByRole("heading", { name: /快照清单/ }),
    ).toBeTruthy();
    await waitFor(() => {
      expect(apiMocks.fetchResearchArtifactJson).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({ id: "artifact-manifest-1" }),
      );
    });
    expect(screen.getByText(/dataset_snapshot_sha256/)).toBeTruthy();
    fireEvent.click(screen.getAllByRole("button", { name: "关闭" })[0]);

    fireEvent.click(
      screen.getByRole("button", { name: /查看 .* 执行日志/ }),
    );
    expect(
      await screen.findByRole("heading", { name: /执行日志/ }),
    ).toBeTruthy();
    expect(await screen.findByText(/策略日志已捕获/)).toBeTruthy();
  });

  it("统一研究历史合并旧引擎记录并明确公共只读语义", async () => {
    apiMocks.fetchResearchHistory.mockResolvedValue([
      {
        id: "legacy-backtest-1",
        source_type: "legacy",
        job_run_id: null,
        run_type: "legacy_backtest",
        name: "历史事件引擎回测",
        status: "completed",
        review_status: null,
        quality_status: "unknown",
        quality_policy_version: null,
        engine: "deterministic_v1",
        market: "CN",
        universe: { symbols: ["600000.SS"] },
        start_date: "2026-01-01",
        end_date: "2026-05-15",
        metrics: {
          total_return: "0.10",
          max_drawdown: "0.05",
          sharpe_ratio: "1.2",
        },
        summary: "旧引擎历史结果。",
        environment_hash: null,
        artifact_count: 0,
        review_supported: false,
        is_shared_legacy: true,
        created_at: "2026-05-15T15:01:00Z",
      },
    ]);

    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    expect(
      await screen.findByRole("heading", { name: "统一研究历史" }),
    ).toBeTruthy();
    expect(screen.getByText("历史事件引擎回测")).toBeTruthy();
    expect(screen.getByText("迁移前公共只读记录")).toBeTruthy();
    expect(screen.getByText("旧引擎只读")).toBeTruthy();
    expect(screen.getByText("旧引擎未执行正式质量门禁")).toBeTruthy();
  });

  it("研究任务运行期间展示统一状态并暂停其它提交", async () => {
    let finishBacktest:
      | ((value: ReturnType<typeof completedResearchJob>) => void)
      | undefined;
    apiMocks.createPythonBacktestJob.mockImplementationOnce(
      () =>
        new Promise<ReturnType<typeof completedResearchJob>>((resolve) => {
          finishBacktest = resolve;
        }),
    );

    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Python 量化研发工作台" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "运行 Python 回测" }));

    await waitFor(() => {
      expect(screen.getByText("处理中")).toBeTruthy();
    });
    expect(
      screen.getByText(
        "Python 回测正在运行。任务完成前已暂停其它研究提交，避免重复运行和结果覆盖。",
      ),
    ).toBeTruthy();
    expect(
      (screen.getByRole("button", { name: "正在运行..." }) as HTMLButtonElement).disabled,
    ).toBe(true);
    expect(
      (screen.getByRole("button", { name: "保存策略版本" }) as HTMLButtonElement).disabled,
    ).toBe(true);
    expect(
      (screen.getByRole("button", { name: "扫描参数" }) as HTMLButtonElement).disabled,
    ).toBe(true);

    finishBacktest?.(completedResearchJob("python_backtest", pythonBacktest));

    await waitFor(() => {
      expect(screen.queryByText("处理中")).toBeNull();
    });
    expect(
      (screen.getByRole("button", { name: "运行 Python 回测" }) as HTMLButtonElement).disabled,
    ).toBe(false);
  });

  it("Python 回测缺少行情依赖时直接提供同步数据的恢复入口", async () => {
    apiMocks.createPythonBacktestJob.mockResolvedValueOnce(
      completedResearchJob("python_backtest", {
        ...pythonBacktest,
      data_dependencies: [
        {
          data_item_code: "cn_a_daily_bars",
          status: "missing",
          record_count: 0,
          latest_observed_at: null,
          coverage: { by_symbol: { "600000.SS": 0 }, missing_symbols: ["600000.SS"] },
          message: "请先同步或导入 cn_a_daily_bars，再运行依赖该数据项的 Python 策略。",
        },
        {
          data_item_code: "llm_announcement_factors",
          status: "missing",
          record_count: 0,
          latest_observed_at: null,
          coverage: { by_symbol: { "600000.SS": 0 }, missing_symbols: ["600000.SS"] },
          message: "请先同步或导入 llm_announcement_factors，再运行依赖该数据项的 Python 策略。",
        },
        ],
      }),
    );

    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Python 量化研发工作台" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "运行 Python 回测" }));

    await waitFor(() => {
      expect(screen.getByText("数据依赖核验")).toBeTruthy();
    });

    expect(screen.getByRole("button", { name: "同步行情数据" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "查看 LLM 因子记录" }).getAttribute("href")).toBe(
      "/data/items?dataset=llm_announcement_factors",
    );
    expect(screen.queryByRole("link", { name: "检查数据项" })).toBeNull();
  });

  it("Python 回测缺少行情依赖时可以在研究页直接触发行情同步任务", async () => {
    apiMocks.createPythonBacktestJob.mockResolvedValueOnce(
      completedResearchJob("python_backtest", {
        ...pythonBacktest,
      data_dependencies: [
        {
          data_item_code: "cn_a_daily_bars",
          status: "missing",
          record_count: 0,
          latest_observed_at: null,
          coverage: { by_symbol: { "600000.SS": 0 }, missing_symbols: ["600000.SS"] },
          message: "请先同步或导入 cn_a_daily_bars，再运行依赖该数据项的 Python 策略。",
        },
        ],
      }),
    );

    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Python 量化研发工作台" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "运行 Python 回测" }));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "同步行情数据" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "同步行情数据" }));

    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenCalledWith("access-token", {
        job_code: "manual_cn_a_daily_bars_sync",
        provider_code: "tushare",
        dataset: "cn_a_daily_bars",
        market: "CN_A",
        symbols: ["600000.SH"],
        job_type: "manual_sync",
        execute_now: true,
        params: {
          start: "2026-01-01",
          end: "2026-05-15",
        },
      });
    });
    expect(
      screen.getByText(
        "行情同步任务完成：读取 2 条，新增 1 条，更新 1 条。请重新运行 Python 回测刷新数据依赖核验。",
      ),
    ).toBeTruthy();
  });

  it("行情同步完成后可以就地重新运行 Python 回测刷新依赖核验", async () => {
    apiMocks.createPythonBacktestJob
      .mockResolvedValueOnce(
        completedResearchJob("python_backtest", {
          ...pythonBacktest,
        data_dependencies: [
          {
            data_item_code: "cn_a_daily_bars",
            status: "missing",
            record_count: 0,
            latest_observed_at: null,
            coverage: { by_symbol: { "600000.SS": 0 }, missing_symbols: ["600000.SS"] },
            message: "请先同步或导入 cn_a_daily_bars，再运行依赖该数据项的 Python 策略。",
          },
          ],
        }),
      )
      .mockResolvedValueOnce(
        completedResearchJob("python_backtest", {
          ...pythonBacktest,
        summary: "Python 回测完成，交易 1 笔，最终权益 100500.0000。",
        data_dependencies: [
          {
            data_item_code: "cn_a_daily_bars",
            status: "ready",
            record_count: 85,
            latest_observed_at: "2026-05-15",
            coverage: { by_symbol: { "600000.SS": 85 }, missing_symbols: [] },
            message: "A 股日 K 数据覆盖当前回测标的。",
          },
          ],
        }),
      );

    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Python 量化研发工作台" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "运行 Python 回测" }));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "同步行情数据" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "同步行情数据" }));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "重新运行回测" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "重新运行回测" }));

    await waitFor(() => {
      expect(apiMocks.createPythonBacktestJob).toHaveBeenCalledTimes(2);
    });
    expect(screen.getByText("Python 回测完成，交易 1 笔，最终权益 100500.0000。")).toBeTruthy();
    expect(screen.getByText("可用")).toBeTruthy();
    expect(screen.queryByText(/请重新运行 Python 回测刷新数据依赖核验/)).toBeNull();
  });

  it("Python 量化研发工作台可以编辑策略参数并扫描候选组合", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Python 量化研发工作台" })).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("策略参数"), {
      target: { value: '{"lookback":2,"target_weight":0.3}' },
    });
    fireEvent.change(screen.getByLabelText("参数扫描网格"), {
      target: { value: '{"target_weight":[0.3,1.0]}' },
    });

    fireEvent.click(screen.getByRole("button", { name: "运行 Python 回测" }));

    await waitFor(() => {
      expect(apiMocks.createPythonBacktestJob).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          parameters: { lookback: 2, target_weight: 0.3 },
        }),
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "扫描参数" }));

    await waitFor(() => {
      expect(apiMocks.createPythonParameterScanJob).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          parameter_grid: { target_weight: [0.3, 1.0] },
          parameters: { lookback: 2, target_weight: 0.3 },
          sort_metric: "total_return",
        }),
      );
    });
    expect(screen.getByText("参数扫描结果")).toBeTruthy();
    expect(screen.getByText("参数扫描完成，共验证 2 组参数。")).toBeTruthy();
    expect(screen.getByText("最优参数")).toBeTruthy();
    expect(screen.getAllByText(/target_weight: 1/).length).toBeGreaterThan(0);
    expect(screen.getByText("Rank 1")).toBeTruthy();
    expect(screen.getByText("Rank 2")).toBeTruthy();
    expect(
      screen.getByRole("img", { name: "参数候选总收益率比较图" }),
    ).toBeTruthy();
  });

  it("Python 量化研发工作台载入双路径模板并执行向量化快速扫描", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Python 量化研发工作台" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "载入双路径模板" }));
    expect(
      (screen.getByLabelText("Python 策略代码") as HTMLTextAreaElement).value,
    ).toContain("def build_target_weights(data, parameters):");
    expect(
      (screen.getByLabelText("Python 策略代码") as HTMLTextAreaElement).value,
    ).toContain('run_weekly(rebalance, weekday=1, time="close")');

    fireEvent.change(screen.getByLabelText("精确复排数量"), {
      target: { value: "5" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "向量化快速扫描" }),
    );

    await waitFor(() => {
      expect(apiMocks.createPythonVectorizedScanJob).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          shortlist_size: 5,
          parameters: { slow_window: 40, target_weight: 1 },
          parameter_grid: {
            slow_window: [40, 60, 90],
            target_weight: [0.8, 1],
          },
        }),
      );
    });
    expect(screen.getByText("纯目标权重快速扫描")).toBeTruthy();
    expect(screen.getByText("双路径契约通过")).toBeTruthy();
    expect(screen.getByText("全样本快速扫描不具备晋级资格。", { exact: false })).toBeTruthy();
    expect(screen.getByText("90 / 90")).toBeTruthy();
    expect(screen.getByText("4 / 4")).toBeTruthy();
  });

  it("Python 量化研发工作台执行样本外滚动验收并展示成本压力证据", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Python 量化研发工作台" })).toBeTruthy();
    });
    expect((screen.getByLabelText("训练窗口（交易日）") as HTMLInputElement).value).toBe(
      "252",
    );
    expect((screen.getByLabelText("样本外窗口（交易日）") as HTMLInputElement).value).toBe(
      "63",
    );

    fireEvent.click(screen.getByRole("button", { name: "运行滚动验收" }));

    await waitFor(() => {
      expect(apiMocks.createPythonStrategyValidationJob).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          training_days: 252,
          test_days: 63,
          step_days: 63,
          minimum_folds: 3,
          anchored_training: false,
          cost_multipliers: [1, 1.5, 2],
          parameter_grid: { target_weight: [0.3, 0.6, 1] },
        }),
      );
    });
    expect(screen.getByText("样本外滚动验收")).toBeTruthy();
    expect(screen.getByText("验收通过")).toBeTruthy();
    expect(screen.getAllByText("18.00%").length).toBeGreaterThan(0);
    expect(screen.getByText("11.00%")).toBeTruthy();
    expect(screen.getByText("66.67%")).toBeTruthy();
    expect(screen.getByText("2x")).toBeTruthy();
    expect(screen.getByText("Fold 3")).toBeTruthy();
    expect(screen.getByText("双引擎一致性")).toBeTruthy();
    expect(screen.getByText("一致性通过")).toBeTruthy();
    expect(
      screen.getByText(/vectorbt-order-replay-v1 · vectorbt 1.1.0/),
    ).toBeTruthy();
    expect(screen.getByText("0.0004 bps")).toBeTruthy();
    expect(screen.getAllByText("订单核对").length).toBeGreaterThan(0);
    expect(
      screen.getByRole("img", {
        name: "样本外 Fold 与成本压力收益比较图",
      }),
    ).toBeTruthy();
    expect(
      screen.getByText(/不会把全样本最优参数或重叠训练收益计入样本外绩效/),
    ).toBeTruthy();
  });

  it("Python 量化研发工作台可以保存策略源码版本，便于后续复用和审计", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Python 量化研发工作台" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "保存策略版本" }));

    await waitFor(() => {
      expect(apiMocks.createPythonStrategy).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          code: "python_research_strategy",
          name: "Python 研究策略",
          version: "v1",
          data_items: ["cn_a_daily_bars", "llm_announcement_factors"],
          parameters: { lookback: 2, target_weight: 1 },
        }),
      );
    });
    expect(apiMocks.createPythonStrategy.mock.calls[0][1].source_code).toContain(
      "order_target_value",
    );
    expect(apiMocks.createPythonStrategy.mock.calls[0][1].source_code).toContain(
      "run_weekly",
    );
    expect(apiMocks.createPythonStrategy.mock.calls[0][1].source_code).toContain(
      "run_monthly",
    );
    expect(screen.getByText("已保存策略版本：llm_factor_momentum@v1")).toBeTruthy();
    expect(screen.getByText("运行器 python_research_v1")).toBeTruthy();
  });

  it("策略版本卡片可以检查健康度并通过乐观锁暂停版本", async () => {
    updateResearchOverview({ strategies: [strategy, savedPythonStrategy] });
    apiMocks.fetchStrategies.mockResolvedValue([strategy, savedPythonStrategy]);
    apiMocks.checkStrategyVersionHealth.mockResolvedValue(
      savedPythonStrategy.current_version,
    );
    apiMocks.fetchStrategyVersionHealthChecks.mockResolvedValue([
      {
        id: "health-check-1",
        scan_run_id: "health-scan-1",
        strategy_version_id: "version-python-1",
        policy_version: "personal-strategy-health-v1",
        trigger: "scheduled",
        status: "blocked",
        findings: [
          {
            code: "strategy_validation_expired",
            severity: "blocking",
            message: "样本外验收已超过 180 天，必须使用最新数据重新验证。",
          },
        ],
        lifecycle_status_before: "active",
        lifecycle_status_after: "paused",
        lifecycle_version: 1,
        auto_action: "paused",
        checked_on: "2026-07-19",
        checked_at: "2026-07-19T07:30:00+08:00",
        created_at: "2026-07-19T07:30:00+08:00",
      },
    ]);
    apiMocks.updateStrategyVersionLifecycle.mockResolvedValue({
      ...savedPythonStrategy.current_version,
      lifecycle_status: "paused",
      lifecycle_version: 1,
      lifecycle_reason: "等待最新样本外验收完成。",
      is_active: false,
    });

    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await screen.findByText("LLM 因子动量");
    expect(screen.getByText("已阻断")).toBeTruthy();
    expect(screen.getByText(/Python 策略版本缺少正式晋级证据。/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "重新检查健康度" }));
    await waitFor(() => {
      expect(apiMocks.checkStrategyVersionHealth).toHaveBeenCalledWith(
        "access-token",
        "strategy-python-1",
        "version-python-1",
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "检查历史" }));
    expect(
      await screen.findByRole("heading", { name: "策略健康检查历史" }),
    ).toBeTruthy();
    await waitFor(() => {
      expect(apiMocks.fetchStrategyVersionHealthChecks).toHaveBeenCalledWith(
        "access-token",
        "strategy-python-1",
        "version-python-1",
      );
    });
    expect(screen.getByText("每日扫描")).toBeTruthy();
    expect(screen.getByText("已自动暂停")).toBeTruthy();
    expect(
      screen.getByText(/样本外验收已超过 180 天/),
    ).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "完成查看" }));

    fireEvent.click(screen.getByRole("button", { name: "暂停版本" }));
    expect(screen.getByRole("heading", { name: "暂停策略版本" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("操作原因"), {
      target: { value: "等待最新样本外验收完成。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "确认更新" }));

    await waitFor(() => {
      expect(apiMocks.updateStrategyVersionLifecycle).toHaveBeenCalledWith(
        "access-token",
        "strategy-python-1",
        "version-python-1",
        {
          target_status: "paused",
          reason: "等待最新样本外验收完成。",
          expected_version: 0,
        },
      );
    });
  });

  it("Python 量化研发工作台可以编辑依赖数据项并随回测和保存提交", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Python 量化研发工作台" })).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("依赖数据项"), {
      target: {
        value: "cn_a_daily_bars, llm_announcement_factors\ncustom_llm_alpha\ncustom_llm_alpha",
      },
    });

    fireEvent.click(screen.getByRole("button", { name: "运行 Python 回测" }));

    await waitFor(() => {
      expect(apiMocks.createPythonBacktestJob).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          data_items: ["cn_a_daily_bars", "llm_announcement_factors", "custom_llm_alpha"],
        }),
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "保存策略版本" }));

    await waitFor(() => {
      expect(apiMocks.createPythonStrategy).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          data_items: ["cn_a_daily_bars", "llm_announcement_factors", "custom_llm_alpha"],
        }),
      );
    });
  });

  it("策略验证为空时提示先配置策略并补齐验证证据", async () => {
    updateResearchOverview({
      strategies: [],
      strategy_runs: [],
      backtests: [],
    });

    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "尚未配置策略" })).toBeTruthy();
    });

    const emptyStrategyState = screen
      .getByRole("heading", { name: "尚未配置策略" })
      .closest('[data-slot="empty"]');
    expect(emptyStrategyState).toBeTruthy();
    expect(
      within(emptyStrategyState as HTMLElement).getByText(
        "尚未配置策略。先配置研究数据、市场规则和策略版本，再运行验证形成信号依据。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyStrategyState as HTMLElement)
        .getByRole("link", { name: "配置研究数据" })
        .getAttribute("href"),
    ).toBe("/data/items?dataset=cn_a_daily_bars");
    expect(
      within(emptyStrategyState as HTMLElement)
        .getByRole("link", { name: "查看市场规则" })
        .getAttribute("href"),
    ).toBe("/research/market-rules");
    const emptyRunState = screen
      .getByRole("heading", { name: "暂无策略运行记录" })
      .closest('[data-slot="empty"]');
    expect(emptyRunState).toBeTruthy();
    expect(
      within(emptyRunState as HTMLElement).getByText(
        "暂无策略运行记录。先确认策略版本和数据窗口，再触发运行，生成可复查的信号来源。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyRunState as HTMLElement)
        .getByRole("link", { name: "查看策略验证" })
        .getAttribute("href"),
    ).toBe("/research/strategy-validation");
    expect(
      within(emptyRunState as HTMLElement)
        .getByRole("link", { name: "配置研究数据" })
        .getAttribute("href"),
    ).toBe("/data/items?dataset=cn_a_daily_bars");
    const emptyBacktestState = screen
      .getByRole("heading", { name: "暂无策略回测记录" })
      .closest('[data-slot="empty"]');
    expect(emptyBacktestState).toBeTruthy();
    expect(
      within(emptyBacktestState as HTMLElement).getByText(
        "暂无策略回测记录。先补齐行情和市场规则，再通过收益、回撤和交易次数判断策略是否值得进入信号队列。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyBacktestState as HTMLElement)
        .getByRole("link", { name: "查看策略验证" })
        .getAttribute("href"),
    ).toBe("/research/strategy-validation");
    expect(
      within(emptyBacktestState as HTMLElement)
        .getByRole("link", { name: "配置研究数据" })
        .getAttribute("href"),
    ).toBe("/data/items?dataset=cn_a_daily_bars");
  });

  it("未登录时展示登录提示，不拉取研究数据", () => {
    render(<ResearchCenter accessToken={null} />);

    expect(screen.getByText("请先登录后查看研究。")).toBeTruthy();
    expect(screen.getByRole("link", { name: "登录系统" }).getAttribute("href")).toBe(
      "/login?next=%2Fdashboard",
    );
    expect(researchApiMocks.fetchResearchOverview).not.toHaveBeenCalled();
  });
});
