import type { StatusTone } from "@/components/ui/status-pill";
import type { JobStatus } from "@/types/job";
import type {
  ResearchHistoryItemRead,
  ResearchRunRead,
} from "@/types/research";
import type { StrategyRead } from "@/types/strategy";

export function defaultPythonStrategyCode(symbol: string) {
  const targetSymbol = symbol || "600000.SS";
  return [
    (
      "from wealthquant import attribute_history, get_current_data, " +
      "llm_factor, order_target_value, parameter, record, run_monthly, run_weekly, " +
      "set_benchmark, set_commission, set_slippage"
    ),
    "",
    "def initialize(context):",
    "    set_benchmark(\"000300.SH\")",
    "    set_commission(commission_bps=2.5, min_fee=5)",
    "    set_slippage(slippage_bps=5)",
    "    run_weekly(rebalance, weekday=1, time=\"open\")",
    "    run_monthly(monthly_audit, monthday=1, time=\"close\")",
    "",
    "def before_trading_start(context):",
    "    record(trade_day=str(context.current_date))",
    "",
    "def rebalance(context):",
    "    lookback = int(parameter(\"lookback\", 2))",
    "    target_weight = float(parameter(\"target_weight\", 1.0))",
    "    target_value = float(parameter(\"target_value\", 100000)) * target_weight",
    `    bars = attribute_history("${targetSymbol}", lookback, fields=["close", "volume"])`,
    "    current = get_current_data()",
    `    quote = current["${targetSymbol}"]`,
    `    sentiment = float(llm_factor("${targetSymbol}", "sentiment_score", default=0))`,
    `    risk_score = float(llm_factor("${targetSymbol}", "risk_score", default=1))`,
    "    record(",
    "        history_count=len(bars),",
    "        target_value=target_value,",
    "        last_price=quote.last_price,",
    "        paused=quote.paused,",
    "        llm_sentiment=sentiment,",
    "        llm_risk=risk_score,",
    "        volume_sum=int(bars[\"volume\"].sum()) if len(bars) else 0,",
    "    )",
    "    if len(bars) < lookback:",
    "        return",
    "    if bars[\"close\"].iloc[-1] > bars[\"close\"].iloc[0] and sentiment > 0 and risk_score < 0.7:",
    `        order_target_value("${targetSymbol}", target_value)`,
    "    else:",
    `        order_target_value("${targetSymbol}", 0.0)`,
    "",
    "def after_trading_end(context):",
    "    record(final_equity=context.portfolio.total_value)",
    "",
    "def monthly_audit(context):",
    "    record(monthly_equity=context.portfolio.total_value)",
  ].join("\n");
}

export function vectorizedTargetWeightStrategyCode(symbol: string) {
  const targetSymbol = symbol || "600000.SS";
  return [
    "import pandas as pd",
    (
      "from wealthquant import history, order_target_percent, parameter, " +
      "record, run_weekly, set_benchmark, set_commission, set_slippage"
    ),
    "",
    `SYMBOL = "${targetSymbol}"`,
    "",
    "def initialize(context):",
    '    set_benchmark("000300.SH")',
    "    set_commission(commission_bps=2.5, min_fee=5)",
    "    set_slippage(slippage_bps=5)",
    '    run_weekly(rebalance, weekday=1, time="close")',
    "",
    "def rebalance(context):",
    '    slow_window = int(parameter("slow_window", 60))',
    '    target_weight = float(parameter("target_weight", 0.8))',
    '    closes = history(SYMBOL, slow_window, "close")',
    "    if len(closes) < slow_window:",
    "        return",
    "    moving_average = sum(closes) / len(closes)",
    "    weight = target_weight if closes[-1] > moving_average else 0.0",
    '    order_target_percent(SYMBOL, weight, reason="weekly_trend_target")',
    "    record(",
    "        close=closes[-1],",
    "        moving_average=moving_average,",
    "        target_weight=weight,",
    "    )",
    "",
    "def handle_data(context, data):",
    "    pass",
    "",
    "def build_target_weights(data, parameters):",
    "    slow_window = int(parameters.get(\"slow_window\", 60))",
    "    target_weight = float(parameters.get(\"target_weight\", 0.8))",
    "    close = data[SYMBOL][\"close\"]",
    "    moving_average = close.rolling(",
    "        slow_window, min_periods=slow_window",
    "    ).mean()",
    "    week_key = pd.Series(",
    "        close.index.to_period(\"W\").astype(str), index=close.index",
    "    )",
    "    rebalance_dates = close.index[",
    "        week_key.ne(week_key.shift(1)) & moving_average.notna()",
    "    ]",
    "    weights = pd.DataFrame(",
    "        index=close.index, columns=list(data), dtype=float",
    "    )",
    "    weights.loc[rebalance_dates, SYMBOL] = (",
    "        close.loc[rebalance_dates] > moving_average.loc[rebalance_dates]",
    "    ).astype(float) * target_weight",
    "    return weights",
  ].join("\n");
}

export const pythonDataItemExample = [
  "import numpy as np",
  "import pandas as pd",
  "from wealthquant import history, data_items, llm_factor",
  "",
  'closes = pd.Series(history("600000.SS", 20, "close"))',
  "volatility = float(np.std(closes.to_numpy()))",
  'factors = data_items("llm_announcement_factors", symbol="600000.SS", count=1)',
  'score = llm_factor("600000.SS", "sentiment_score", default=0)',
].join("\n");

export function parsePythonStrategyDataItems(sourceText: string) {
  return Array.from(
    new Set(
      sourceText
        .split(/[\n,]/)
        .map((dataItem) => dataItem.trim())
        .filter(Boolean),
    ),
  );
}

export function parseSymbolInput(sourceText: string) {
  return sourceText
    .split(",")
    .map((symbol) => symbol.trim())
    .filter(Boolean);
}

export function syncMarketCode(marketCode: string) {
  return marketCode.trim() === "CN" ? "CN_A" : marketCode.trim() || "CN_A";
}

export function toAshareSyncSymbol(symbol: string) {
  if (symbol.endsWith(".SS")) {
    return `${symbol.slice(0, -3)}.SH`;
  }
  return symbol;
}

type ParseObjectResult =
  | { ok: true; value: Record<string, unknown> }
  | { ok: false; message: string };

type ParseGridResult =
  | { ok: true; value: Record<string, unknown[]> }
  | { ok: false; message: string };

type ValidationConfigurationResult =
  | {
      ok: true;
      value: {
        trainingDays: number;
        testDays: number;
        stepDays: number;
        minimumFolds: number;
      };
    }
  | { ok: false; message: string };

export function parseJsonObject(sourceText: string, label: string): ParseObjectResult {
  try {
    const value: unknown = JSON.parse(sourceText);
    if (!isPlainObject(value)) {
      return { ok: false, message: `${label}必须是 JSON 对象。` };
    }
    return { ok: true, value };
  } catch {
    return { ok: false, message: `${label} JSON 格式不正确。` };
  }
}

export function parseParameterGrid(sourceText: string): ParseGridResult {
  const parsed = parseJsonObject(sourceText, "参数扫描网格");
  if (!parsed.ok) {
    return parsed;
  }
  const invalidKey = Object.entries(parsed.value).find(
    ([, value]) => !Array.isArray(value) || value.length === 0,
  )?.[0];
  if (invalidKey) {
    return { ok: false, message: `参数扫描网格中的 ${invalidKey} 至少需要一个候选值。` };
  }
  return { ok: true, value: parsed.value as Record<string, unknown[]> };
}

export function parseValidationConfiguration(values: {
  trainingDays: string;
  testDays: string;
  stepDays: string;
  minimumFolds: string;
}): ValidationConfigurationResult {
  const parsed = {
    trainingDays: Number(values.trainingDays),
    testDays: Number(values.testDays),
    stepDays: Number(values.stepDays),
    minimumFolds: Number(values.minimumFolds),
  };
  if (
    !Number.isInteger(parsed.trainingDays) ||
    parsed.trainingDays < 60 ||
    !Number.isInteger(parsed.testDays) ||
    parsed.testDays < 20 ||
    !Number.isInteger(parsed.stepDays) ||
    parsed.stepDays < 20 ||
    !Number.isInteger(parsed.minimumFolds) ||
    parsed.minimumFolds < 3
  ) {
    return {
      ok: false,
      message:
        "滚动验收至少需要 60 个训练交易日、20 个样本外交易日、20 个滚动步长和 3 个样本外窗口。",
    };
  }
  return { ok: true, value: parsed };
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

export function formatParameterSummary(parameters: Record<string, unknown>) {
  const entries = Object.entries(parameters);
  if (!entries.length) {
    return "-";
  }
  return entries.map(([key, value]) => `${key}: ${String(value)}`).join(", ");
}

export function dataDependencyStatusText(status: string) {
  if (status === "ready") {
    return "可用";
  }
  if (status === "missing") {
    return "缺失";
  }
  return status;
}

export function researchJobStatusText(status: JobStatus) {
  const labels: Record<JobStatus, string> = {
    queued: "等待执行",
    running: "正在执行",
    succeeded: "已完成",
    failed: "执行失败",
    cancelled: "已取消",
    timed_out: "执行超时",
  };
  return labels[status];
}

export function researchJobStatusTone(status: JobStatus): StatusTone {
  if (status === "succeeded") {
    return "ok";
  }
  if (status === "failed" || status === "timed_out") {
    return "failed";
  }
  if (status === "queued" || status === "running") {
    return "degraded";
  }
  return "neutral";
}

export function researchJobStepText(step: string) {
  const labels: Record<string, string> = {
    execute: "领取任务",
    validate_input: "校验输入",
    prepare_snapshot: "准备数据快照",
    run_sandbox: "沙箱执行",
    persist_result: "保存研究记录",
    waiting_retry: "等待重试",
  };
  return labels[step] ?? step;
}

export function researchReviewStatusText(status: string) {
  if (status === "pending") {
    return "待复核";
  }
  if (status === "approved") {
    return "已批准";
  }
  if (status === "rejected") {
    return "已驳回";
  }
  return status;
}

export function researchRunTypeText(runType: string) {
  if (runType === "python_backtest") {
    return "Python 回测";
  }
  if (runType === "python_parameter_scan") {
    return "参数扫描";
  }
  if (runType === "python_vectorized_scan") {
    return "向量化快速扫描";
  }
  if (runType === "python_strategy_validation") {
    return "滚动策略验收";
  }
  if (runType === "qlib_workflow") {
    return "Qlib 原生因子研究";
  }
  return runType;
}

export function researchHistoryMetricValue(
  run: ResearchHistoryItemRead,
  key: string,
) {
  const value = run.metrics?.[key];
  return typeof value === "string" || typeof value === "number"
    ? value
    : undefined;
}

export function researchQualityStatusText(status: ResearchRunRead["quality_status"]) {
  if (status === "ready") {
    return "质量门禁通过";
  }
  if (status === "blocked") {
    return "质量门禁未通过";
  }
  if (status === "review") {
    return "质量门禁需关注";
  }
  return "质量待重新评估";
}

export function researchQualityStatusTone(
  status: ResearchRunRead["quality_status"],
): StatusTone {
  if (status === "ready") {
    return "ok";
  }
  if (status === "blocked") {
    return "failed";
  }
  if (status === "review") {
    return "degraded";
  }
  return "neutral";
}

export function researchQualityFindingSummary(
  findings: ResearchRunRead["quality_findings"],
) {
  const messages = findings
    .filter((finding) => finding.severity !== "info")
    .map((finding) => finding.message.replace(/[。；]+$/u, ""));
  return messages.length > 0 ? `${messages.join("；")}。` : "";
}

export function dataItemHref(dataItemCode: string) {
  return `/data/items?dataset=${encodeURIComponent(dataItemCode)}`;
}

export function dataDependencyActionText(dataItemCode: string) {
  if (dataItemCode === "cn_a_daily_bars") {
    return "同步行情数据";
  }
  if (dataItemCode === "llm_announcement_factors") {
    return "查看 LLM 因子记录";
  }
  return "检查数据项";
}

export function tradeSideText(side: string) {
  if (side === "buy") {
    return "买入";
  }
  if (side === "sell") {
    return "卖出";
  }
  return side;
}

export function formatRecordValues(values: Record<string, unknown>) {
  const entries = Object.entries(values);
  if (!entries.length) {
    return "-";
  }
  return entries.map(([key, value]) => `${key}: ${String(value)}`).join(", ");
}

export function numericChartMetric(value: string | number | undefined) {
  if (value === undefined) {
    return null;
  }
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}

export function formatArtifactPreview(content: unknown) {
  if (typeof content === "string") {
    return content;
  }
  return JSON.stringify(content, null, 2);
}

export function strategyEvidenceItems(strategy: StrategyRead) {
  return [
    { label: "版本", value: `版本 ${strategy.current_version?.version ?? "未配置"}` },
    {
      label: "回看窗口",
      value: String(strategy.current_version?.parameters.lookback ?? "-"),
    },
    {
      label: "阈值",
      value: String(strategy.current_version?.parameters.threshold ?? "-"),
    },
  ];
}

