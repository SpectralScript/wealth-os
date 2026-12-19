import {
  ChartCandlestick, Database, Layers, BookOpen, ChartPie,
} from "lucide-react";

import { dividendSeries, strategyName, strategySearchTerms } from "@/features/resonance/strategy-label";
import { foundationModuleDefinitions } from "@/components/layout/foundation-modules";
import { marketIndexSections, marketWatchlistPage, marketWorkspaces } from "@/components/layout/main-navigation";
import { workflowDefinitions } from "@/components/layout/workflow-definitions";
import { assetPages, decisionPages } from "@/components/layout/account-pages";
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

export const strategyPath = "/portfolio/resonance";
export const strategyPage = page([
  strategyPath + "?mode=history", "策略运行", "长青红利 历史回放 逐日复盘",
]);

type MenuPage = WorkbenchPage & { tabs?: readonly WorkbenchPage[] };

function tabbedPage(label: string, tabs: [WorkbenchPage, WorkbenchPage, ...WorkbenchPage[]]): MenuPage {
  return { href: tabs[0].href, label, tabs };
}

export const workbenchGroups = [
  {
    key: "market",
    label: "市场行情",
    icon: ChartCandlestick,
    pages: [
      page([marketWatchlistPage.href, marketWatchlistPage.label, "自选股 收藏 跟踪 指数 板块"]),
      page([marketWorkspaces.overview.href, marketWorkspaces.overview.label, "市场环境 政策资金监测 国家队 汇金 证金 实名持股 市场状态"]),
      page([marketWorkspaces.indices.href, marketWorkspaces.indices.label, "A 股指数 宽基 风格比较 全球市场"]),
      page([marketWorkspaces.instruments.href, marketWorkspaces.instruments.label, "股票 ETF 场内基金 行情 证券资料 榜单 涨跌停"]),
      page([marketWorkspaces.anomalies.href, marketWorkspaces.anomalies.label, "盘后 盘中 首次涨跌停 急涨急跌 突破 圆弧形态"]),
    ],
  },
  {
    key: "research",
    label: "主观研究",
    icon: BookOpen,
    pages: [
      page(["/research/daily", "日常研究", "投资研究 机会 证据卡 研究工作台"]),
      page("/research/projects"),
      page("/research/training"),
    ],
  },
  {
    key: "quant",
    label: "策略中心",
    icon: Layers,
    pages: [
      page(["/strategies/catalog", "我的策略", "策略目录 主观 量化 低位放量共振 缩量共振 周线回踩"]),
      page(["/strategies/signals", "今日信号", "分歧 退出 信号观察"]),
      page(["/strategies/portfolios", "策略组合", "资金预算 模拟 融合"]),
      page(["/strategies/validation", "验证与比较", "联合回放 人工复核 增量"]),
      tabbedPage("研究与验证工具", [
        page([strategyBoardPath, "策略看板", "跟踪标的 量化 主观 人工决策 A B C D E F"]),
        page(["/quant/routing", "策略路由", "策略适配 市场环境 现金观察"]),
        page(["/quant/strategies", "策略版本", "量化验证 策略目录 认证 冻结"]),
        page("/quant/experiments"),
        page([PREDICTION_RESEARCH_PATH, "预测研究", "研究决策中心 分层模型 预测融合 组合 人工复核"]),
        page(["/market/validation", "市场状态验证", "行情研究 样本外 回测"]),
      ]),
      page(["/quant/factors", "因子工作区", "因子目录 研究卡片 相关性 固定评估比较"]),
    ],
  },
  {
    key: "portfolio",
    label: "账户与决策",
    icon: ChartPie,
    pages: [...assetPages, tabbedPage("决策、复盘与模拟", [...decisionPages, page("/risk/simulations")])],
  },
  {
    key: "data",
    label: "数据与任务",
    icon: Database,
    pages: [
      page(["/data/assets", "标准数据", "数据核验 数据版本 质量"]),
      page(["/tasks/attention", "运行待办", "定期任务通知 周期通知 异常 定时计划"]),
      page("/tasks/runs"),
      tabbedPage("数据源与运行概览", [
        page("/data/sources"),
        page(["/tasks/overview", "运行概览", "运行工作台 系统诊断 因子评估 策略结果 回测"]),
      ]),
    ],
  },
].map(group => ({ ...group, pages: group.pages.map((entry): MenuPage => entry) }));

// 菜单归属只由二级入口决定。路由标签、详情和搜索保留各自的实际地址。
const workbenchPages = workbenchGroups.flatMap(group =>
  group.pages.flatMap(menu => (menu.tabs ?? [menu]).map(entry => ({ ...entry, menu, group }))),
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
    [["/tasks/search", "查找运行", "运行检索 运行结果"], "/tasks/runs"],
    [[PREDICTION_RESEARCH_PATH + "/industry-stock-ranking", "行业内选股"], PREDICTION_RESEARCH_PATH],
    [[PREDICTION_RESEARCH_PATH + "/stock-ranking", "全市场选股"], PREDICTION_RESEARCH_PATH],
    [[PREDICTION_RESEARCH_PATH + "/stock-return-forecast", "个股绝对收益预测"], PREDICTION_RESEARCH_PATH],
    [[PREDICTION_RESEARCH_PATH + "/stock-risk", "个股下行风险预测"], PREDICTION_RESEARCH_PATH],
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

function strategyPageLink(code: string, aliases: string) {
  return page([strategyPath + "?mode=history&strategy=" + code, strategyName(code) ?? code, strategySearchTerms(code) + " " + aliases]);
}

export const searchableWorkbenchGroups = [
  { label: homePage.label, pages: [homePage,
    page([strategyPage.href, "历史回放", "策略运行 长青红利 区间回测 逐日复盘 " + dividendSeries]),
    strategyPageLink("DIV-G4-C", "红利丙 确认升级"),
    strategyPageLink("DIV-G4-HF", "融资增强 高频入选 内置融资"),
    strategyPageLink("DIV-G4-J40", "联合40 核心股 净资产限仓"),
    strategyPageLink("DIV-P16-M", "红利扩选"),
    strategyPageLink("DIV-P12-M", "红利手动版 红利稳选"),
    page([strategyPath + "?mode=live", "实盘跟踪", "策略运行 买卖信号 记账 成交 持仓 资金"])] },
  ...workbenchGroups.map((group) => ({
    label: group.label,
    pages: [
      ...group.pages.flatMap(menu => menu.tabs?.map(tab => ({
        ...tab, keywords: [tab.keywords, menu.label].filter(Boolean).join(" "),
      })) ?? [menu]),
      ...detailGroups.filter(detail => workbenchPages.some(entry => entry.group === group && entry.href === detail.parent)),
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
  if (pathname === strategyPath) return { current: strategyPage.label };
  if (pathname === homePage.href) return { current: homePage.label };
  const detail = detailGroups.find(({ href }) => pathname === href);
  const instrumentDetail = /^\/research\/instruments\/[^/]+\/[^/]+$/.test(pathname);
  const parentHref = detail?.parent ?? (instrumentDetail ? marketWorkspaces.instruments.href : undefined);
  const route = workbenchPages.find(({ href }) =>
    parentHref ? href === parentHref : pathname === href || pathname.startsWith(`${href}/`),
  );
  if (route) {
    const { menu: active, group } = route;
    const tab = active.tabs ? route : undefined;
    if (route.href === pathname) return { group, active, tab, current: route.label };
    const detailLabel: Record<string, string> = {
      "/research/projects": "项目详情",
      [marketWorkspaces.instruments.href]: "证券详情",
      "/quant/factors": "因子详情",
    };
    return { group, active, tab, parent: route, current: detail?.label ?? detailLabel[route.href] ?? "详情" };
  }

  const fallback = workbenchPages.find(({ href }) => href === recoveryByDomain[pathname.split("/")[1]]);
  const registered = directory.get(pathname);
  return { group: fallback?.group, current: registered?.label ?? (pathname === "/quant/projects/new" ? "创建量化项目" : "当前页面") };
}
