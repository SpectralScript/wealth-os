import { describe, expect, it } from "vitest";

import { dataLayerLabels } from "@/features/data-platform/data-layer-labels";
import { marketRangeLabel, marketV5Label, scopedRegimeLabel } from "@/features/market/market-mechanisms";

import { protectionExitLabel, protectionStateLabel } from "@/features/research/holding-labels";
import { recoveryPhaseLabel } from "@/features/research/recovery-labels";
import { reversalGradeLabel, reversalPhaseLabel } from "@/features/research/reversal-core-result";
import { sentimentCycleLabel } from "@/features/research/sentiment-results";
import { trainingAttributionLabel } from "@/features/research/training/training-labels";

import { boardPath, boards, strategyCodes, strategyLabel } from "./strategy-board-config";
import { strategyDisplayCode } from "./strategy-display";
import { certificationLabel, familyLabels } from "./strategy-evidence-labels";

describe("策略与市场编号显示", () => {
  it("为每个子策略提供看板使用的完整名称，并为自定义策略保留登记名称", () => {
    for (const code of strategyCodes) {
      expect(strategyLabel(code)).toBe(`S${code[0]}-0${code[1]} · ${boards[code].title}`);
      expect(boardPath(code)).toBe(`/quant/strategy-boards/${code}`);
    }
    expect(Object.values(familyLabels).map((label) => label.split(" · ")[0])).toEqual(["SA", "SB", "SC", "SD", "SE", "SF"]);
    expect(strategyLabel("B")).toBe("SB · 行业 ETF 趋势轮动");
    for (const input of ["B1", "SB1", "SB-01"]) {
      expect(strategyLabel(input)).toBe("SB-01 · 行业相对及绝对动量轮动");
    }
    expect(strategyLabel("cash")).toBe("现金观察");
    expect(strategyLabel("CUSTOM", "自定义组合")).toBe("CUSTOM · 自定义组合");
  });

  it("策略版本和研究分组使用相同前缀，其他业务编号沿用原值", () => {
    expect(strategyDisplayCode("B-V8")).toBe("SB-V08");
    expect(strategyDisplayCode("A1-EXP06")).toBe("SA-01-EXP06");
    expect(strategyDisplayCode("F2B")).toBe("SF-02-GRP-B");
    expect(strategyDisplayCode("SF2B")).toBe("SF-02-GRP-B");
    expect(strategyDisplayCode("SF-02-GRP-B")).toBe("SF-02-GRP-B");
    expect(strategyDisplayCode("SB-V08")).toBe("SB-V08");
    expect(strategyDisplayCode("S2")).toBe("S2");
    expect(strategyDisplayCode("M4")).toBe("M4");
  });

  it("按全市场、行业与主题、个股分别显示状态编号和名称", () => {
    expect(marketV5Label("M1")).toBe("MKT-01 · 普涨趋势");
    expect(marketV5Label("M4")).toBe("MKT-04 · 下跌后修复");
    expect(scopedRegimeLabel("M4", "industry")).toBe("IND-02 · 行业修复");
    expect(scopedRegimeLabel("M4", "theme")).toBe("THM-02 · 题材修复");
    expect(scopedRegimeLabel("M4", "stock")).toBe("STK-02 · 个股修复");
    expect(scopedRegimeLabel("M0", "industry")).toBe("IND-00 · 行业待分类");
    expect(scopedRegimeLabel("M2", "industry")).toBe("IND-01 · 行业上行");
    expect(scopedRegimeLabel("M5", "stock")).toBe("STK-03 · 个股下行");
    expect(scopedRegimeLabel("M6", "stock")).toBe("状态名称待核对");
    expect(marketV5Label("M9")).toBe("M9 · 市场状态名称待核对");
  });

  it("认证等级显示编号与当前所处的验证阶段", () => {
    expect(certificationLabel("L0")).toBe("CERT-00 · 经济假设");
    expect(certificationLabel("L6")).toBe("CERT-06 · 成熟策略候选");
  });

  it("历史值复用的数字在各领域有不同前缀，正常结果有独立于错误的编号", () => {
    expect(marketRangeLabel("M3c")).toBe("MKT-03-C · 高波动震荡");
    expect(recoveryPhaseLabel("PH2")).toBe("REC-02 · 右侧修复");
    expect(reversalPhaseLabel("PH2")).toBe("REV-02 · 卖压衰竭");
    expect(reversalGradeLabel("G1")).toBe("REV-GRD-01 · 非信息性抛售");
    expect(sentimentCycleLabel("S2")).toBe("SENT-02 · 扩散");
    expect(protectionStateLabel("H2")).toBe("HLD-02 · 正常调整观察");
    expect(protectionExitLabel("X2")).toBe("EXIT-02 · 优势失效");
    expect(dataLayerLabels.standard).toBe("DATA-02 · 标准数据");
    expect(trainingAttributionLabel("ERR01")).toBe("ERR-01 · 市场环境判断错误");
    expect(trainingAttributionLabel("ERR14")).toBe("OUT-01 · 正常概率性亏损");
  });
});
