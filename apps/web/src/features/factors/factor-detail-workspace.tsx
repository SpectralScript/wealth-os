"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { ApiClientError } from "@/lib/api/core";
import { fetchFactorDetail } from "@/lib/api/factor-catalog";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorAvailability } from "./factor-catalog-workspace";
import { FactorDatasetWorkspace } from "./factor-dataset-workspace";
import { FactorReadError } from "./factor-read-error";

const windows: Record<string, string> = {
  trading_sessions: "个交易日", observations: "次观测", calendar_days: "个自然日",
};
const frequencies: Record<string, string> = { daily: "日频", report: "报告期" };
const adjustments: Record<string, string> = {
  not_applicable: "不适用", raw: "未复权", forward_adjusted: "前复权",
  backward_adjusted: "后复权", total_return: "总收益",
};

export function FactorDetailWorkspace({ name }: { name: string }) {
  const { accessToken, user } = useSession();
  const detail = useQuery({
    queryKey: ["factor-detail", user?.id, name],
    queryFn: ({ signal }) => fetchFactorDetail(accessToken!, name, signal),
    enabled: Boolean(accessToken),
    retry: false,
  });
  const missing = detail.error instanceof ApiClientError && detail.error.status === 404;

  return (
    <PageStack>
      <Button asChild variant="ghost" className="w-fit">
        <Link href="/quant/factors">返回因子目录</Link>
      </Button>
      {!accessToken || detail.isPending ? (
        <LoadingState>正在读取因子详情</LoadingState>
      ) : missing ? (
        <EmptyState title="当前源码未登记该因子">请返回目录并选择已经公开的因子。</EmptyState>
      ) : detail.isError ? (
        <FactorReadError error={detail.error} retry={() => void detail.refetch()} />
      ) : (
        <FactorDefinition detail={detail.data} />
      )}
    </PageStack>
  );
}

function FactorDefinition({ detail }: { detail: OpenApiSchemas["FactorDetailRead"] }) {
  const { factor } = detail;
  const unit = detail.fields.find(({ name }) => name === detail.output_column)?.unit;
  const calendar = detail.calendar_id ?? "库未声明";
  const parameters = Object.entries(detail.parameters);
  return (
    <>
      <header className="flex min-w-0 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="break-all text-3xl font-semibold tracking-tight">{factor.name}</h1>
          <FactorAvailability supported={factor.availability_reason === null} />
        </div>
        <p className="text-sm text-muted-foreground">{factor.description}</p>
      </header>
      {factor.availability_reason ? (
        <Alert>
          <AlertTitle>自动评估受限</AlertTitle>
          <AlertDescription className="break-words">{factor.availability_reason}</AlertDescription>
        </Alert>
      ) : null}
      <FactorDatasetWorkspace factor={factor.name} />
      <div className="grid min-w-0 gap-4 lg:grid-cols-2">
        <Card className="min-w-0">
          <CardHeader>
            <CardTitle>计算口径与适用范围</CardTitle>
            <CardDescription>
              {detail.evaluation_frequency ? "当前自动评估契约适用明确选定的沪深证券范围。" : null}
              指定证券和时期的数据覆盖、权限及就绪状态需通过固定输入核验。
            </CardDescription>
          </CardHeader>
          <CardContent>
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <Definition label="定义版本" value={String(detail.version)} />
              <Definition label="自动评估频率" value={detail.evaluation_frequency ? "日频" : "未声明"} />
              <Definition label="计算方法" value={detail.calculation_id} />
              <Definition label="输出单位" value={unit ?? "库未声明"} />
              <Definition label="回看窗口" value={`${detail.window_length} ${windows[detail.window_unit] ?? detail.window_unit}`} />
              <Definition label="最低观测数" value={String(detail.minimum_observations)} />
              <Definition label="窗口末端滞后" value={`${detail.window_end_lag} ${windows[detail.window_unit] ?? detail.window_unit}`} />
              <Definition label="声明日历" value={calendar} />
              <Definition label="可知时间字段" value={detail.knowledge_time_field} />
              <Definition label="可知时间滞后" value={`${detail.eligibility_lag_sessions} 个交易日`} />
              <Definition label="价格口径" value={adjustments[detail.adjustment] ?? detail.adjustment} />
            </dl>
            {detail.hypothesis ? (
              <div className="mt-4 flex flex-col gap-2 text-sm">
                <h3 className="font-medium">经济假设</h3>
                <p>{detail.hypothesis}</p>
                {detail.assumptions.length ? <p>适用条件：{detail.assumptions.join("；")}</p> : null}
                {detail.invalidation_conditions.length ? <p>失效条件：{detail.invalidation_conditions.join("；")}</p> : null}
              </div>
            ) : null}
          </CardContent>
        </Card>
        <Card className="min-w-0">
          <CardHeader><CardTitle>固定计算参数</CardTitle></CardHeader>
          <CardContent>
            {parameters.length ? (
              <dl className="grid gap-3 text-sm">
                {parameters.map(([name, value]) => (
                  <Definition key={name} label={name} value={JSON.stringify(value)} />
                ))}
              </dl>
            ) : <p className="text-sm text-muted-foreground">库未声明固定计算参数。</p>}
          </CardContent>
        </Card>
      </div>
      <Card className="min-w-0">
        <CardHeader>
          <CardTitle>因子值的数据依赖</CardTitle>
          {detail.dependency_reason ? <CardDescription>{detail.dependency_reason} 以下为定义中的输入，标准数据绑定尚未确认。</CardDescription> : null}
        </CardHeader>
        <CardContent>
          {detail.dependencies.length ? (
            <Table aria-label="因子依赖">
              <TableHeader><TableRow><TableHead>输入字段</TableHead><TableHead>来源</TableHead><TableHead>原生频率</TableHead><TableHead>最短观察滞后</TableHead></TableRow></TableHeader>
              <TableBody>{detail.dependencies.map((item, index) => (
                <TableRow key={`${item.column}-${index}`}>
                  <TableCell>{item.column}</TableCell>
                  <TableCell>{item.sources.join("、")}</TableCell>
                  <TableCell>{item.frequency ? frequencies[item.frequency] ?? item.frequency : "未声明"}</TableCell>
                  <TableCell>{item.observation_lag_sessions === null ? "未声明" : `${item.observation_lag_sessions} 个交易日`}</TableCell>
                </TableRow>
              ))}</TableBody>
            </Table>
          ) : <p className="text-sm text-muted-foreground">公共定义未提供数据依赖。</p>}
          <Button asChild className="mt-3" size="sm" variant="outline"><Link href="/data/assets">查看标准数据</Link></Button>
        </CardContent>
      </Card>
      <Card className="min-w-0">
        <CardHeader><CardTitle>输出字段</CardTitle></CardHeader>
        <CardContent className="flex flex-col gap-4">
          <Table aria-label="因子输出字段">
            <TableHeader><TableRow><TableHead>字段</TableHead><TableHead>类型</TableHead><TableHead>单位</TableHead><TableHead>可为空</TableHead></TableRow></TableHeader>
            <TableBody>{detail.fields.map((field) => (
              <TableRow key={field.name}>
                <TableCell>{field.name}{field.name === detail.output_column ? "（因子值）" : ""}</TableCell>
                <TableCell>{field.type}</TableCell>
                <TableCell>{field.unit ?? "未声明"}</TableCell>
                <TableCell>{field.nullable ? "是" : "否"}</TableCell>
              </TableRow>
            ))}</TableBody>
          </Table>
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <Definition label="定义摘要" value={factor.definition_hash} />
            <Definition label="源码环境" value={detail.source_identity} />
          </dl>
        </CardContent>
      </Card>
    </>
  );
}

function Definition({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="break-words text-muted-foreground">{label}</dt>
      <dd className="break-all">{value}</dd>
    </div>
  );
}
