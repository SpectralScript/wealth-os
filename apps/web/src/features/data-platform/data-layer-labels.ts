import { businessNumberLabel } from "@/lib/business-number";

export const dataLayerLabels = {
  source_replica: businessNumberLabel("DATA", 1, "原始数据"),
  standard: businessNumberLabel("DATA", 2, "标准数据"),
  factors: businessNumberLabel("DATA", 3, "因子数据"),
  model_features: businessNumberLabel("DATA", 4, "模型特征"),
};
