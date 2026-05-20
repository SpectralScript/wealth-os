"use client";

import { useEffect, useMemo, useState } from "react";

import { AppShell } from "@/components/layout/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fetchHealth, fetchPublicMarketOverview } from "@/lib/api-client";
import type { HealthResponse, HealthStatus } from "@/types/health";
import type { PublicMarketItem, PublicMarketOverview } from "@/types/public-market";

type HealthState =
  | { status: "loading"; data?: undefined; error?: undefined }
  | { status: "ready"; data: HealthResponse; error?: undefined }
  | { status: "error"; data?: undefined; error: string };

type MarketState =
  | { status: "loading"; data?: undefined; error?: undefined }
  | { status: "ready"; data: PublicMarketOverview; error?: undefined }
  | { status: "error"; data?: undefined; error: string };

const MARKET_REFRESH_INTERVAL = 60_000;

function toneForStatus(status: HealthStatus | "loading" | "unreachable"): StatusTone {
  if (status === "OK") {
    return "ok";
  }

  if (status === "FAILED" || status === "unreachable") {
    return "failed";
  }

  if (status === "DEGRADED") {
    return "degraded";
  }

  return "neutral";
}

function componentDisplayName(name: string, fallback: string) {
  const labels: Record<string, string> = {
    api: "服务连接",
    database: "投资记录",
    cache: "任务缓存",
    market_data: "行情读取",
    object_storage: "研究文件",
    scheduler: "提醒任务",
  };
  return labels[name] ?? fallback;
}

function componentSummary(component: HealthResponse["components"][number]) {
  if (component.status === "OK") {
    return "可用于今天的投资查看。";
  }

  const summaries: Record<string, string> = {
    database: "投资记录存储暂未确认；个人数据页会显示完整诊断。",
    cache: "任务缓存暂未确认；策略任务可能稍后刷新。",
    market_data: "行情读取暂未确认；请以公开市场概览和行情页状态为准。",
    object_storage: "研究文件存储暂未确认；附件与导出可能稍后可用。",
    scheduler: "提醒任务暂未确认；计划任务状态可在系统页查看。",
  };

  return summaries[component.name] ?? "该服务暂未确认；登录后可查看完整诊断。";
}

function formatCheckedAt(value: string) {
  return new Date(value).toLocaleString("zh-CN");
}

function formatMarketTime(value: string | null | undefined) {
  if (!value) {
    return "暂无时间";
  }

  return new Date(value).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatNumber(value: number | null, digits = 2) {
  if (value === null) {
    return "--";
  }

  return value.toLocaleString("zh-CN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function formatPrice(item: PublicMarketItem) {
  return formatNumber(item.price, item.price !== null && item.price < 20 ? 4 : 2);
}

function formatSignedNumber(value: number | null, digits = 2) {
  if (value === null) {
    return "--";
  }

  const prefix = value > 0 ? "+" : "";
  return `${prefix}${formatNumber(value, digits)}`;
}

function formatSignedPercent(value: number | null) {
  if (value === null) {
    return "--";
  }

  const prefix = value > 0 ? "+" : "";
  return `${prefix}${formatNumber(value, 2)}%`;
}

function changeTone(value: number | null) {
  if (value === null || value === 0) {
    return "text-muted-foreground";
  }

  return value > 0 ? "text-success" : "text-danger";
}

function buildSparklinePath(points: number[], width: number, height: number) {
  if (points.length < 2) {
    return "";
  }

  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;

  return points
    .map((point, index) => {
      const x = (index / (points.length - 1)) * width;
      const y = height - ((point - min) / range) * height;
      return `${index === 0 ? "M" : "L"} ${x.toFixed(2)} ${y.toFixed(2)}`;
    })
    .join(" ");
}

function MarketSparkline({ item }: { item: PublicMarketItem }) {
  const width = 148;
  const height = 44;
  const path = buildSparklinePath(item.points, width, height);
  const strokeClass = item.change_percent !== null && item.change_percent < 0 ? "stroke-danger" : "stroke-success";

  return (
    <svg
      aria-label={`${item.name} 盘中走势`}
      className="h-12 w-full min-w-32"
      role="img"
      viewBox={`0 0 ${width} ${height}`}
    >
      <line className="stroke-border" strokeDasharray="3 4" x1="0" x2={width} y1={height / 2} y2={height / 2} />
      {path ? (
        <path className={strokeClass} d={path} fill="none" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.4" />
      ) : (
        <line className="stroke-muted-foreground" x1="0" x2={width} y1={height / 2} y2={height / 2} />
      )}
    </svg>
  );
}

export function FoundationDashboard() {
  const [health, setHealth] = useState<HealthState>({ status: "loading" });
  const [market, setMarket] = useState<MarketState>({ status: "loading" });

  useEffect(() => {
    let mounted = true;

    fetchHealth()
      .then((data) => {
        if (mounted) {
          setHealth({ status: "ready", data });
        }
      })
      .catch(() => {
        if (mounted) {
          setHealth({
            status: "error",
            error: "暂时无法确认服务可用性，请稍后重试。",
          });
        }
      });

    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    let mounted = true;

    const loadMarket = () => {
      fetchPublicMarketOverview()
        .then((data) => {
          if (mounted) {
            setMarket({ status: "ready", data });
          }
        })
        .catch(() => {
          if (mounted) {
            setMarket({
              status: "error",
              error: "公开行情暂不可用，请稍后刷新。",
            });
          }
        });
    };

    loadMarket();
    const timer = window.setInterval(loadMarket, MARKET_REFRESH_INTERVAL);

    return () => {
      mounted = false;
      window.clearInterval(timer);
    };
  }, []);

  const serviceStatus = useMemo(() => {
    if (health.status === "loading") {
      return { label: "正在同步", tone: toneForStatus("loading") };
    }

    if (health.status === "error") {
      return { label: "需要稍后重试", tone: toneForStatus("unreachable") };
    }

    return { label: health.data.status_text, tone: toneForStatus(health.data.status) };
  }, [health]);

  return (
    <AppShell>
      <section className="grid gap-6 lg:grid-cols-[1.05fr_0.95fr]">
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6 sm:p-8">
            <div className="mt-8 max-w-3xl">
              <h1 className="text-4xl font-semibold leading-tight text-foreground sm:text-5xl">
                面向技术型量化交易者的中低频投资系统
              </h1>
              <p className="mt-5 max-w-2xl text-base leading-7 text-muted-foreground sm:text-lg">
                WealthQuant 把公开市场观察、DataHub 数据管理、策略信号、组合风险、订单确认和复盘归因放在同一个可管理的工作台里。
              </p>
            </div>
            <Card className="mt-8 border-primary/20 bg-primary/5 shadow-none">
              <CardContent className="p-5">
                <h2 className="text-lg font-semibold text-foreground">登录后进入完整交易工作区</h2>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">
                  登录后可查看个人组合、自选股、策略信号、订单草稿、数据中心、系统状态和会话管理。
                </p>
                <div className="mt-4 flex flex-wrap gap-3">
                  <Button asChild>
                    <a href="/login">登录系统</a>
                  </Button>
                  <Button asChild variant="outline">
                    <a href="/register">创建账号</a>
                  </Button>
                </div>
              </CardContent>
            </Card>
          </CardContent>
        </Card>

        <Card className="border-primary bg-primary text-primary-foreground shadow-panel">
          <CardContent className="p-6">
            <div className="flex items-center justify-between gap-4">
              <div>
                <h2 className="text-lg font-semibold text-primary-foreground">运行概览</h2>
                <p className="mt-1 text-sm text-primary-foreground/70">公开首页展示基础服务状态；登录后可查看更完整的系统页。</p>
              </div>
              <StatusPill tone={serviceStatus.tone}>{serviceStatus.label}</StatusPill>
            </div>

            {health.status === "ready" ? (
              <div className="mt-5 flex flex-col gap-3">
                <div className="grid gap-3 text-sm sm:grid-cols-2">
                  <Card className="border-primary-foreground/15 bg-primary-foreground/10 text-primary-foreground shadow-none">
                    <CardContent className="p-3">
                      <p className="text-primary-foreground/70">服务</p>
                      <p className="mt-1 font-semibold text-primary-foreground">{health.data.service}</p>
                    </CardContent>
                  </Card>
                  <Card className="border-primary-foreground/15 bg-primary-foreground/10 text-primary-foreground shadow-none">
                    <CardContent className="p-3">
                      <p className="text-primary-foreground/70">版本</p>
                      <p className="mt-1 font-semibold text-primary-foreground">{health.data.version}</p>
                    </CardContent>
                  </Card>
                </div>
                <p className="text-sm text-primary-foreground/70">
                  最近检查：{formatCheckedAt(health.data.checked_at)}
                </p>
                {health.data.components.slice(0, 4).map((component) => (
                  <Card className="border-primary-foreground/15 bg-primary-foreground/10 text-primary-foreground shadow-none" key={component.name}>
                    <CardContent className="flex items-start justify-between gap-4 p-3">
                      <div>
                        <p className="text-sm font-medium text-primary-foreground">
                          {componentDisplayName(component.name, component.display_name)}
                        </p>
                        <p className="mt-1 text-xs leading-5 text-primary-foreground/70">
                          {componentSummary(component)}
                        </p>
                      </div>
                      <StatusPill tone={toneForStatus(component.status)}>{component.status_text}</StatusPill>
                    </CardContent>
                  </Card>
                ))}
              </div>
            ) : (
              <Card className="mt-5 border-primary-foreground/15 bg-primary-foreground/10 text-primary-foreground shadow-none">
                <CardContent className="p-4 text-sm leading-6 text-primary-foreground/80">
                  {health.status === "loading" ? "正在确认今日数据是否可用。" : health.error}
                </CardContent>
              </Card>
            )}
          </CardContent>
        </Card>
      </section>

      <Card className="mt-6 bg-card/90">
        <CardContent className="p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold text-foreground">公开市场概览</h2>
              <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
                首页只放公开行情和交易者常看的跨市场基准，不显示个人持仓或内部策略数据；行情每 60 秒自动刷新。
              </p>
            </div>
            {market.status === "ready" ? (
              <div className="text-right text-xs leading-5 text-muted-foreground">
                <p>{market.data.source}</p>
                <p>更新时间：{formatMarketTime(market.data.updated_at)}</p>
              </div>
            ) : null}
          </div>

          {market.status === "ready" ? (
            <div className="mt-5">
              <Table>
                <TableHeader>
                  <TableRow className="bg-muted/35">
                    <TableHead>公开基准</TableHead>
                    <TableHead>市场</TableHead>
                    <TableHead>现价</TableHead>
                    <TableHead>涨跌幅</TableHead>
                    <TableHead>走势</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {market.data.items.map((item) => (
                    <TableRow key={item.symbol}>
                      <TableCell>
                        <p className="font-semibold text-foreground">{item.name}</p>
                        <p className="mt-1 text-xs text-muted-foreground">{formatMarketTime(item.updated_at)}</p>
                      </TableCell>
                      <TableCell className="text-muted-foreground">{item.market}</TableCell>
                      <TableCell className="text-lg font-semibold tabular-nums text-foreground">
                        {formatPrice(item)}
                      </TableCell>
                      <TableCell className={`font-semibold tabular-nums ${changeTone(item.change_percent)}`}>
                        <p>{formatSignedPercent(item.change_percent)}</p>
                        <p className="mt-1 text-xs">{formatSignedNumber(item.change, item.price !== null && item.price < 20 ? 4 : 2)}</p>
                      </TableCell>
                      <TableCell>
                        <MarketSparkline item={item} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ) : (
            <Card className="mt-5 bg-muted/35 shadow-none">
              <CardContent className="p-4 text-sm leading-6 text-muted-foreground">
                {market.status === "loading" ? "正在读取公开行情。" : market.error}
              </CardContent>
            </Card>
          )}
        </CardContent>
      </Card>

    </AppShell>
  );
}
