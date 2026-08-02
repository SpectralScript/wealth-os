"use client";

import { useMutation } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { useMemo, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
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
  DataPlatformEmptyState,
  DataPlatformErrorState,
  formatDataPlatformDateTime,
  formatStandardDataPreviewValue,
} from "@/features/data-platform/data-platform-presenters";
import {
  StandardDataCodeExample,
  StandardDataDialogFrame,
  StandardDataFact,
} from "@/features/data-platform/standard-data-dialog-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { LiveStandardDataRead, StandardDataItemRead } from "@/types/data-platform";

type ItemDialogProps = {
  item: StandardDataItemRead;
  onOpenChange: (open: boolean) => void;
  open: boolean;
};

export function StandardDataItemDetailsDialog({
  item,
  onOpenChange,
  open,
}: ItemDialogProps) {
  const { notify } = useNotifications();
  const persisted = item.update_policy.storage_mode === "persisted";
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
        title={<>数据详情 · {item.name}</>}
      >
        <div className="flex flex-col gap-5">
            <div className="grid items-stretch gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <StandardDataFact label="标准数据标识" mono>{item.code}</StandardDataFact>
              <StandardDataFact label="保存方式">{persisted ? "转换为标准数据后保存" : "每次调用获取，不保存"}</StandardDataFact>
              <StandardDataFact label="更新频率">{item.update_policy.cadence}</StandardDataFact>
              <StandardDataFact label="转换器" mono>{item.converter_ref}</StandardDataFact>
            </div>

            <Alert>
              <AlertTitle>一行数据代表什么</AlertTitle>
              <AlertDescription>
                {item.grain} 唯一键：{item.primary_key.join(" + ") || "无"}。
              </AlertDescription>
            </Alert>

            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center gap-2">
                  <CardTitle>三种一致的调用方式</CardTitle>
                  <Badge>同一内部能力</Badge>
                  <Badge variant="outline">FastAPI：POST</Badge>
                  <Badge className="max-w-full font-mono font-normal" variant="outline">
                    {interfaceGuide.endpoint}
                  </Badge>
                </div>
                <CardDescription className="max-w-4xl leading-6">
                  {interfaceGuide.purpose} WealthQuant 内部调用负责全部业务规则；FastAPI 和
                  Python 策略包只转换输入输出，不会重复实现来源选择、转换或缓存逻辑。
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-6">
                <div>
                  <h3 className="mb-2 text-sm font-semibold">输入参数</h3>
                  <div className="overflow-x-auto rounded-lg border">
                    <Table>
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
                </div>

                <div>
                  <h3 className="mb-2 text-sm font-semibold">输出结构</h3>
                  <div className="overflow-x-auto rounded-lg border">
                    <Table>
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
                      <StandardDataCodeExample code={interfaceGuide.strategyExample} label="通过 wealthquant 策略包调用" onCopy={() => copy(interfaceGuide.strategyExample, "Python 策略")} />
                    </TabsContent>
                  </Tabs>
                </div>
                <div>
                  <h3 className="mb-2 text-sm font-semibold">统一输出示例</h3>
                  <StandardDataCodeExample code={interfaceGuide.responseExample} label="响应节选" onCopy={() => copy(interfaceGuide.responseExample, "响应")} />
                </div>
                <p className="text-xs leading-5 text-muted-foreground">
                  “数据详情”展示稳定的接口约定；需要调整对象、时间范围、缓存方式或预览真实数据时，请使用“查询与接入”。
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
              <CardContent className="overflow-x-auto">
                <Table>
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
                    <Button asChild className="mt-2 h-auto p-0" variant="link">
                      <a href={source.documentation_url} rel="noreferrer" target="_blank">
                        查看原始 API 文档
                        <ExternalLink aria-hidden="true" />
                      </a>
                    </Button>
                  </div>
                ))}
              </CardContent>
            </Card>

        </div>
      </StandardDataDialogFrame>
    </Dialog>
  );
}

export function LiveStandardDataAccessDialog({
  item,
  onOpenChange,
  open,
}: ItemDialogProps) {
  const { client } = useDataPlatformClient();
  const { notify } = useNotifications();
  const [limit, setLimit] = useState(100);
  const [indexScope, setIndexScope] = useState<
    "沪深重要指数" | "上证系列指数" | "深证系列指数"
  >("沪深重要指数");
  const [result, setResult] = useState<LiveStandardDataRead | null>(null);
  const payload = useMemo(
    () => ({
      ...(item.code === "live_cn_index_quotes" ? { index_scope: indexScope } : {}),
      limit,
    }),
    [indexScope, item.code, limit],
  );
  const api = `curl -X POST "$WEALTH_QUANT_API_URL/api/v1/data/standard-items/${item.code}/live" \\
  -H "Authorization: Bearer $WEALTH_QUANT_ACCESS_TOKEN" \\
  -H "Content-Type: application/json" \\
  --data '${JSON.stringify(payload)}'`;
  const internal = `from app.application.data import LiveStandardDataRequest

result = standard_data.live(
    ${JSON.stringify(item.code)},
    LiveStandardDataRequest(
        limit=${limit},${item.code === "live_cn_index_quotes" ? `\n        index_scope=${JSON.stringify(indexScope)},` : ""}
    ),
)
print(result.rows)`;
  const strategy = `from wealthquant import standard_data

rows = standard_data.live(
    ${JSON.stringify(item.code)},
    limit=${limit},${item.code === "live_cn_index_quotes" ? `\n    index_scope=${JSON.stringify(indexScope)},` : ""}
)
print(rows)`;
  const mutation = useMutation({
    mutationFn: () => client!.queryLiveStandardData(item.code, payload),
    onSuccess: (value) => {
      setResult(value);
      notify({ message: `实时查询完成，返回 ${value.row_count} 行。`, variant: "success" });
    },
  });

  async function copy(value: string, label: string) {
    await navigator.clipboard.writeText(value);
    notify({ message: `${label} 示例已复制。`, variant: "success" });
  }

  return (
    <Dialog onOpenChange={onOpenChange} open={open}>
      <StandardDataDialogFrame
        description="这项标准数据按请求实时读取外部来源，不保存原始响应，也不写入数据库缓存。"
        size="wide"
        title={<>查询与接入 · {item.name}</>}
      >
        <div className="flex flex-col gap-5">
            <Alert>
              <AlertTitle>实时直取</AlertTitle>
              <AlertDescription>
                查询会使用已配置且健康的外部数据源，并通过 {item.converter_ref} 转换为统一字段；结果只返回给本次请求，不落库。
              </AlertDescription>
            </Alert>
            <Card>
              <CardHeader>
                <CardTitle>实时预览</CardTitle>
                <CardDescription>先在这里验证配置、来源和标准字段，再把同样的参数用于策略或 Agent。</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field>
                    <FieldLabel htmlFor="live-query-limit">最多返回行数</FieldLabel>
                    <FieldDescription>范围为 1 至 5,000 行。</FieldDescription>
                    <Input
                      id="live-query-limit"
                      max={5000}
                      min={1}
                      onChange={(event) => setLimit(Math.min(5000, Math.max(1, Number(event.target.value))))}
                      type="number"
                      value={limit}
                    />
                  </Field>
                  {item.code === "live_cn_index_quotes" ? (
                    <Field>
                      <FieldLabel htmlFor="live-query-index-scope">指数范围</FieldLabel>
                      <Select onValueChange={(value) => setIndexScope(value as typeof indexScope)} value={indexScope}>
                        <SelectTrigger id="live-query-index-scope"><SelectValue /></SelectTrigger>
                        <SelectContent><SelectGroup>{["沪深重要指数", "上证系列指数", "深证系列指数"].map((scope) => <SelectItem key={scope} value={scope}>{scope}</SelectItem>)}</SelectGroup></SelectContent>
                      </Select>
                    </Field>
                  ) : null}
                </div>
                <Button disabled={!client || mutation.isPending} onClick={() => mutation.mutate()} type="button">
                  {mutation.isPending ? "正在获取" : "获取实时数据"}
                </Button>
                {mutation.isError ? (
                  <div className="flex flex-col gap-3">
                    <DataPlatformErrorState error={mutation.error} />
                    <Alert>
                      <AlertTitle>排查实时来源</AlertTitle>
                      <AlertDescription>
                        请先在左侧“外部数据源”确认 {item.sources.map((source) => source.package_name).join("、")} 已配置，且最近一次连接测试或定期健康检查通过；如果健康状态正常但仍失败，请稍后重试，并使用技术代码 source_unavailable 查询 API 日志。
                      </AlertDescription>
                    </Alert>
                  </div>
                ) : null}
                {result ? <LivePreview result={result} /> : <DataPlatformEmptyState title="尚未查询">点击“获取实时数据”后，这里会显示当前来源、获取时间和标准字段预览。</DataPlatformEmptyState>}
              </CardContent>
            </Card>
            <div className="grid gap-4 lg:grid-cols-3">
              <StandardDataCodeExample code={internal} label="WealthQuant 内部调用" onCopy={() => copy(internal, "内部调用")} />
              <StandardDataCodeExample code={api} label="FastAPI" onCopy={() => copy(api, "FastAPI")} />
              <StandardDataCodeExample code={strategy} label="wealthquant Python 策略" onCopy={() => copy(strategy, "Python 策略")} />
            </div>
            <Card>
              <CardHeader>
                <CardTitle>返回字段</CardTitle>
                <CardDescription>实时响应同样使用平台标准字段。</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                {item.fields.map((field) => (
                  <Badge className="font-mono font-normal" key={field.name} variant="secondary">{field.name}</Badge>
                ))}
              </CardContent>
            </Card>
        </div>
      </StandardDataDialogFrame>
    </Dialog>
  );
}

function LivePreview({ result }: { result: LiveStandardDataRead }) {
  const columns = Object.keys(result.rows[0] ?? {});
  return (
    <div className="overflow-hidden rounded-lg border">
      <div className="grid gap-2 border-b bg-muted/20 p-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
        <StandardDataFact className="bg-transparent" label="数据来源" mono>{result.connector_code} · {result.api_name}</StandardDataFact>
        <StandardDataFact className="bg-transparent" label="来源配置" mono>{result.source_id}</StandardDataFact>
        <StandardDataFact className="bg-transparent" label="获取时间">{formatDataPlatformDateTime(result.fetched_at)}</StandardDataFact>
        <StandardDataFact className="bg-transparent" label="返回规模">{result.row_count.toLocaleString()} 行{result.truncated ? "（已截断）" : ""}</StandardDataFact>
      </div>
      {columns.length ? (
        <div className="max-h-96 overflow-auto">
          <Table>
            <TableHeader><TableRow>{columns.map((column) => <TableHead key={column}>{column}</TableHead>)}</TableRow></TableHeader>
            <TableBody>{result.rows.map((row, index) => <TableRow key={`${result.fetched_at}:${index}`}>{columns.map((column) => <TableCell key={column}>{formatStandardDataPreviewValue(row[column])}</TableCell>)}</TableRow>)}</TableBody>
          </Table>
        </div>
      ) : (
        <p className="p-4 text-sm text-muted-foreground">外部来源本次没有返回数据。</p>
      )}
    </div>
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
  outputs: InterfaceOutput[];
  purpose: string;
  responseExample: string;
  strategyExample: string;
};

function buildInterfaceGuide(item: StandardDataItemRead): InterfaceGuide {
  const live = item.update_policy.storage_mode === "live";
  const endpoint = `/api/v1/data/standard-items/${item.code}/${live ? "live" : "read"}`;
  const rowExample = Object.fromEntries(
    item.fields.slice(0, 3).map((field) => [field.name, sampleFieldValue(field)]),
  );

  if (live) {
    const payload = {
      ...(item.code === "live_cn_index_quotes" ? { index_scope: "沪深重要指数" } : {}),
      limit: 100,
    };
    const inputs: InterfaceParameter[] = [
      {
        description: "要读取的标准数据标识；三种调用方式使用同一个值。",
        example: item.code,
        name: "item_code",
        required: true,
        type: "string",
      },
      {
        description: "最多返回的标准数据行数，范围为 1 至 5,000，默认 500。",
        example: "100",
        name: "limit",
        required: false,
        type: "integer（1～5,000）",
      },
    ];
    if (item.code === "live_cn_index_quotes") {
      inputs.push({
        description: "指定需要返回的指数范围；不填写时使用“沪深重要指数”。",
        example: "沪深重要指数",
        name: "index_scope",
        required: false,
        type: "enum",
      });
    }
    const fastApiExample = `curl -X POST "$WEALTH_QUANT_API_URL${endpoint}" \\
  -H "Authorization: Bearer $WEALTH_QUANT_ACCESS_TOKEN" \\
  -H "Content-Type: application/json" \\
  --data '${JSON.stringify(payload, null, 2)}'`;
    const internalExample = `from app.application.data import LiveStandardDataRequest

# standard_data 由应用依赖注入提供，不经过 HTTP。
result = standard_data.live(
    ${JSON.stringify(item.code)},
    LiveStandardDataRequest(
        limit=100,${item.code === "live_cn_index_quotes" ? "\n        index_scope=\"沪深重要指数\"," : ""}
    ),
)
print(result.rows)`;
    const strategyExample = `from wealthquant import standard_data

rows = standard_data.live(
    ${JSON.stringify(item.code)},
    limit=100,${item.code === "live_cn_index_quotes" ? "\n    index_scope=\"沪深重要指数\"," : ""}
)
print(rows)`;
    const responseExample = JSON.stringify(
      {
        api_name: item.sources[0]?.api_name ?? "<SOURCE_API>",
        connector_code: item.sources[0]?.connector_code ?? "<CONNECTOR>",
        fetched_at: "2026-08-01T10:00:00+08:00",
        item_code: item.code,
        row_count: 1,
        rows: [rowExample],
        source_id: "<SOURCE_ID>",
        truncated: false,
      },
      null,
      2,
    );
    return {
      endpoint,
      fastApiExample,
      internalExample,
      inputs,
      outputs: [
        { description: "实际使用的外部数据源配置标识。", name: "source_id", type: "string" },
        { description: "连接器标识，例如 akshare 或 tushare。", name: "connector_code", type: "string" },
        { description: "本次调用的原始包 API。", name: "api_name", type: "string" },
        { description: "外部数据实际获取完成的时间。", name: "fetched_at", type: "datetime" },
        { description: "返回的标准数据行数。", name: "row_count", type: "integer" },
        { description: "转换后的标准数据；每行字段见下方“标准字段”。", name: "rows", type: "object[]" },
        { description: "是否因行数上限而截断。", name: "truncated", type: "boolean" },
      ],
      purpose: `${item.description} 每次调用都会从固定外部来源读取并立即转换，只返回本次结果，不保存原始响应，也不写数据库缓存。`,
      responseExample,
      strategyExample,
    };
  }

  const objectExample = standardDataObjectExample(item.update_policy.object_id_parameter);
  const payload = {
    end: "2026-08-01T00:00:00+08:00",
    filters: [],
    limit: 500,
    object_ids: item.update_policy.requires_object_ids ? [objectExample] : [],
    refresh: "if_stale",
    start: "2026-07-01T00:00:00+08:00",
  };
  const fastApiExample = `curl -X POST "$WEALTH_QUANT_API_URL${endpoint}" \\
  -H "Authorization: Bearer $WEALTH_QUANT_ACCESS_TOKEN" \\
  -H "Content-Type: application/json" \\
  --data '${JSON.stringify(payload, null, 2)}'`;
  const internalExample = `from datetime import datetime

from app.application.data import StandardDataReadRequest

# standard_data 由应用依赖注入提供，不经过 HTTP。
result = standard_data.read(
    ${JSON.stringify(item.code)},
    StandardDataReadRequest(
        object_ids=${item.update_policy.requires_object_ids ? `(${JSON.stringify(objectExample)},)` : "()"},
        start=datetime.fromisoformat("2026-07-01T00:00:00+08:00"),
        end=datetime.fromisoformat("2026-08-01T00:00:00+08:00"),
        refresh="if_stale",
        limit=500,
    ),
)
print(result.cache_status, result.fresh_until, result.rows)`;
  const strategyExample = `from wealthquant import standard_data

rows = standard_data.read(
    ${JSON.stringify(item.code)},
    object_ids=${item.update_policy.requires_object_ids ? `(${JSON.stringify(objectExample)},)` : "()"},
    count=30,
)
print(rows)`;
  const responseExample = JSON.stringify(
    {
      cache_scope: item.update_policy.cache_scope,
      cache_status: "hit",
      fetched_at: "2026-08-01T09:30:00+08:00",
      fresh_until: standardDataFreshUntilExample(item),
      item_code: item.code,
      object_ids: item.update_policy.requires_object_ids ? [objectExample] : [],
      row_count: 1,
      rows: [rowExample],
      truncated: false,
    },
    null,
    2,
  );
  const inputs: InterfaceParameter[] = [
    { description: "要读取的标准数据标识；三种调用方式使用同一个值。", example: item.code, name: "item_code", required: true, type: "string" },
    ...(item.update_policy.requires_object_ids
      ? [{ description: `要读取的${standardDataObjectLabel(item)}；仅拉取这些对象，单次最多 100 个。`, example: objectExample, name: "object_ids", required: true, type: "string[]（1～100 项）" }]
      : []),
    { description: "数据范围开始时间，必须包含时区。查询界面的日期会转换为本地时区当天 00:00。", example: "2026-07-01T00:00:00+08:00", name: "start", required: true, type: "datetime（RFC 3339）" },
    { description: "数据范围结束时间（不包含该时刻），必须晚于 start，且必须包含时区。", example: "2026-08-01T00:00:00+08:00", name: "end", required: true, type: "datetime（RFC 3339）" },
    { description: "if_stale 优先使用有效缓存；cache_only 绝不访问外部 API；force 忽略缓存并重新拉取。", example: "if_stale", name: "refresh", required: false, type: "enum：if_stale | cache_only | force" },
    { description: "按标准字段筛选，最多 20 个条件。界面会依据字段类型生成枚举、日期、数值或文本输入控件。", example: '[{"field":"is_open","operator":"eq","values":[true]}]', name: "filters", required: false, type: "filter[]（每项最多 100 个值）" },
    { description: "最多返回 1 至 20,000 行，默认 5,000。", example: "500", name: "limit", required: false, type: "integer（1～20,000）" },
  ];
  return {
    endpoint,
    fastApiExample,
    internalExample,
    inputs,
    outputs: [
      { description: "缓存结果：全部命中、部分命中或本次已更新。", name: "cache_status", type: "string" },
      { description: "缓存划分维度，例如证券、指数、基金或指标。", name: "cache_scope", type: "string" },
      { description: "本次实际读取的对象代码或名称。", name: "object_ids", type: "string[]" },
      { description: "缓存数据的获取时间。", name: "fetched_at", type: "datetime" },
      { description: "缓存有效截止时间；在此之前相同范围直接读取数据库。", name: "fresh_until", type: "datetime" },
      { description: "返回的标准数据；每行字段见下方“标准字段”。", name: "rows", type: "object[]" },
      { description: "返回的标准数据行数。", name: "row_count", type: "integer" },
      { description: "是否因行数上限而截断。", name: "truncated", type: "boolean" },
    ],
    purpose: `${item.description} 日常调用会先按${standardDataCacheScopeLabel(item.update_policy.cache_scope)}和时间范围检查数据库缓存；在当前数据项的缓存有效截止时间前直接返回，只有缺失或过期时才调用固定外部来源。`,
    responseExample,
    strategyExample,
  };
}

function sampleFieldValue(field: StandardDataItemRead["fields"][number]): boolean | number | string | null {
  if (field.example !== undefined && field.example !== null) return field.example;
  const normalizedType = field.type.toLowerCase();
  if (field.name === "ts_code") return "000001.SZ";
  if (field.type === "date") return "2026-07-31";
  if (field.type === "datetime") return "2026-07-31T15:00:00+08:00";
  if (normalizedType.includes("bool")) return true;
  if (normalizedType.includes("int")) return 1000;
  if (["decimal", "double", "float", "number", "numeric"].some((value) => normalizedType.includes(value))) return 12.34;
  if (normalizedType.includes("null")) return null;
  return `<${field.name}>`;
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

function standardDataCacheScopeLabel(scope: StandardDataItemRead["update_policy"]["cache_scope"]) {
  const labels = { exchange: "交易所", fund: "基金", global: "整项数据", index: "指数", instrument: "证券", market: "市场", series: "指标" } as const;
  return labels[scope ?? "global"];
}

function standardDataObjectExample(parameter: string | null) {
  const examples: Record<string, string> = { api_name: "macro_china_gdp", exchange: "SSE", index_code: "000300.SH", indicator: "隔夜", ts_code: "000001.SZ" };
  return examples[parameter ?? ""] ?? "000001.SZ";
}

function standardDataObjectLabel(item: StandardDataItemRead) {
  const parameter = item.update_policy.object_id_parameter;
  if (parameter === "exchange") return "交易所代码";
  if (parameter === "index_code" || item.update_policy.cache_scope === "index") return "指数代码";
  if (parameter === "ts_code") {
    return item.update_policy.cache_scope === "fund" ? "基金代码" : "证券代码";
  }
  if (parameter === "api_name") return "原始 API 名称";
  if (parameter === "indicator") return "利率期限";
  return `${standardDataCacheScopeLabel(item.update_policy.cache_scope)}代码或名称`;
}

function standardDataFreshUntilExample(item: StandardDataItemRead) {
  const policy = item.update_policy.expiration_policy;
  if (!policy) {
    return "2026-08-01T09:30:00+08:00";
  }
  if (policy.mode === "duration") {
    return "2026-08-01T10:30:00+08:00";
  }
  const cutoff = policy.cutoff_time ?? "18:30";
  if (policy.mode === "monthly_cutoff") {
    return `2026-09-${String(policy.day_of_month ?? 1).padStart(2, "0")}T${cutoff}:00+08:00`;
  }
  if (policy.mode === "weekly_cutoff") {
    return `2026-08-07T${cutoff}:00+08:00`;
  }
  return `2026-08-03T${cutoff}:00+08:00`;
}

function sourceRoleLabel(role: string) {
  if (role === "primary") {
    return "主来源";
  }
  if (role === "supplement") {
    return "补充来源";
  }
  if (role === "fallback") {
    return "备用来源";
  }
  if (role === "validation" || role === "cross_check") {
    return "交叉核对";
  }
  return role;
}
