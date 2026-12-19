export const assetPages = [
  { href: "/portfolio/accounts", label: "账户与持仓", keywords: "组合账户 真实持仓 期初余额 现金 成本 批次" },
  {
    href: "/decisions/external-facts",
    label: "流水与对账",
    keywords: "券商流水 账单核对 差异 手工录入 成交 买入 卖出 分红 费用 出入金 外部事实",
  },
  { href: "/portfolio/performance", label: "估值与绩效" },
  { href: "/risk/exposures", label: "组合风险", keywords: "风险例外 风险检查 风险事项 风险暴露与情景 压力 穿透" },
] as const;

export const decisionPages = [
  { href: "/decisions/proposals", label: "调整建议" },
  { href: "/decisions/records", label: "决策记录", keywords: "决定记录 投资决定" },
  { href: "/reviews/decisions", label: "决策复盘", keywords: "决定复盘 结果核验" },
] as const;

export type AccountPath = (typeof assetPages | typeof decisionPages)[number]["href"];

export function accountHref(href: string, scope: string) {
  return scope && [...assetPages, ...decisionPages].some((page) => page.href === href) ? href + "?" + scope : href;
}
