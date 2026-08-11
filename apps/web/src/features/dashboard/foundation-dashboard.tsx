"use client";

import Link from "next/link";
import { ArrowRight, CheckCircle2, Database, LineChart, ShieldCheck, Wallet } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { AppShell } from "@/components/layout/app-shell";
import { CardGrid, PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fetchHealth, fetchPublicMarketOverview } from "@/lib/api/platform";
import { formatChinaDateTime } from "@/lib/time";
import { cn } from "@/lib/utils";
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

const capabilityItems = [
  {
    icon: LineChart,
    title: "研究到信号",
    description: "从公开行情、市场规则、标的池到策略验证，先完成判断再形成组合建议。",
  },
  {
    icon: Wallet,
    title: "持仓到决策",
    description: "围绕账户、持仓、目标建议和风险状态组织每日判断，不承担外部交易执行。",
  },
  {
    icon: Database,
    title: "数据到复盘",
    description: "把数据质量、同步任务、成交记录和复盘归因放进同一套流程。",
  },
];

const previewRows = [
  ["研究", "策略信号", "今日关注"],
  ["交易", "持仓风险", "需要确认"],
  ["复盘", "成交归因", "收盘处理"],
];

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
    database: "投资记录存储暂未确认；登录后可查看完整诊断。",
    cache: "任务缓存暂未确认；策略任务可能稍后刷新。",
    market_data: "行情读取暂未确认；请以公开市场概览和行情页状态为准。",
    object_storage: "研究文件存储暂未确认；附件与导出可能稍后可用。",
    scheduler: "提醒任务暂未确认；计划任务状态可在系统页查看。",
  };

  return summaries[component.name] ?? "该服务暂未确认；登录后可查看完整诊断。";
}

function formatCheckedAt(value: string) {
  return formatChinaDateTime(value);
}

function formatMarketTime(value: string | null | undefined) {
  if (!value) {
    return "暂无时间";
  }

  return formatChinaDateTime(value);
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

function MarketSummary({ market }: { market: MarketState }) {
  if (market.status === "loading") {
    return (
      <div className="grid gap-3 sm:grid-cols-3">
        {[0, 1, 2].map((item) => (
          <Skeleton className="h-20 rounded-lg" key={item} />
        ))}
      </div>
    );
  }

  if (market.status === "error") {
    return (
      <Alert variant="destructive">
        <AlertDescription>{market.error}</AlertDescription>
      </Alert>
    );
  }

  return (
    <div className="grid gap-3 sm:grid-cols-3">
      {market.data.items.slice(0, 3).map((item) => (
        <div className="min-w-0" key={item.symbol}>
          <p className="truncate text-xs text-muted-foreground">{item.market}</p>
          <p className="mt-1 truncate text-sm font-medium text-foreground">{item.name}</p>
          <div className="mt-3 flex items-end justify-between gap-3">
            <p className="text-xl font-semibold tabular-nums text-foreground">{formatPrice(item)}</p>
            <p className={cn("text-sm font-semibold tabular-nums", changeTone(item.change_percent))}>
              {formatSignedPercent(item.change_percent)}
            </p>
          </div>
        </div>
      ))}
    </div>
  );
}

function ServiceOverview({ health, serviceStatus }: { health: HealthState; serviceStatus: { label: string; tone: StatusTone } }) {
  return (
    <Card className="bg-card/90 shadow-panel">
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div>
          <CardTitle asChild className="text-lg">
            <h2>运行概览</h2>
          </CardTitle>
          <CardDescription>公开首页展示基础服务状态；登录后可查看更完整的系统页。</CardDescription>
        </div>
        <StatusPill tone={serviceStatus.tone}>{serviceStatus.label}</StatusPill>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {health.status === "ready" ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <MetricBlock label="服务" value={health.data.service} />
              <MetricBlock label="版本" value={health.data.version} />
            </div>
            <p className="text-sm text-muted-foreground">
              最近检查：{formatCheckedAt(health.data.checked_at)}
            </p>
            <Separator />
            <div className="flex flex-col gap-3">
              {health.data.components.slice(0, 4).map((component) => (
                <div className="flex items-start justify-between gap-4" key={component.name}>
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-foreground">
                      {componentDisplayName(component.name, component.display_name)}
                    </p>
                    <p className="mt-1 text-xs leading-5 text-muted-foreground">
                      {componentSummary(component)}
                    </p>
                  </div>
                  <StatusPill tone={toneForStatus(component.status)}>{component.status_text}</StatusPill>
                </div>
              ))}
            </div>
          </>
        ) : health.status === "loading" ? (
          <div className="flex flex-col gap-3">
            <Skeleton className="h-14 rounded-lg" />
            <Skeleton className="h-14 rounded-lg" />
            <Skeleton className="h-14 rounded-lg" />
          </div>
        ) : (
          <Alert variant="destructive">
            <AlertDescription>{health.error}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  );
}

function MetricBlock({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 font-semibold text-foreground">{value}</p>
    </div>
  );
}

function PublicMarketCard({ market }: { market: MarketState }) {
  return (
    <Card className="bg-card/90 shadow-panel">
      <CardHeader className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <CardTitle asChild className="text-lg">
            <h2>公开市场概览</h2>
          </CardTitle>
          <CardDescription>
            首页只放公开行情和交易者常看的跨市场基准，不显示个人持仓或内部策略数据；行情每 60 秒自动刷新。
          </CardDescription>
        </div>
        {market.status === "ready" ? (
          <div className="text-sm leading-6 text-muted-foreground lg:text-right">
            <p>{market.data.source}</p>
            <p>更新时间：{formatMarketTime(market.data.updated_at)}</p>
          </div>
        ) : null}
      </CardHeader>
      <CardContent>
        {market.status === "ready" ? (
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
                  <TableCell className={cn("font-semibold tabular-nums", changeTone(item.change_percent))}>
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
        ) : market.status === "loading" ? (
          <div className="flex flex-col gap-3">
            <Skeleton className="h-12 rounded-lg" />
            <Skeleton className="h-12 rounded-lg" />
            <Skeleton className="h-12 rounded-lg" />
          </div>
        ) : (
          <Alert variant="destructive">
            <AlertDescription>{market.error}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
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
      <PageStack>
        <CardGrid className="gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        <Card className="border-border/70 bg-muted/25 shadow-none">
          <CardHeader className="px-5 py-5 sm:px-6">
            <CardTitle
              asChild
              className="max-w-3xl text-3xl font-semibold leading-tight sm:text-4xl"
            >
              <h1>面向技术型量化交易者的中低频投资系统</h1>
            </CardTitle>
            <CardDescription className="max-w-3xl text-base leading-7">
              公开首页展示基础行情、运行状态和登录入口；登录后进入今日总览，继续处理研究、交易、数据和复盘。
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-5 px-5 pb-5 sm:px-6">
            <div className="flex flex-wrap gap-3">
              <Button asChild>
                <Link href="/login">
                  登录系统
                  <ArrowRight data-icon="inline-end" />
                </Link>
              </Button>
              <Button asChild variant="outline">
                <Link href="/register">创建账号</Link>
              </Button>
            </div>
            <Separator />
            <MarketSummary market={market} />
          </CardContent>
        </Card>

        <Card className="bg-card/90 shadow-panel">
          <CardHeader>
            <div className="flex items-start justify-between gap-4">
              <div>
                <CardTitle asChild className="text-lg">
                  <h2>登录后进入今日总览</h2>
                </CardTitle>
                <CardDescription>
                  按同一套页面结构处理盘前观察、组合决策和收盘复盘。
                </CardDescription>
              </div>
              <Badge variant="secondary">登录后</Badge>
            </div>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <MetricBlock label="入口" value="6 个一级入口" />
              <MetricBlock label="节奏" value="日级流程" />
              <MetricBlock label="数据" value="公开 + 个人" />
            </div>
            <Separator />
            <div className="flex flex-col gap-3">
              {previewRows.map(([area, title, status]) => (
                <div className="flex items-center justify-between gap-4" key={area}>
                  <div className="flex min-w-0 items-center gap-3">
                    <CheckCircle2 className="text-muted-foreground" />
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-foreground">{title}</p>
                      <p className="text-xs text-muted-foreground">{area}</p>
                    </div>
                  </div>
                  <Badge variant="outline">{status}</Badge>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
        </CardGrid>

      <CardGrid className="md:grid-cols-3">
        {capabilityItems.map((item) => {
          const Icon = item.icon;

          return (
            <Card className="bg-card/90 shadow-panel" key={item.title}>
              <CardHeader>
                <div className="mb-1 flex items-center gap-2">
                  <Icon className="text-muted-foreground" />
                  <CardTitle asChild className="text-base">
                    <h2>{item.title}</h2>
                  </CardTitle>
                </div>
                <CardDescription>{item.description}</CardDescription>
              </CardHeader>
            </Card>
          );
        })}
      </CardGrid>

      <CardGrid className="gap-6 lg:grid-cols-[1.25fr_0.75fr]">
        <PublicMarketCard market={market} />
        <div className="flex h-full flex-col gap-6">
          <ServiceOverview health={health} serviceStatus={serviceStatus} />
          <Card className="bg-card/90 shadow-panel">
            <CardHeader>
              <div className="flex items-start gap-3">
                <ShieldCheck className="mt-1 text-muted-foreground" />
                <div>
                  <CardTitle asChild className="text-lg">
                    <h2>公开与个人数据分离</h2>
                  </CardTitle>
                  <CardDescription>
                    首页只展示公开行情和服务状态；账户持仓、组合建议和复盘内容登录后才会出现。
                  </CardDescription>
                </div>
              </div>
            </CardHeader>
          </Card>
        </div>
      </CardGrid>
      </PageStack>
    </AppShell>
  );
}
