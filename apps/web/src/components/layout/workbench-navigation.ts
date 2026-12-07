import {
  ChartCandlestick, ClipboardCheck, Database, FlaskConical, ListTodo, Search, ShieldCheck, Wallet,
} from "lucide-react";

import { foundationModuleDefinitions } from "@/components/layout/foundation-modules";
import { marketIndexSections, marketWatchlistPage, marketWorkspaces } from "@/components/layout/main-navigation";
import { workflowDefinitions } from "@/components/layout/workflow-definitions";
import { boardPath, boards, strategyCodes, strategyLabel } from "@/features/strategies/strategy-board-config";
import { strategyBacktestPath, strategyBoardPath } from "@/features/strategies/strategy-workflow-links";
import { PREDICTION_RESEARCH_PATH } from "@/lib/api/prediction-research";

export type WorkbenchPage = {
  href: string;
  label: string;
  keywords?: string;
  description?: string;
};

type PageSpec = string | readonly [href: string, label: string, keywords?: string];

const directory = new Map<string, WorkbenchPage>();
for (const definition of Object.values(foundationModuleDefinitions)) {
  for (const { href, label, description } of definition.workspaces) {
    directory.set(href, { href, label, description });
  }
}
for (const { href, label } of [...Object.values(marketWorkspaces), ...workflowDefinitions.data.workspaces]) {
  if (href) directory.set(href, { href, label });
}
directory.set("/home", { href: "/home", label: "工作台" });

function page(spec: PageSpec): WorkbenchPage {
  if (typeof spec === "string") {
    const entry = directory.get(spec);
    if (!entry) throw new Error(`工作区未注册：${spec}`);
    return entry;
  }
  const [href, label, keywords] = spec;
  return { ...directory.get(href), href, label, keywords };
}

export const homePage = page("/home");

export const workbenchGroups = [
  {
    key: "market",
    label: "市场行情",
    icon: ChartCandlestick,
    pages: [
      page([marketWorkspaces.overview.href, marketWorkspaces.overview.label, "市场环境 政策资金监测 国家队 汇金 证金 实名持股 市场状态"]),
      page([marketWorkspaces.indices.href, marketWorkspaces.indices.label, "A 股指数 宽基 风格比较 全球市场"]),
      page([marketWorkspaces.instruments.href, marketWorkspaces.instruments.label, "股票 ETF 场内基金 行情 证券资料 榜单 涨跌停"]),
      page([marketWorkspaces.anomalies.href, marketWorkspaces.anomalies.label, "盘后 盘中 首次涨跌停 急涨急跌 突破 圆弧形态"]),
      page([marketWatchlistPage.href, marketWatchlistPage.label, "自选股 收藏 跟踪 指数 板块"]),
    ],
  },
  {
    key: "research",
    label: "投资研究",
    icon: Search,
    pages: [
      page(["/research/daily", "日常研究", "机会 证据卡 研究工作台"]),
      page([PREDICTION_RESEARCH_PATH, "研究决策中心", "分层模型 预测融合 组合 人工复核"]),
      page([strategyBoardPath, "策略看板", "跟踪标的 量化 主观 人工决策 A B C D E F"]),
      page("/research/projects"),
      page(["/quant/routing", "策略路由", "策略适配 市场环境 现金观察"]),
      page("/research/training"),
    ],
  },
  {
    key: "quant",
    label: "量化验证",
    icon: FlaskConical,
    pages: [
      page("/quant/factors"),
      page("/quant/experiments"),
      page(["/quant/strategies", "策略版本", "策略目录 认证 冻结"]),
      page(["/market/validation", "市场状态验证", "行情研究 样本外 回测"]),
    ],
  },
  {
    key: "portfolio",
    label: "组合与账本",
    icon: Wallet,
    pages: [
      page(["/portfolio/accounts", "组合账户", "期初余额"]),
      page(["/portfolio/positions", "真实持仓", "现金 成本 批次"]),
      page(["/decisions/external-facts", "券商流水", "手工录入 成交 买入 卖出 分红 费用 出入金 外部事实"]),
      page(["/decisions/reconciliation", "账单核对", "流水 差异 账本 账单对账"]),
      page("/portfolio/performance"),
    ],
  },
  {
    key: "risk",
    label: "风险管理",
    icon: ShieldCheck,
    pages: [
      page(["/risk/exposures", "风险暴露与情景", "风险检查 风险事项 压力 暴露 穿透"]),
      page("/risk/simulations"),
      page("/risk/exceptions"),
    ],
  },
  {
    key: "decisions",
    label: "决策与复盘",
    icon: ClipboardCheck,
    pages: [
      page("/decisions/proposals"),
      page(["/decisions/records", "决策记录", "决定记录 投资决定"]),
      page(["/reviews/decisions", "决策复盘", "决定复盘 结果核验"]),
    ],
  },
  {
    key: "data",
    label: "数据管理",
    icon: Database,
    pages: [
      page(["/data/assets", "标准数据", "数据核验 数据版本 质量"]),
      page("/data/sources"),
    ],
  },
  {
    key: "tasks",
    label: "运行与任务",
    icon: ListTodo,
    pages: [
      page(["/tasks/overview", "运行概览", "运行工作台 系统诊断 因子评估 策略结果 回测"]),
      page("/tasks/attention"),
      page("/tasks/runs"),
      page(["/tasks/notifications", "定期任务通知", "周期通知 定时计划"]),
      page(["/tasks/search", "查找运行", "运行检索 运行结果"]),
    ],
  },
];

const workbenchPages = workbenchGroups.flatMap((group) =>
  group.pages.map((entry) => ({ ...entry, group })),
);

const detailGroups = [
  ...[
    page([marketIndexSections.industries.href, marketIndexSections.industries.label, "申万 一级行业 二级行业 股票行业归属 行业轮动"]),
    page([marketIndexSections.themes.href, marketIndexSections.themes.label, "主题 概念 指数成分 题材轮动"]),
    page([marketIndexSections.clusters.href, marketIndexSections.clusters.label, "股票聚类 盘后 同涨同跌 联动 相似股票 行业 题材"]),
    page([marketIndexSections.groups.href, marketIndexSections.groups.label, "股票分组 自定义成分 等权指数"]),
  ].map((section) => ({ ...section, parent: marketWorkspaces.indices.href })),
  ...strategyCodes.map((code) => ({
    ...page([boardPath(code), strategyLabel(code), `${boards[code].purpose} ${boards[code].signals} ${code} S${code}`]),
    parent: strategyBoardPath,
  })),
  ...([
    [["/research/projects/new", "新建研究项目"], "/research/projects"],
    [["/research/materials", "研究材料"], "/research/projects"],
    [["/research/evidence", "研究证据"], "/research/projects"],
    [["/research/hypotheses", "研究假设"], "/research/projects"],
    [["/research/events", "研究事件"], "/research/projects"],
    [["/quant/factors/research", "因子研究"], "/quant/factors"],
    [["/quant/factors/correlations", "因子相关性"], "/quant/factors"],
    [["/quant/factors/compare", "因子比较"], "/quant/factors"],
    [[strategyBacktestPath, "纯量化回测", "样本外 历史回测 规则 成交 仿真"], "/quant/experiments"],
  ] as const).map(([spec, parent]) => ({ ...page(spec), parent })),
];

export const searchableWorkbenchGroups = [
  { label: homePage.label, pages: [homePage] },
  ...workbenchGroups.map((group) => ({
    label: group.label,
    pages: [
      ...group.pages,
      ...detailGroups.filter((detail) => group.pages.some((entry) => entry.href === detail.parent)),
    ],
  })),
];

const recoveryByDomain: Record<string, string> = {
  research: "/research/projects",
  quant: "/quant/experiments",
  portfolio: "/portfolio/accounts",
  risk: "/risk/exposures",
  reviews: "/reviews/decisions",
  settings: "/data/sources",
};

export function getWorkbenchLocation(pathname: string) {
  if (pathname === homePage.href) return { current: homePage.label };
  const detail = detailGroups.find(({ href }) => pathname === href);
  const instrumentDetail = /^\/research\/instruments\/[^/]+\/[^/]+$/.test(pathname);
  const parentHref = detail?.parent ?? (instrumentDetail ? marketWorkspaces.instruments.href : undefined);
  const active = workbenchPages.find(({ href }) =>
    parentHref ? href === parentHref : pathname === href || pathname.startsWith(`${href}/`),
  );
  if (active) {
    if (active.href === pathname) return { group: active.group, active, current: active.label };
    const detailLabel: Record<string, string> = {
      "/research/projects": "项目详情",
      [marketWorkspaces.instruments.href]: "证券详情",
      "/quant/factors": "因子详情",
    };
    return { group: active.group, active, parent: active, current: detail?.label ?? detailLabel[active.href] ?? "详情" };
  }

  const fallback = workbenchPages.find(({ href }) => href === recoveryByDomain[pathname.split("/")[1]]);
  const registered = directory.get(pathname);
  return { group: fallback?.group, current: registered?.label ?? (pathname === "/quant/projects/new" ? "创建量化项目" : "当前页面") };
}
