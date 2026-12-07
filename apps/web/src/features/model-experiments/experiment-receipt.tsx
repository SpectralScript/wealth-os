import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { ExperimentPreview } from "@/lib/api/model-experiments";
import { predictionLabelName } from "@/lib/api/prediction-research";

const partitions = [
  { key: "training", label: "训练", purpose: "拟合模型参数" },
  { key: "validation", label: "验证", purpose: "比较配置和选择模型" },
  { key: "test", label: "锁定测试", purpose: "模型选定后评估泛化表现" },
] as const;

const historyLabels: Record<string, string> = {
  complete: "完整历史",
  current_restated: "当前重述",
};

export function ExperimentReceipt({ snapshot, saved = false }: {
  snapshot: ExperimentPreview;
  saved?: boolean;
}) {
  const { plan, receipt } = snapshot;
  const digests = [
    ["实验摘要", snapshot.snapshot_hash],
    ["固定配置", snapshot.configuration_hash],
    ["数据集", receipt.dataset_id],
    ["数据集快照", receipt.dataset_snapshot_id],
    ["源码环境", receipt.source_identity],
    ["实现版本", receipt.implementation_reference],
    ["标签定义", receipt.label_definition_hash],
    ["模型规格", receipt.model_spec_hash],
    ["切分规格", receipt.split_spec_hash],
    ["切分计划", receipt.split_plan_hash],
    ["交易日历", receipt.calendar_hash],
    ["测试成员摘要", receipt.holdout_membership_hash],
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>{saved ? plan.name : "预检通过"}</CardTitle>
        <CardDescription>{saved ? "已保存实验规格" : "确认区间和用途后保存实验规格。"}</CardDescription>
      </CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        <p className="whitespace-pre-wrap break-words text-sm">{plan.objective}</p>
        <dl className="grid min-w-0 gap-3 text-sm sm:grid-cols-2">
          <div><dt className="text-muted-foreground">锁定的数据集</dt><dd className="break-words">{snapshot.dataset_name}</dd></div>
          <div><dt className="text-muted-foreground">特征</dt><dd className="break-words">{receipt.feature_fields.join("、")}</dd></div>
          <div><dt className="text-muted-foreground">标签</dt><dd className="break-words">{predictionLabelName(plan.label)}</dd></div>
          <div><dt className="text-muted-foreground">模型与参数</dt>
            <dd className="break-words">Ridge · α {plan.parameters.alpha} · {plan.parameters.fit_intercept ? "拟合截距" : "固定零截距"} · 种子 {plan.random_seed}</dd>
          </div>
          <div><dt className="text-muted-foreground">历史口径</dt><dd className="break-all">{historyLabels[receipt.history_mode] ?? receipt.history_mode}</dd></div>
          <div><dt className="text-muted-foreground">冻结时点</dt><dd className="break-all">{receipt.dataset_as_of}</dd></div>
        </dl>
        <ul aria-label="训练、验证和锁定测试" className="grid min-w-0 gap-3 sm:grid-cols-3">
          {partitions.map(({ key, label, purpose }) => {
            const partition = receipt[key];
            return (
              <li className="min-w-0 rounded-md border p-3 text-sm" key={key}>
                <h3 className="font-medium">{label}</h3>
                <p className="text-muted-foreground">{purpose}</p>
                <p className="mt-2 tabular-nums">
                  <time>{partition.start}</time>{partition.end !== partition.start ? <> 至 <time>{partition.end}</time></> : null}
                </p>
                <p className="text-muted-foreground">{partition.sample_count} 个样本</p>
              </li>
            );
          })}
        </ul>
        <p className="text-sm text-muted-foreground">
          边界清除 {plan.windows.purge_sessions} 个会话，隔离 {plan.windows.embargo_sessions} 个会话。
          共清除 {receipt.purged_training_samples} 个训练样本。
        </p>
        <details className="min-w-0 text-sm">
          <summary className="cursor-pointer text-foreground">查看固定身份</summary>
          <dl className="mt-3 grid min-w-0 gap-3 sm:grid-cols-2">
            {digests.map(([label, value]) => (
              <div className="min-w-0" key={label}>
                <dt className="text-muted-foreground">{label}</dt>
                <dd className="break-all font-mono text-xs">{value}</dd>
              </div>
            ))}
          </dl>
        </details>
      </CardContent>
    </Card>
  );
}
