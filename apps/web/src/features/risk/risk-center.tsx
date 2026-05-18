"use client";

import { useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { fetchRiskChecks } from "@/lib/api-client";
import type { RiskCheckResultRead } from "@/types/risk";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type RiskCenterProps = {
  accessToken: string | null;
  showIntro?: boolean;
};

function statusText(status: string) {
  const labels: Record<string, string> = {
    BLOCK: "阻断",
    PASS: "通过",
    WARN: "警告",
  };
  return labels[status] ?? status;
}

function severityText(severity: string) {
  const labels: Record<string, string> = {
    critical: "严重",
    info: "信息",
    warning: "警告",
  };
  return labels[severity] ?? severity;
}

function checkTypeText(checkType: string) {
  const labels: Record<string, string> = {
    cash_check: "现金充足性",
    concentration_check: "集中度检查",
    exposure_check: "仓位暴露",
  };
  return labels[checkType] ?? checkType;
}

function evidenceLabel(key: string) {
  const labels: Record<string, string> = {
    available_cash: "可用现金",
    required_cash: "预计需要现金",
  };
  return labels[key] ?? key;
}

function statusTone(status: string): "ok" | "degraded" | "failed" | "neutral" {
  if (status === "PASS") {
    return "ok";
  }
  if (status === "WARN") {
    return "degraded";
  }
  if (status === "BLOCK") {
    return "failed";
  }
  return "neutral";
}

function evidenceEntries(evidence: Record<string, unknown>) {
  return Object.entries(evidence)
    .filter(([, value]) => value !== null && value !== undefined)
    .map(([key, value]) => `${evidenceLabel(key)}：${String(value)}`);
}

export function RiskCenter({ accessToken, showIntro = true }: RiskCenterProps) {
  const [checks, setChecks] = useState<RiskCheckResultRead[]>([]);
  const [state, setState] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    let mounted = true;

    async function loadRiskChecks() {
      if (!accessToken) {
        return;
      }
      setState({ status: "loading" });
      try {
        const nextChecks = await fetchRiskChecks(accessToken, { limit: 20 });
        if (!mounted) {
          return;
        }
        setChecks(nextChecks);
        setState({ status: "ready" });
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "风险检查加载失败。",
          });
        }
      }
    }

    void loadRiskChecks();

    return () => {
      mounted = false;
    };
  }, [accessToken]);

  return (
    <section className="flex flex-col gap-6">
      {showIntro ? (
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <StatusPill tone="degraded">交易前必看</StatusPill>
                <h1 className="mt-4 text-3xl font-semibold text-foreground">风险检查</h1>
                <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                  查看组合风险检查、阻断原因和证据摘要，避免在仓位、集中度或规则不满足时继续交易。
                </p>
              </div>
              <div className="text-right text-sm text-muted-foreground">
                <p className="font-medium text-foreground">结果口径</p>
                <p className="mt-1">通过 / 提醒 / 阻断</p>
                <p className="mt-1">每次检查保留原因</p>
              </div>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {state.status === "error" ? (
        <Alert variant="destructive">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {state.status === "loading" ? (
        <Card>
          <CardContent className="p-5">
            <LoadingState>正在加载风险检查...</LoadingState>
          </CardContent>
        </Card>
      ) : null}

      <Card className="overflow-hidden">
        <CardHeader className="border-b border-border px-5 py-4">
          <CardTitle className="text-lg">最近检查结果</CardTitle>
          <CardDescription>按检查时间倒序展示最近 20 条风险记录。</CardDescription>
        </CardHeader>
        {checks.length > 0 ? (
          <div className="divide-y divide-border">
            {checks.map((check) => (
              <article className="grid gap-4 px-5 py-4 lg:grid-cols-[0.8fr_1.2fr]" key={check.id}>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusPill tone={statusTone(check.status)}>{statusText(check.status)}</StatusPill>
                    <span className="text-sm font-medium text-foreground">
                      {checkTypeText(check.check_type)}
                    </span>
                    <span className="text-sm text-muted-foreground">{severityText(check.severity)}</span>
                  </div>
                  <p className="mt-3 text-sm text-muted-foreground">{check.message}</p>
                  <p className="mt-2 text-xs text-muted-foreground">
                    {check.subject_id ?? check.subject_type} · {new Date(check.checked_at).toLocaleString("zh-CN")}
                  </p>
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                  {evidenceEntries(check.evidence).map((item) => (
                    <div className="rounded-md bg-muted/40 px-3 py-2 text-sm text-muted-foreground" key={item}>
                      {item}
                    </div>
                  ))}
                </div>
              </article>
            ))}
          </div>
        ) : state.status === "ready" ? (
          <CardContent className="p-5">
            <EmptyState>暂无风控检查结果。</EmptyState>
          </CardContent>
        ) : null}
      </Card>
    </section>
  );
}
