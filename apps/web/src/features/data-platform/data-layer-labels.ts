import { businessNumberLabel } from "@/lib/business-number";

export const dataLayerLabels = {
  source_replica: businessNumberLabel("DATA", 1, "原始数据副本"),
  standard: businessNumberLabel("DATA", 2, "标准数据"),
  derived: businessNumberLabel("DATA", 3, "派生数据"),
  application_dataset: businessNumberLabel("DATA", 4, "应用数据集"),
};
