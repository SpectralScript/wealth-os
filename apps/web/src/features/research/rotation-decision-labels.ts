export const rotationStates = { cash: "现金观察", observe: "等待调整日", research: "研究候选", source_unavailable: "来源当前不可用" };
export const rotationHoldingStates = { keep: "继续复核", buffer: "保留在缓冲区", exit_review: "待审核退出", data_review: "待补证据" };

export const rotationHoldingReasons: Record<string, string> = {
  rank: "跌出名次范围", absolute_trend: "绝对趋势失效", relative_trend: "相对动量失效", fundamentals: "景气恶化",
  breadth: "广度不足", risk: "市场或行业风险否决", product: "产品条件失效", missing_data: "数据待核对",
  initial_stop: "触及初始风险线", trailing_stop: "触及前一日保护线",
};

export const rotationStudyReasons: Record<string, string> = {
  benchmark_basis: "全收益基准待核", insufficient_sectors: "可计算行业少于 10 个", "B-E01": "市场风险未放行",
};
