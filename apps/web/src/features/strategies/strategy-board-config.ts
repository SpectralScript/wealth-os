import type { StrategyWatchCode, StrategyWatchTarget } from "@/lib/api/strategy-watch";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Family = OpenApiSchemas["SubStrategyRead"]["family"];

export const boards = {
  A1: { title: "盈余超预期与公告后漂移", family: "fundamental_revaluation", focus: "核对新披露、盈利预期差与公告后的价格确认。" },
  A2: { title: "产业景气与长期基本面重估", family: "fundamental_revaluation", focus: "跟踪经营兑现、估值及产业主线的中期走势。" },
  B1: { title: "行业相对及绝对动量轮动", family: "sector_etf_rotation", focus: "对照行业绝对涨幅、相对强度和跟踪 ETF 的实际行情。" },
  B2: { title: "行业景气与风格增强轮动", family: "sector_etf_rotation", focus: "结合行业强度、广度和排名留存，核对景气与风格证据。" },
  C1: { title: "主线龙头趋势突破", family: "leadership_momentum", focus: "跟踪主线覆盖面、个股趋势与突破候选。" },
  C2: { title: "主线龙头强势回踩修复", family: "leadership_momentum", focus: "跟踪回踩后价格恢复、主线持续性和相对反馈。" },
  C3: { title: "主线龙头趋势加速", family: "leadership_momentum", focus: "同时观察趋势斜率、加速度和波动，识别过热风险。" },
  D1: { title: "宽基市场超跌修复", family: "market_rebound", focus: "跟踪宽基风险、市场回撤和广度改善。" },
  D2: { title: "行业板块超跌修复", family: "market_rebound", focus: "对照行业下跌与修复广度，核对 ETF 的价格表现。" },
  E1: { title: "个股残差反转", family: "stock_reversal", focus: "对照市场、行业与个股行情，寻找需要进一步验证的特异偏离。" },
  E2: { title: "非持续性事件冲击修复", family: "stock_reversal", focus: "跟踪事件后的价格反馈及经营风险，核对冲击是否仍在持续。" },
  F1: { title: "短线情绪修复", family: "sentiment_events", focus: "跟踪涨停晋级、炸板和次日反馈，再核对标的流动性。" },
  F2: { title: "短线事件及题材扩散", family: "sentiment_events", focus: "对照事件披露、情绪反馈及可成交证据。" },
} satisfies Record<StrategyWatchCode, { title: string; family: Family; focus: string }>;

export const strategyCodes = Object.keys(boards) as StrategyWatchCode[];
export const isStrategyWatchCode = (value: string): value is StrategyWatchCode => Object.hasOwn(boards, value);
export const boardPath = (strategy: StrategyWatchCode) => `/quant/strategy-boards/${strategy}`;
export const isEtfBoard = (strategy: StrategyWatchCode) => strategy.startsWith("B") || strategy.startsWith("D");
export const instrumentPath = (target: StrategyWatchTarget) =>
  `/research/instruments/${encodeURIComponent(target.market)}/${encodeURIComponent(target.symbol)}`;
