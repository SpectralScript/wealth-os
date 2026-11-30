import type { StrategyWatchCode, StrategyWatchTarget } from "@/lib/api/strategy-watch";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { strategyDisplayCode, strategyIdentity } from "./strategy-display";
import { familiesByCode, familyLabels } from "./strategy-evidence-labels";

type Family = OpenApiSchemas["SubStrategyRead"]["family"];

export const strategyTrackLabels = {
  core: "核心研究", candidate: "研究候选", experimental: "进阶实验",
} satisfies Record<OpenApiSchemas["SubStrategyRead"]["track"], string>;

export const strategyProductLabels = {
  stock: "A 股股票", sector_etf: "行业 ETF", broad_market_etf: "宽基 ETF",
} satisfies Record<NonNullable<OpenApiSchemas["SubStrategyRead"]["product"]>, string>;

type BoardProfile = {
  title: string;
  family: Family;
  purpose: string;
  setup: string;
  signals: string;
  risk: string;
};

export const boards = {
  A1: {
    title: "盈余超预期与公告后漂移",
    family: "fundamental_revaluation",
    purpose: "研究超预期盈利披露后，股价是否还会持续重新定价。",
    setup: "业绩预告、快报或财报首次披露实质性的盈利变化。",
    signals: "盈利预期差、标准化盈余惊喜（SUE）、盈利质量、公告后的行业超额收益。",
    risk: "利好已提前计价，一次性收益推高利润，或涨停后难以成交。",
  },
  A2: {
    title: "产业景气与长期基本面重估",
    family: "fundamental_revaluation",
    purpose: "研究产业改善能否转化为企业利润，并推动持续的估值重估。",
    setup: "产业进入商业化或规模化阶段，公司已有订单、收入或盈利兑现迹象。",
    signals: "需求与供给、毛利率与现金流、盈利预测修正、估值和中期趋势。",
    risk: "行业增长未转化为企业利润，竞争加剧，或估值已透支预期。",
  },
  B1: {
    title: "行业相对及绝对动量轮动",
    family: "sector_etf_rotation",
    purpose: "研究上涨且跑赢市场的行业能否延续强势，并通过对应 ETF 表达。",
    setup: "强势行业相对稳定，有流动性合格的 ETF 可供跟踪。",
    signals: "行业绝对动量、相对强度、排名及 ETF 的流动性和跟踪表现。",
    risk: "行业轮动过快、换手成本偏高、ETF 跟踪偏差或折溢价异常。",
  },
  B2: {
    title: "行业景气与风格增强轮动",
    family: "sector_etf_rotation",
    purpose: "验证景气、风格和资金行为能否改善单纯按动量选行业的结果。",
    setup: "行业已有动量基础，并具备可比较的景气与市场结构数据。",
    signals: "行业盈利改善、相对强度、日内与隔夜收益、行业广度和排名留存。",
    risk: "景气数据滞后、风格切换，或新增因子带来的收益抵不过换手成本。",
  },
  C1: {
    title: "主线龙头趋势突破",
    family: "leadership_momentum",
    purpose: "研究强势行业中的领先个股，突破整理区间后能否延续强势。",
    setup: "行业走势强、上涨覆盖面较广，个股已表现出领先性。",
    signals: "行业相对强度和广度、同行残差动量排名、收盘突破前期高点。",
    risk: "假突破、价格偏离过大，或行业主线退潮。",
  },
  C2: {
    title: "主线龙头强势回踩修复",
    family: "leadership_momentum",
    purpose: "研究领先个股在既有趋势中的回踩，以及重新转强后的延续性。",
    setup: "行业和个股原有趋势仍在，回踩期间关键价格结构完整。",
    signals: "回踩幅度、个股相对行业表现、残差动量回升和价格重新转强。",
    risk: "回踩演变为趋势反转，或等待确认错过延续行情。",
  },
  C3: {
    title: "主线龙头趋势加速",
    family: "leadership_momentum",
    purpose: "研究行业和领先个股同步走强时，加速之后还有多少延续空间。",
    setup: "已有上升趋势，行业覆盖面和个股相对强度同步改善。",
    signals: "短中期趋势斜率差、同行残差动量、行业广度和波动标准化偏离。",
    risk: "加速出现在趋势末端，涨幅集中于少数个股，随后快速回撤。",
  },
  D1: {
    title: "宽基市场超跌修复",
    family: "market_rebound",
    purpose: "研究全市场集中抛售缓和后，风险偏好的回升能否带动宽基指数修复。",
    setup: "市场处于较深回撤，创新低比例下降，广度和价格开始改善。",
    signals: "市场广度、创新低比例、宽基指数趋势和回撤分位。",
    risk: "系统性下跌尚未结束，短期反弹后市场可能继续探底。",
  },
  D2: {
    title: "行业板块超跌修复",
    family: "market_rebound",
    purpose: "研究行业独立抛售缓和后，成分股能否同步修复并跑赢市场。",
    setup: "行业处于自身历史较深回撤，成分股卖压缓和，产业风险趋稳。",
    signals: "行业广度、剔除市场影响后的行业残差收益、相对市场强度。",
    risk: "产业趋势或盈利预期持续恶化，也需警惕少数权重股带动的表面修复。",
  },
  E1: {
    title: "个股残差反转",
    family: "stock_reversal",
    purpose: "研究剔除市场和行业影响后，个股的异常跌幅是否会收敛。",
    setup: "行业相对稳定，个股出现明显负残差，已核对已知重大经营变化。",
    signals: "同行残差排名、短期残差回升和价格修复确认。",
    risk: "异常下跌反映真实价值恶化，或低流动性造成虚假的反转信号。",
  },
  E2: {
    title: "非持续性事件冲击修复",
    family: "stock_reversal",
    purpose: "研究已公开的短期事件造成个股异常下跌后，价格是否出现修复。",
    setup: "事件来源和首次公开时间可核验，事前有证据支持影响可能消退。",
    signals: "事件时间线、异常跌幅、隔夜反馈、残差和价格修复进度。",
    risk: "短期冲击实际具有持续影响，或重要的财务和治理风险尚未查清。",
  },
  F1: {
    title: "短线情绪修复",
    family: "sentiment_events",
    purpose: "研究短线情绪从低迷转向改善时，有无可成交的短期机会。",
    setup: "短线负反馈开始减弱，活跃股的后续表现改善，标的具备流动性。",
    signals: "涨跌停率、连板晋级率、炸板率、次日反馈和题材持续性。",
    risk: "情绪修复迅速失败，涨跌停难成交，新增股票头寸承担隔夜风险。",
  },
  F2: {
    title: "短线事件及题材扩散",
    family: "sentiment_events",
    purpose: "研究公开事件带来的注意力能否扩散，并形成短期交易需求。",
    setup: "事件来源与公开时间可核验，相关标的开始出现同步反馈。",
    signals: "事件时间线、题材参与范围与集中度、价格反馈和成交条件。",
    risk: "信息失真、热度快速退潮，或信号出现时已难以成交。",
  },
} satisfies Record<StrategyWatchCode, BoardProfile>;

export const strategyCodes = Object.keys(boards) as StrategyWatchCode[];
export const isStrategyWatchCode = (value: string): value is StrategyWatchCode => Object.hasOwn(boards, value);
export function strategyLabel(code: string | null | undefined, title?: string | null) {
  if (!code) return title?.trim() || "待选策略";
  if (code.toLowerCase() === "cash") return "现金观察";
  const displayedCode = strategyDisplayCode(code);
  const key = strategyIdentity(code);
  if (isStrategyWatchCode(key)) return `${displayedCode} · ${boards[key].title}`;
  const family = familiesByCode.get(key);
  if (family) return familyLabels[family];
  const name = title?.trim();
  return name && name !== code && name !== displayedCode ? `${displayedCode} · ${name}` : `${displayedCode} · 策略名称待核对`;
}

export const boardPath = (strategy: StrategyWatchCode) => `/quant/strategy-boards/${strategy}`;
export const strategyResearchProjectPath = (strategy: StrategyWatchCode, instrumentId: string) =>
  `/research/projects/new?strategy=${strategy}&instrument=${encodeURIComponent(instrumentId)}`;
export const isEtfBoard = (strategy: StrategyWatchCode) => strategy.startsWith("B") || strategy.startsWith("D");
export const instrumentPath = (target: StrategyWatchTarget) =>
  `/research/instruments/${encodeURIComponent(target.market)}/${encodeURIComponent(target.symbol)}`;
