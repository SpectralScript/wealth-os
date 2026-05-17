"use client";

import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { StatusPill } from "@/components/ui/status-pill";
import {
  approveOrderPlan,
  createOrderPlan,
  fetchOrderPlans,
  fetchOrders,
  fetchPortfolios,
  fetchTrades,
  rejectOrderPlan,
  runOrderPlanRiskCheck,
  simulateFillOrder,
} from "@/lib/api-client";
import type { OrderPlanRead, OrderRead, OrderSide, OrderType, TradeRead } from "@/types/order";
import type { PortfolioRead } from "@/types/portfolio";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type OrderCenterProps = {
  accessToken: string | null;
  initialOrderPlans?: OrderPlanRead[];
  initialOrders?: OrderRead[];
  initialTrades?: TradeRead[];
  showIntro?: boolean;
};

const today = "2026-05-17";

type DraftForm = {
  sourceType: string;
  sourceId: string;
  market: string;
  symbol: string;
  side: OrderSide;
  orderType: OrderType;
  quantity: string;
  limitPrice: string;
};

const initialDraft: DraftForm = {
  sourceType: "manual",
  sourceId: "",
  market: "",
  symbol: "",
  side: "buy",
  orderType: "limit",
  quantity: "",
  limitPrice: "",
};

function riskStatusText(status: string) {
  const labels: Record<string, string> = {
    BLOCK: "阻断",
    PASS: "通过",
    PENDING: "待检查",
    WARN: "警告",
  };
  return labels[status] ?? status;
}

function orderStatusText(status: string) {
  const labels: Record<string, string> = {
    approved: "已批准",
    draft: "草稿",
    filled: "已成交",
    rejected: "已拒绝",
    risk_checked: "已风控",
    submitted: "已提交",
  };
  return labels[status] ?? status;
}

function riskTone(status: string): "ok" | "degraded" | "failed" | "neutral" {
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

function sideText(side: string) {
  return side === "buy" ? "买入" : side === "sell" ? "卖出" : side;
}

function parseOrderSide(value: string | null, fallback: OrderSide): OrderSide {
  return value === "buy" || value === "sell" ? value : fallback;
}

export function OrderCenter({
  accessToken,
  initialOrderPlans = [],
  initialOrders = [],
  initialTrades = [],
  showIntro = true,
}: OrderCenterProps) {
  const [portfolios, setPortfolios] = useState<PortfolioRead[]>([]);
  const [plans, setPlans] = useState<OrderPlanRead[]>(initialOrderPlans);
  const [orders, setOrders] = useState<OrderRead[]>(initialOrders);
  const [trades, setTrades] = useState<TradeRead[]>(initialTrades);
  const [warnReasons, setWarnReasons] = useState<Record<string, string>>({});
  const [accountId, setAccountId] = useState("");
  const [form, setForm] = useState(initialDraft);
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [actionError, setActionError] = useState<string | null>(null);

  const selectedPortfolioId = portfolios[0]?.id ?? plans[0]?.portfolio_id ?? "";

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    const params = new URLSearchParams(window.location.search);
    const sourceType = params.get("source_type");
    const sourceId = params.get("source_id");
    const market = params.get("market");
    const symbol = params.get("symbol");
    const side = params.get("side");
    if (!sourceType && !sourceId && !market && !symbol && !side) {
      return;
    }
    setForm((current) => ({
      ...current,
      sourceType: sourceType ?? current.sourceType,
      sourceId: sourceId ?? current.sourceId,
      market: market ?? current.market,
      symbol: symbol ?? current.symbol,
      side: parseOrderSide(side, current.side),
    }));
  }, []);

  useEffect(() => {
    let mounted = true;

    async function loadOrderCenter() {
      if (!accessToken) {
        return;
      }
      setState({ status: "loading" });
      try {
        const [
          nextPortfolios,
          nextPlans,
          nextOrders,
          nextTrades,
        ] = await Promise.all([
          fetchPortfolios(accessToken),
          fetchOrderPlans(accessToken, { limit: 50 }),
          fetchOrders(accessToken, { limit: 50 }),
          fetchTrades(accessToken, { limit: 50 }),
        ]);
        if (!mounted) {
          return;
        }
        setPortfolios(nextPortfolios);
        setPlans(nextPlans);
        setOrders(nextOrders);
        setTrades(nextTrades);
        setState({ status: "ready" });
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "订单中心加载失败。",
          });
        }
      }
    }

    void loadOrderCenter();

    return () => {
      mounted = false;
    };
  }, [accessToken]);

  const timelineItems = useMemo(() => {
    const orderItems = orders.map((order) => ({
      id: `order-${order.id}`,
      title: `${order.symbol} ${orderStatusText(order.status)}`,
      meta: `${order.broker_type} · ${order.idempotency_key}`,
      at: order.filled_at ?? order.submitted_at ?? order.created_at,
    }));
    const tradeItems = trades.map((trade) => ({
      id: `trade-${trade.id}`,
      title: `${trade.symbol} 模拟成交`,
      meta: `${trade.quantity} 股 · ${trade.amount} ${trade.currency}`,
      at: trade.traded_at,
    }));
    return [...orderItems, ...tradeItems].sort((left, right) => right.at.localeCompare(left.at));
  }, [orders, trades]);

  async function handleCreatePlan() {
    if (!accessToken || !selectedPortfolioId) {
      return;
    }
    setActionError(null);
    try {
      const nextPlan = await createOrderPlan(accessToken, {
        portfolio_id: selectedPortfolioId,
        source_type: form.sourceType,
        source_id: form.sourceId || null,
        market: form.market,
        symbol: form.symbol,
        side: form.side,
        order_type: form.orderType,
        quantity: form.quantity,
        limit_price: form.limitPrice,
      });
      setPlans((current) => [nextPlan, ...current]);
    } catch (error: unknown) {
      setActionError(error instanceof Error ? error.message : "订单草稿创建失败。");
    }
  }

  async function handleRiskCheck(plan: OrderPlanRead) {
    if (!accessToken) {
      return;
    }
    setActionError(null);
    try {
      const nextPlan = await runOrderPlanRiskCheck(accessToken, plan.id, { trade_date: today });
      setPlans((current) => current.map((item) => (item.id === nextPlan.id ? nextPlan : item)));
    } catch (error: unknown) {
      setActionError(error instanceof Error ? error.message : "订单风控失败。");
    }
  }

  async function handleApprove(plan: OrderPlanRead) {
    if (!accessToken || !accountId) {
      setActionError("批准前需要填写账户 ID。");
      return;
    }
    setActionError(null);
    try {
      const order = await approveOrderPlan(accessToken, plan.id, {
        account_id: accountId,
        idempotency_key: `manual-${plan.id}`,
        warn_reason: warnReasons[plan.id] || null,
      });
      setOrders((current) => [order, ...current]);
      setPlans((current) => current.map((item) => (
        item.id === plan.id ? { ...item, status: "submitted", submitted_at: order.submitted_at } : item
      )));
    } catch (error: unknown) {
      setActionError(error instanceof Error ? error.message : "订单批准失败。");
    }
  }

  async function handleReject(plan: OrderPlanRead) {
    if (!accessToken) {
      return;
    }
    setActionError(null);
    try {
      const nextPlan = await rejectOrderPlan(accessToken, plan.id, { reason: "人工拒绝。" });
      setPlans((current) => current.map((item) => (item.id === nextPlan.id ? nextPlan : item)));
    } catch (error: unknown) {
      setActionError(error instanceof Error ? error.message : "订单拒绝失败。");
    }
  }

  async function handleSimulateFill(order: OrderRead) {
    if (!accessToken) {
      return;
    }
    setActionError(null);
    try {
      const trade = await simulateFillOrder(accessToken, order.id);
      setTrades((current) => [trade, ...current]);
      setOrders((current) => current.map((item) => (
        item.id === order.id ? { ...item, status: "filled", filled_at: trade.traded_at } : item
      )));
    } catch (error: unknown) {
      setActionError(error instanceof Error ? error.message : "模拟成交失败。");
    }
  }

  return (
    <section className="space-y-6">
      {showIntro ? (
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <StatusPill tone="degraded">人工确认</StatusPill>
              <h1 className="mt-4 text-3xl font-semibold text-foreground">交易订单</h1>
              <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                将交易想法整理为订单草稿，完成风险检查和人工确认后再提交成交流程。
              </p>
            </div>
            <div className="text-right text-sm text-muted-foreground">
              <p className="font-medium text-foreground">确认规则</p>
              <p className="mt-1">阻断不可批准</p>
              <p className="mt-1">提醒必须填写说明</p>
            </div>
          </div>
        </div>
      ) : null}

      {state.status === "error" ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {state.error}
        </div>
      ) : null}

      {actionError ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {actionError}
        </div>
      ) : null}

      <section className="grid gap-5 xl:grid-cols-[0.9fr_1.1fr]">
        <section className="rounded-lg border border-border bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold text-foreground">创建草稿</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <InputField label="证券代码" value={form.symbol} onChange={(value) => setForm({ ...form, symbol: value })} />
            <InputField label="市场" value={form.market} onChange={(value) => setForm({ ...form, market: value })} />
            <label>
              <span className="text-xs font-medium text-muted-foreground">方向</span>
              <select
                className="mt-1 w-full rounded-md border border-border px-3 py-2 text-sm outline-none focus:border-primary"
                onChange={(event) => setForm({ ...form, side: event.target.value as OrderSide })}
                value={form.side}
              >
                <option value="buy">买入</option>
                <option value="sell">卖出</option>
              </select>
            </label>
            <InputField label="数量" value={form.quantity} onChange={(value) => setForm({ ...form, quantity: value })} />
            <InputField label="限价" value={form.limitPrice} onChange={(value) => setForm({ ...form, limitPrice: value })} />
            <InputField label="账户 ID" value={accountId} onChange={setAccountId} />
          </div>
          <Button
            className="mt-4"
            disabled={!accessToken || !selectedPortfolioId}
            onClick={handleCreatePlan}
            type="button"
          >
            创建订单草稿
          </Button>
          {selectedPortfolioId ? (
            <p className="mt-3 text-xs text-muted-foreground">当前组合：{selectedPortfolioId}</p>
          ) : (
            <p className="mt-3 text-xs text-muted-foreground">暂无可用组合，需先创建组合。</p>
          )}
        </section>

        <section className="overflow-hidden rounded-lg border border-border bg-white shadow-sm">
          <div className="border-b border-border px-5 py-4">
            <h2 className="text-lg font-semibold text-foreground">订单时间线</h2>
            <p className="mt-1 text-sm text-muted-foreground">显示提交、成交和执行状态变化。</p>
          </div>
          {timelineItems.length > 0 ? (
            <div className="divide-y divide-border">
              {timelineItems.map((item) => (
                <article className="px-5 py-4" key={item.id}>
                  <p className="text-sm font-semibold text-foreground">{item.title}</p>
                  <p className="mt-1 text-sm text-muted-foreground">{item.meta}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {new Date(item.at).toLocaleString("zh-CN")}
                  </p>
                </article>
              ))}
            </div>
          ) : (
            <div className="px-5 py-6 text-sm text-muted-foreground">暂无订单时间线。</div>
          )}
        </section>
      </section>

      <section className="overflow-hidden rounded-lg border border-border bg-white shadow-sm">
        <div className="border-b border-border px-5 py-4">
          <h2 className="text-lg font-semibold text-foreground">草稿列表</h2>
          <p className="mt-1 text-sm text-muted-foreground">先风控，再人工确认；阻断结果不能进入批准。</p>
        </div>
        {plans.length > 0 ? (
          <div className="divide-y divide-border">
            {plans.map((plan) => {
              const warnReason = warnReasons[plan.id] ?? "";
              const approveDisabled = (
                plan.risk_status === "BLOCK"
                || (plan.risk_status === "WARN" && !warnReason.trim())
                || !["risk_checked", "approved"].includes(plan.status)
              );
              return (
                <article className="grid gap-4 px-5 py-4 lg:grid-cols-[1fr_auto]" key={plan.id}>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusPill tone={riskTone(plan.risk_status)}>
                        {riskStatusText(plan.risk_status)}
                      </StatusPill>
                      <span className="text-sm font-semibold text-foreground">{plan.symbol}</span>
                      <span className="text-sm text-muted-foreground">
                        {sideText(plan.side)} {plan.quantity} · {plan.limit_price ?? "市价"}
                      </span>
                    </div>
                    <p className="mt-2 text-sm text-muted-foreground">
                      {orderStatusText(plan.status)} · 预计金额 {plan.estimated_amount}
                    </p>
                    {plan.risk_status === "WARN" ? (
                      <textarea
                        className="mt-3 min-h-20 w-full rounded-md border border-border bg-white px-3 py-2 text-sm text-foreground outline-none focus:border-primary"
                        onChange={(event) => setWarnReasons({
                          ...warnReasons,
                          [plan.id]: event.target.value,
                        })}
                        placeholder="填写 WARN 说明"
                        value={warnReason}
                      />
                    ) : null}
                  </div>
                  <div className="flex flex-wrap items-start gap-2 lg:justify-end">
                    <Button onClick={() => void handleRiskCheck(plan)} type="button" variant="outline">
                      执行风控
                    </Button>
                    <Button
                      aria-label={`批准 ${plan.symbol}`}
                      disabled={approveDisabled}
                      onClick={() => void handleApprove(plan)}
                      type="button"
                    >
                      批准
                    </Button>
                    <Button onClick={() => void handleReject(plan)} type="button" variant="secondary">
                      拒绝
                    </Button>
                  </div>
                </article>
              );
            })}
          </div>
        ) : (
          <div className="px-5 py-6 text-sm text-muted-foreground">暂无订单草稿。</div>
        )}
      </section>

      {orders.length > 0 ? (
        <section className="overflow-hidden rounded-lg border border-border bg-white shadow-sm">
          <div className="border-b border-border px-5 py-4">
            <h2 className="text-lg font-semibold text-foreground">模拟订单</h2>
          </div>
          <div className="divide-y divide-border">
            {orders.map((order) => (
              <article className="flex flex-wrap items-center justify-between gap-3 px-5 py-4" key={order.id}>
                <div>
                  <p className="text-sm font-semibold text-foreground">{order.symbol}</p>
                  <p className="mt-1 text-sm text-muted-foreground">
                    {orderStatusText(order.status)} · {order.idempotency_key}
                  </p>
                </div>
                <Button
                  disabled={order.status !== "submitted"}
                  onClick={() => void handleSimulateFill(order)}
                  type="button"
                  variant="outline"
                >
                  模拟成交
                </Button>
              </article>
            ))}
          </div>
        </section>
      ) : null}
    </section>
  );
}

function InputField({
  label,
  onChange,
  value,
}: {
  label: string;
  onChange: (value: string) => void;
  value: string;
}) {
  return (
    <label className="block text-sm">
      <span className="font-medium text-foreground">{label}</span>
      <input
        className="mt-1 h-10 w-full rounded-md border border-border bg-white px-3 text-sm text-foreground outline-none focus:border-primary"
        onChange={(event) => onChange(event.target.value)}
        value={value}
      />
    </label>
  );
}
