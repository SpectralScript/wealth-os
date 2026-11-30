"use client";

import { ExternalLink } from "lucide-react";
import { useMemo, type RefObject } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { dataLayerLabels } from "./data-layer-labels";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { useNotifications } from "@/components/ui/notification";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  StandardDataCodeExample,
  StandardDataDialogFrame,
  StandardDataFact,
} from "@/features/data-platform/standard-data-dialog-frame";
import { StandardDataStorageStrategyDetails } from "@/features/data-platform/standard-data-storage-strategy";
import type { StandardDataItemRead } from "@/types/data-platform";

type ItemDialogProps = {
  item: StandardDataItemRead;
  onOpenChange: (open: boolean) => void;
  open: boolean;
  returnFocusRef?: RefObject<HTMLElement | null>;
};

export function StandardDataItemDetailsDialog({
  item,
  onOpenChange,
  open,
  returnFocusRef,
}: ItemDialogProps) {
  const { notify } = useNotifications();
  const interfaceGuide = useMemo(() => buildInterfaceGuide(item), [item]);

  async function copy(value: string, label: string) {
    await navigator.clipboard.writeText(value);
    notify({ message: `${label} 示例已复制。`, variant: "success" });
  }

  return (
    <Dialog onOpenChange={onOpenChange} open={open}>
      <StandardDataDialogFrame
        description="先了解这项数据能解决什么问题、怎样调用，再查看统一字段、固定来源和转换规则。"
        size="wide"
        returnFocusRef={returnFocusRef}
        title={<>数据详情 · {item.name}</>}
      >
        <div className="flex flex-col gap-5">
            <div className="grid items-stretch gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <StandardDataFact label="标准数据标识" mono>{item.code}</StandardDataFact>
              <StandardDataFact label="保存方式">转换为标准数据后保存</StandardDataFact>
              <StandardDataFact label="更新频率">{item.update_policy.cadence}</StandardDataFact>
              <StandardDataFact label="转换器" mono>{item.converter_ref}</StandardDataFact>
            </div>

            <Alert>
              <AlertTitle>一行数据代表什么</AlertTitle>
              <AlertDescription>
                {item.grain} 唯一键：{item.primary_key.join(" + ") || "无"}。
              </AlertDescription>
            </Alert>

            {item.storage_strategy ? (
              <StandardDataStorageStrategyDetails item={item} surface />
            ) : null}

            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center gap-2">
                  <CardTitle>三种一致的调用方式</CardTitle>
                  <Badge>同一内部能力</Badge>
                  <Badge variant="outline">FastAPI：{interfaceGuide.method}</Badge>
                  <Badge className="max-w-full font-mono font-normal" variant="outline">
                    {interfaceGuide.endpoint}
                  </Badge>
                </div>
                <CardDescription className="max-w-4xl leading-6">
                  {interfaceGuide.purpose} {Object.values(dataLayerLabels).join("、")}的快照、质量和血缘由 WealthQuant 生成。
                  FastAPI 提供平台鉴权后的适配能力。
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-6">
                <div>
                  <h3 className="mb-2 text-sm font-semibold">输入参数</h3>
                  <Table containerClassName="rounded-lg border" scrollLabel="数据接口输入参数滚动区">
                    <TableHeader>
                      <TableRow>
                        <TableHead>参数</TableHead>
                        <TableHead>类型 / 格式</TableHead>
                        <TableHead className="whitespace-nowrap">是否必填</TableHead>
                        <TableHead>说明</TableHead>
                        <TableHead>示例</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {interfaceGuide.inputs.map((input) => (
                        <TableRow key={input.name}>
                          <TableCell className="whitespace-nowrap font-mono text-xs">{input.name}</TableCell>
                          <TableCell className="min-w-36 text-xs">{input.type}</TableCell>
                          <TableCell className="whitespace-nowrap">{input.required ? "必填" : "可选"}</TableCell>
                          <TableCell className="min-w-72 text-sm text-muted-foreground">{input.description}</TableCell>
                          <TableCell className="whitespace-nowrap font-mono text-xs">{input.example}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>

                <div>
                  <h3 className="mb-2 text-sm font-semibold">输出结构</h3>
                  <Table containerClassName="rounded-lg border" scrollLabel="数据接口返回字段滚动区">
                    <TableHeader>
                      <TableRow>
                        <TableHead>响应字段</TableHead>
                        <TableHead>类型</TableHead>
                        <TableHead>说明</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {interfaceGuide.outputs.map((output) => (
                        <TableRow key={output.name}>
                          <TableCell className="whitespace-nowrap font-mono text-xs">{output.name}</TableCell>
                          <TableCell className="whitespace-nowrap font-mono text-xs">{output.type}</TableCell>
                          <TableCell className="min-w-72 text-sm text-muted-foreground">{output.description}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>

                <div>
                  <h3 className="mb-2 text-sm font-semibold">调用样例</h3>
                  <Tabs defaultValue="internal">
                    <TabsList className="grid h-auto w-full grid-cols-3 sm:w-fit">
                      <TabsTrigger className="text-xs sm:text-sm" value="internal">内部调用</TabsTrigger>
                      <TabsTrigger className="text-xs sm:text-sm" value="fastapi">FastAPI</TabsTrigger>
                      <TabsTrigger className="text-xs sm:text-sm" value="strategy">Python 策略</TabsTrigger>
                    </TabsList>
                    <TabsContent value="internal">
                      <StandardDataCodeExample code={interfaceGuide.internalExample} label="WealthQuant 内部调用" onCopy={() => copy(interfaceGuide.internalExample, "内部调用")} />
                    </TabsContent>
                    <TabsContent value="fastapi">
                      <StandardDataCodeExample code={interfaceGuide.fastApiExample} label="通过 HTTP 调用" onCopy={() => copy(interfaceGuide.fastApiExample, "FastAPI")} />
                    </TabsContent>
                    <TabsContent value="strategy">
                      <StandardDataCodeExample code={interfaceGuide.strategyExample} label="通过 wealth_quant 包调用" onCopy={() => copy(interfaceGuide.strategyExample, "Python 策略")} />
                    </TabsContent>
                  </Tabs>
                </div>
                <div>
                  <h3 className="mb-2 text-sm font-semibold">统一输出示例</h3>
                  <StandardDataCodeExample code={interfaceGuide.responseExample} label="响应节选" onCopy={() => copy(interfaceGuide.responseExample, "响应")} />
                </div>
                <p className="text-xs leading-5 text-muted-foreground">
                  “数据详情”展示稳定接口；持久化数据的构建与有界读取必须绑定 WealthQuant DataContract、Snapshot 和 partition key。
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>标准字段（{item.fields.length}）</CardTitle>
                <CardDescription>
                  这些是转换完成后向策略和 Agent 提供的统一字段，不是外部包的原始字段。
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Table scrollLabel="标准字段表格滚动区">
                  <TableHeader>
                    <TableRow>
                      <TableHead>字段</TableHead>
                      <TableHead>含义</TableHead>
                      <TableHead>类型 / 格式</TableHead>
                      <TableHead>可选值 / 示例</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {item.fields.map((field) => (
                      <TableRow key={field.name}>
                        <TableCell>
                          <p className="font-medium">{field.display_name}</p>
                          <p className="font-mono text-xs text-muted-foreground">
                            {field.name}
                          </p>
                        </TableCell>
                        <TableCell className="min-w-64 text-sm text-muted-foreground">
                          {field.description}
                          {field.nullable ? "（可能为空）" : ""}
                        </TableCell>
                        <TableCell className="whitespace-nowrap font-mono text-xs">
                          <p>{standardDataFieldTypeLabel(field)}</p>
                          {field.format ? <p className="mt-1 text-muted-foreground">{field.format}</p> : null}
                          {field.unit ? <p className="mt-1 text-muted-foreground">单位：{field.unit}</p> : null}
                        </TableCell>
                        <TableCell className="min-w-56 text-xs">
                          {field.allowed_values?.length ? (
                            <div className="flex max-w-md flex-wrap gap-1.5">
                              {field.allowed_values.map((option) => (
                                <Badge key={String(option.value)} variant="secondary">
                                  {option.label} · <span className="font-mono">{String(option.value)}</span>
                                </Badge>
                              ))}
                            </div>
                          ) : (
                            <span className="font-mono text-muted-foreground">
                              {field.example === undefined || field.example === null
                                ? "—"
                                : String(field.example)}
                            </span>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>固定来源与转换分工</CardTitle>
                <CardDescription>{item.fusion_strategy}</CardDescription>
              </CardHeader>
              <CardContent className="grid gap-3 lg:grid-cols-2">
                {item.sources.map((source) => (
                  <div
                    className="rounded-lg border p-4"
                    key={`${source.connector_code}:${source.api_name}`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-medium">
                        {source.package_name} · {source.api_name}
                      </p>
                      <Badge variant="outline">{sourceRoleLabel(source.role)}</Badge>
                    </div>
                    <p className="mt-2 text-sm text-muted-foreground">
                      {source.description}
                    </p>
                    <p className="mt-2 text-xs text-muted-foreground">
                      提供字段：{source.provides_fields.join("、") || "按接口完整转换"}
                    </p>
                    {source.documentation_url ? <Button asChild className="mt-2 h-auto p-0" variant="link">
                      <a href={source.documentation_url} rel="noreferrer" target="_blank">
                        查看来源 API 文档
                        <ExternalLink aria-hidden="true" />
                      </a>
                    </Button> : null}
                  </div>
                ))}
              </CardContent>
            </Card>

        </div>
      </StandardDataDialogFrame>
    </Dialog>
  );
}

type InterfaceParameter = {
  description: string;
  example: string;
  name: string;
  required: boolean;
  type: string;
};

type InterfaceOutput = {
  description: string;
  name: string;
  type: string;
};

type InterfaceGuide = {
  endpoint: string;
  fastApiExample: string;
  internalExample: string;
  inputs: InterfaceParameter[];
  method: "GET" | "POST";
  outputs: InterfaceOutput[];
  purpose: string;
  responseExample: string;
  strategyExample: string;
};

function buildInterfaceGuide(item: StandardDataItemRead): InterfaceGuide {
  const endpoint = `/api/v1/quant/data/snapshots?layer=standard&asset_key=${item.code}&limit=100`;
  const fastApiExample = `curl "$WEALTH_OS_API_URL${endpoint}" \\
  -H "Authorization: Bearer $WEALTH_OS_ACCESS_TOKEN"`;
  const internalExample = `from app.application.quant_gateway import QuantDataCatalogRequest

# gateway 由 WealthOS 依赖注入；应用层不直接导入 WealthQuant。
snapshots = gateway.list_data_snapshots(
    QuantDataCatalogRequest(
        layer="standard",
        asset_key=${JSON.stringify(item.code)},
        limit=100,
    )
)
print(snapshots[0].identity.snapshot_id if snapshots else "no snapshot")`;
  const strategyExample = `import os

from wealth_quant import QuantConfig, open_quant
from wealth_quant.data import AssetKey, DataLayer, ManifestCatalogQuery

with open_quant(QuantConfig(root=os.environ["WEALTH_QUANT_RUNTIME_ROOT"])) as quant:
    snapshots = quant.data.catalog(
        ManifestCatalogQuery(
            layer=DataLayer.STANDARD,
            asset_key=AssetKey(${JSON.stringify(item.code)}),
            limit=100,
        )
    )
    print(snapshots[0].manifest.snapshot_id if snapshots else "no snapshot")`;
  const responseExample = JSON.stringify(
    [{
      as_of: "2026-08-01T00:00:00Z",
      byte_count: 4096,
      disposition: "canonical",
      identity: {
        asset_key: item.code,
        contract_hash: `sha256:${"1".repeat(64)}`,
        contract_version: 1,
        layer: "standard",
        manifest_hash: `sha256:${"2".repeat(64)}`,
        snapshot_id: "<snapshot_id>",
      },
      input_snapshot_ids: ["<l1_snapshot_id>"],
      partition_count: 1,
      partitions: [{ partition_key: { month: "2026-07" }, row_count: 1 }],
      quality_status: "pass",
      row_count: 1,
    }],
    null,
    2,
  );
  const inputs: InterfaceParameter[] = [
    { description: `固定为${dataLayerLabels.standard}层。`, example: "standard", name: "layer", required: true, type: "string" },
    { description: "WealthQuant 资产标识。", example: item.code, name: "asset_key", required: true, type: "string" },
    { description: "最多返回的不可变 Snapshot 数量。", example: "100", name: "limit", required: false, type: "integer（1～1,000）" },
    { description: "默认排除质量隔离的 Snapshot。", example: "false", name: "include_quarantine", required: false, type: "boolean" },
  ];
  return {
    endpoint,
    fastApiExample,
    internalExample,
    inputs,
    method: "GET",
    outputs: [
      { description: "Snapshot、资产、层级、契约与 manifest 的稳定身份。", name: "identity", type: "object" },
      { description: "canonical 或 quarantine。", name: "disposition", type: "string" },
      { description: "pass、warn 或 fail。", name: "quality_status", type: "string" },
      { description: "Snapshot 数据截至时间。", name: "as_of", type: "datetime" },
      { description: "不可变分区键、时间范围、hash 和上游引用。", name: "partitions", type: "object[]" },
      { description: `冻结的直接上游${dataLayerLabels.source_replica}快照。`, name: "input_snapshot_ids", type: "string[]" },
      { description: "Snapshot 总行数与字节数。", name: "row_count / byte_count", type: "integer" },
    ],
    purpose: `${item.description} 目录只读展示 WealthQuant 的${dataLayerLabels.standard}快照；构建由本地 wealth_quant 或 Quant Worker 完成，不再调用 WealthOS 旧物化 writer。`,
    responseExample,
    strategyExample,
  };
}

function standardDataFieldTypeLabel(field: StandardDataItemRead["fields"][number]) {
  const labels = {
    boolean: "布尔值",
    date: "日期",
    datetime: "日期时间",
    decimal: "高精度数值",
    float: "数值",
    integer: "整数",
    string: field.allowed_values?.length ? "枚举" : "文本",
  } as const;
  return labels[field.type];
}

function sourceRoleLabel(role: string) {
  if (role === "primary") {
    return "固定来源";
  }
  if (role === "component") {
    return "必需组合输入";
  }
  return role;
}
