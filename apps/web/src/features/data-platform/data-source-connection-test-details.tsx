import { Fragment } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert, ApiErrorDetailBlock } from "@/components/ui/api-error";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Separator } from "@/components/ui/separator";
import { StatusPill } from "@/components/ui/status-pill";
import type {
  SourceConnectorRead,
  SourceConnectionTestRead,
  SourceHealthCheckBatchRead,
} from "@/types/data-platform";
import type { ApiErrorDetail } from "@/lib/api/core";

type ConnectionTestDetailsProps = {
  connector: SourceConnectorRead | null;
  healthResult?: SourceHealthCheckBatchRead | null;
  pending: boolean;
  requestError?: unknown;
  result?: SourceConnectionTestRead | null;
};

type ConnectionTestItem = {
  error: ApiErrorDetail | null;
  key: string;
  kind: string;
  latencyMs: number;
  status: string;
  streamKey: string | null;
};

export function ConnectionTestDetails({
  connector,
  healthResult = null,
  pending,
  requestError = null,
  result = null,
}: ConnectionTestDetailsProps) {
  if (pending) {
    return (
      <Alert>
        <AlertTitle>正在测试连接</AlertTitle>
        <AlertDescription>
          正在检查外部服务、凭证、读取权限和返回数据结构。
        </AlertDescription>
      </Alert>
    );
  }
  if (requestError) {
    return <ApiErrorAlert error={requestError} fallbackTitle="连接测试未完成" />;
  }

  const items = connectionTestItems(connector, result, healthResult);
  if (items.length === 0) {
    return null;
  }
  const healthy = items.every((item) => item.status === "healthy");
  const healthyCount = items.filter((item) => item.status === "healthy").length;

  return (
    <Alert variant={healthy ? "default" : "destructive"}>
      <AlertTitle>{healthy ? "连接测试通过" : "连接测试未通过"}</AlertTitle>
      <AlertDescription>
        <p>
          共检查 {items.length} 项，{healthyCount} 项通过
          {healthy ? "，当前配置可以访问受支持的来源 API。" : "。请根据下方详情逐项排查。"}
        </p>
        <div className="mt-3 flex min-w-0 flex-col gap-3 text-foreground">
          {items.map((item, index) => {
            const stream = connector?.streams.find(
              (candidate) => candidate.stream_key === item.streamKey,
            );
            const passed = item.status === "healthy";
            return (
              <Fragment key={item.key}>
                {index > 0 ? <Separator /> : null}
                <section
                  aria-label={`${stream?.display_name ?? item.streamKey ?? "连接"}测试详情`}
                  className="min-w-0"
                >
                  <InlineGroup align="start" justify="between">
                    <div className="min-w-0">
                      <p className="break-words font-medium">
                        {stream?.display_name ?? item.streamKey ?? "数据读取检查"}
                      </p>
                      {item.streamKey ? (
                        <p className="break-all font-mono text-xs text-muted-foreground">
                          {item.streamKey}
                        </p>
                      ) : null}
                    </div>
                    <span className="shrink-0">
                      <StatusPill tone={passed ? "ok" : "failed"}>
                        {passed ? "通过" : "未通过"}
                      </StatusPill>
                    </span>
                  </InlineGroup>
                  <dl className="mt-2 grid gap-x-4 gap-y-2 text-xs md:grid-cols-3 [&>*]:min-w-0">
                    <TestDetailItem label="检查内容" value={healthKindLabel(item.kind)} />
                    <TestDetailItem label="响应时间" value={`${item.latencyMs} 毫秒`} />
                    <TestDetailItem
                      label="结果"
                      value={passed ? "可以读取" : (item.error?.title ?? "连接不可用")}
                    />
                  </dl>
                  {!passed ? (
                    <div className="mt-3 flex min-w-0 flex-col gap-2 text-xs">
                      {item.error ? (
                        <ApiErrorDetailBlock detail={item.error} />
                      ) : (
                        <p>外部服务未返回可用于排查的错误详情，请重新测试。</p>
                      )}
                    </div>
                  ) : null}
                </section>
              </Fragment>
            );
          })}
        </div>
      </AlertDescription>
    </Alert>
  );
}

function connectionTestItems(
  connector: SourceConnectorRead | null,
  result: SourceConnectionTestRead | null,
  healthResult: SourceHealthCheckBatchRead | null,
): ConnectionTestItem[] {
  if (result) {
    return result.results.map((item) => {
      const capabilityCode = (item as { capability_code?: string }).capability_code;
      const streamKey = capabilityCode?.replace(/^data\.source\./, "") ?? item.stream_key;
      return {
        error: normalizeApiError(item.error),
        key: capabilityCode ?? item.stream_key,
        kind: item.kind,
        latencyMs: item.latency_ms,
        status: item.status,
        streamKey,
      };
    });
  }
  return (healthResult?.results ?? []).map((item, index) => ({
    error: normalizeApiError(item.error),
    key: item.id,
    kind: item.kind,
    latencyMs: item.latency_ms,
    status: item.status,
    streamKey:
      (item as { capability_code?: string }).capability_code?.replace(/^data\.source\./, "") ??
      connector?.streams[index]?.stream_key ??
      null,
  }));
}

function TestDetailItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="break-words">{value}</dd>
    </div>
  );
}

function normalizeApiError(
  detail:
    | (Omit<ApiErrorDetail, "diagnostics" | "request_id"> & {
        diagnostics?: Record<string, unknown>;
        request_id?: string | null;
      })
    | null,
): ApiErrorDetail | null {
  return detail
    ? {
        ...detail,
        diagnostics: detail.diagnostics ?? {},
        request_id: detail.request_id ?? null,
      }
    : null;
}

function healthKindLabel(kind: string) {
  const labels: Record<string, string> = {
    authentication: "凭证有效性",
    capability: "接口能力",
    connectivity: "外部服务连接",
    quota: "访问额度",
    schema: "来源字段结构",
  };
  return labels[kind] ?? "数据读取";
}
