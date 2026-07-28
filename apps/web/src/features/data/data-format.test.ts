import { describe, expect, it } from "vitest";

import {
  datasetLabel,
  datasetRequiresDateRange,
  datasetRequiresSymbols,
  isExecuteNowSupported,
  issueTypeText,
  usesDataProductPipeline,
} from "./data-format";

describe("公司行动数据集格式规则", () => {
  it("允许 TuShare 按证券立即同步且不要求日期区间", () => {
    expect(datasetLabel("cn_a_corporate_actions")).toBe("A 股公司行动");
    expect(datasetRequiresSymbols("cn_a_corporate_actions")).toBe(true);
    expect(datasetRequiresDateRange("cn_a_corporate_actions")).toBe(false);
    expect(isExecuteNowSupported("cn_a_corporate_actions", "tushare")).toBe(true);
    expect(isExecuteNowSupported("cn_a_corporate_actions", "akshare")).toBe(false);
  });

  it("将公司行动质量代码显示为可理解的中文", () => {
    expect(issueTypeText("CORPORATE_ACTION_DATE_ORDER")).toBe(
      "公司行动日期顺序异常",
    );
    expect(issueTypeText("CORPORATE_ACTION_TERMS_NEGATIVE")).toBe(
      "公司行动条款为负",
    );
  });
});

describe("停复牌状态数据集格式规则", () => {
  it("仅允许 TuShare 按日期立即同步且不要求证券代码", () => {
    expect(datasetLabel("cn_a_trading_statuses")).toBe("A 股停复牌状态");
    expect(datasetRequiresSymbols("cn_a_trading_statuses")).toBe(false);
    expect(datasetRequiresDateRange("cn_a_trading_statuses")).toBe(true);
    expect(isExecuteNowSupported("cn_a_trading_statuses", "tushare")).toBe(true);
    expect(isExecuteNowSupported("cn_a_trading_statuses", "akshare")).toBe(false);
  });

  it("将停复牌同步失败显示为可处理的中文", () => {
    expect(issueTypeText("TRADING_STATUS_SYNC_FAILED")).toBe(
      "停复牌状态同步失败",
    );
  });
});

describe("数据产品 Pipeline 格式规则", () => {
  it("A 股日 K 统一使用后台 Pipeline，不再声明请求内立即执行", () => {
    expect(usesDataProductPipeline("cn_a_daily_bars")).toBe(true);
    expect(isExecuteNowSupported("cn_a_daily_bars", "tushare")).toBe(false);
    expect(isExecuteNowSupported("cn_a_daily_bars", "akshare")).toBe(false);
  });
});
