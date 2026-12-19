import { ContentLayout } from "@/components/ui/content-layout";
import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { dataLayerLabels } from "./data-layer-labels";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import type { StandardDataItemRead } from "@/types/data-platform";

const SHAPE_LABELS = {
  append_timeseries: "追加时序",
  document_index: "文档索引",
  effective_intervals: "有效区间",
  mutable_series: "可变序列",
  revisioned_facts: "修订事实",
  small_revisioned_series: "小型修订序列",
  small_snapshot: "小型快照",
} as const;

const WRITE_MODE_LABELS = {
  append_revision: "修订只追加",
  snapshot_replace: "整代快照替换",
  upsert_by_primary_key: "按主键幂等写入",
} as const;

const PARTITION_LABELS = {
  month: "按月",
  none: "不按时间切分",
  year: "按年",
} as const;

const COVERAGE_LABELS = {
  partition: "对象 + 固定自然分区",
  snapshot: "完整快照代次",
} as const;

const PARTITION_FIELD_LABELS: Record<string, string> = {
  day: "自然日",
  month: "自然月",
  snapshot: "整项快照",
  year: "自然年",
};

const LOAD_MODE_LABELS = {
  append_partition: "完整分区追加",
  mutable_window: "可变窗口重算",
  revision_append: "修订版本追加",
  snapshot_replace: "完整快照替换",
} as const;

export function StandardDataStorageStrategyDetails({
  className,
  item,
  surface = false,
}: {
  className?: string;
  item: StandardDataItemRead;
  surface?: boolean;
}) {
  const strategy = item.storage_strategy;
  if (!strategy) {
    return null;
  }

  const content = (
    <ContentLayout>
      <div>
        <p className="mb-2 text-xs text-muted-foreground">数据库唯一主键</p>
        <InlineGroup align="stretch">
          {strategy.primary_key_fields.map((fieldName) => (
            <FieldBadge fieldName={fieldName} item={item} key={fieldName} />
          ))}
        </InlineGroup>
      </div>

      <div className="grid gap-3 lg:grid-cols-2">
        <PartitionRule
          fields={strategy.logical_partition_fields}
          item={item}
          label={`逻辑请求分区（${strategy.logical_partition_fields.length}/3 维）`}
          rule={strategy.logical_partition_rule}
        />
        <PartitionRule
          fields={strategy.physical_partition_fields}
          item={item}
          label={`物理存储分区（${strategy.physical_partition_fields.length}/3 维）`}
          rule={strategy.physical_partition_rule}
        />
      </div>

      <ContentLayout layout="pair" spacing="compact">
        <StrategyFact label="存储形态" value={SHAPE_LABELS[strategy.shape]} />
        <StrategyFact label="写入方式" value={WRITE_MODE_LABELS[strategy.write_mode]} />
        <StrategyFact label="覆盖完整性" value={COVERAGE_LABELS[strategy.coverage_mode]} />
        <StrategyFact label="物理时间切分" value={PARTITION_LABELS[strategy.partition_granularity]} />
        <StrategyFact label="分区业务时区" value={strategy.partition_timezone} />
        <StrategyFact label="分区加载模式" value={LOAD_MODE_LABELS[strategy.load_mode]} />
      </ContentLayout>

      <div>
        <p className="mb-2 text-xs text-muted-foreground">存储查询索引字段</p>
        <InlineGroup align="stretch">
          {strategy.lookup_index_fields.map((fieldName) => (
            <FieldBadge fieldName={fieldName} item={item} key={fieldName} variant="outline" />
          ))}
        </InlineGroup>
      </div>

      <div className="grid gap-3 lg:grid-cols-2">
        <StrategyFact label="重复发现与幂等写入" value={strategy.duplicate_detection} />
        <StrategyFact label={`本地查缺与${dataLayerLabels.source_replica}拉取`} value={strategy.missing_range_rule} />
      </div>
    </ContentLayout>
  );

  if (!surface) {
    return <div className={className}>{content}</div>;
  }

  return (
    <Card className={className}>
      <CardHeading title="主键与分区规则"
        description="逻辑请求分区最多 3 维；物理文件优先按时间桶组织，业务主键只负责行级唯一性。" />
      <CardContent>{content}</CardContent>
    </Card>
  );
}

function PartitionRule({
  fields,
  item,
  label,
  rule,
}: {
  fields: string[];
  item: StandardDataItemRead;
  label: string;
  rule: string;
}) {
  return (
    <div className="flex flex-col gap-2 rounded-lg bg-muted/50 p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <InlineGroup align="stretch">
        {fields.length ? (
          fields.map((fieldName) => (
            <FieldBadge fieldName={fieldName} item={item} key={fieldName} variant="outline" />
          ))
        ) : (
          <Badge variant="outline">不切物理目录</Badge>
        )}
      </InlineGroup>
      <p className="text-sm leading-6">{rule}</p>
    </div>
  );
}

function FieldBadge({
  fieldName,
  item,
  variant = "secondary",
}: {
  fieldName: string;
  item: StandardDataItemRead;
  variant?: "outline" | "secondary";
}) {
  const field = item.fields.find((candidate) => candidate.name === fieldName);
  const displayName = field?.display_name ?? PARTITION_FIELD_LABELS[fieldName] ?? fieldName;
  return (
    <Badge className="gap-1.5" variant={variant}>
      <span>{displayName}</span>
      <span className="font-mono font-normal text-muted-foreground">{fieldName}</span>
    </Badge>
  );
}

function StrategyFact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-muted/50 p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 text-sm leading-6 break-words">{value}</p>
    </div>
  );
}
