"use client";

import { useEffect, useMemo, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker, MonthPicker } from "@/components/ui/date-picker";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill } from "@/components/ui/status-pill";
import {
  fetchMarketCalendar,
  fetchMarketRules,
  fetchMarketSessions,
  fetchMarkets,
} from "@/lib/api-client";
import type {
  MarketCalendarRead,
  MarketRead,
  MarketRuleRead,
  MarketSessionRead,
} from "@/types/market";

import { formatMarketRuleValue, formatTradingSession } from "./market-format";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type MarketDetails = {
  rules: MarketRuleRead[];
  sessions: MarketSessionRead[];
};

type MarketOverviewProps = {
  accessToken: string | null;
  showIntro?: boolean;
};

function todayIsoDate() {
  return new Date().toISOString().slice(0, 10);
}

function currentIsoMonth() {
  return new Date().toISOString().slice(0, 7);
}

export function MarketOverview({ accessToken, showIntro = true }: MarketOverviewProps) {
  const [markets, setMarkets] = useState<MarketRead[]>([]);
  const [details, setDetails] = useState<Record<string, MarketDetails>>({});
  const [calendarRows, setCalendarRows] = useState<MarketCalendarRead[]>([]);
  const [filteredRules, setFilteredRules] = useState<MarketRuleRead[]>([]);
  const [selectedMarketCode, setSelectedMarketCode] = useState("");
  const [calendarMonth, setCalendarMonth] = useState(() => currentIsoMonth());
  const [ruleCode, setRuleCode] = useState("");
  const [ruleExchange, setRuleExchange] = useState("");
  const [ruleTradeDate, setRuleTradeDate] = useState(() => todayIsoDate());
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [detailState, setDetailState] = useState<LoadState>({ status: "loading" });
  const tradeDate = useMemo(() => todayIsoDate(), []);
  const selectedMarket = markets.find((market) => market.code === selectedMarketCode) ?? null;

  useEffect(() => {
    let mounted = true;

    async function loadMarkets() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const nextMarkets = await fetchMarkets(accessToken);
        const detailEntries = await Promise.all(
          nextMarkets.map(async (market) => {
            const [sessions, rules] = await Promise.all([
              fetchMarketSessions(accessToken, market.code),
              fetchMarketRules(accessToken, market.code, tradeDate),
            ]);
            return [market.code, { sessions, rules }] as const;
          }),
        );

        if (mounted) {
          setMarkets(nextMarkets);
          setSelectedMarketCode(
            (currentMarketCode) => currentMarketCode || nextMarkets[0]?.code || "",
          );
          setDetails(Object.fromEntries(detailEntries));
          setState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "市场规则加载失败。",
          });
        }
      }
    }

    void loadMarkets();

    return () => {
      mounted = false;
    };
  }, [accessToken, tradeDate]);

  useEffect(() => {
    let mounted = true;

    async function loadMarketDetails() {
      if (!accessToken || !selectedMarketCode) {
        return;
      }

      setDetailState({ status: "loading" });
      try {
        const [nextCalendarRows, nextRules] = await Promise.all([
          fetchMarketCalendar(accessToken, selectedMarketCode, { month: calendarMonth }),
          fetchMarketRules(accessToken, selectedMarketCode, {
            ...(ruleExchange ? { exchange: ruleExchange } : {}),
            ...(ruleCode.trim() ? { ruleCode: ruleCode.trim() } : {}),
            tradeDate: ruleTradeDate,
          }),
        ]);

        if (mounted) {
          setCalendarRows(nextCalendarRows);
          setFilteredRules(nextRules);
          setDetailState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setDetailState({
            status: "error",
            error: error instanceof Error ? error.message : "市场明细加载失败。",
          });
        }
      }
    }

    void loadMarketDetails();

    return () => {
      mounted = false;
    };
  }, [accessToken, calendarMonth, ruleCode, ruleExchange, ruleTradeDate, selectedMarketCode]);

  return (
    <section className="flex flex-col gap-6">
      {showIntro ? (
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <StatusPill tone="degraded">交易规则</StatusPill>
              <h1 className="mt-4 text-3xl font-semibold text-foreground">市场规则</h1>
              <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                查看市场、交易所、交易时段和指定日期适用的交易规则，辅助判断今天是否适合下单。
              </p>
            </div>
            <div className="text-right text-sm text-muted-foreground">
              <p className="font-medium text-foreground">规则日期</p>
              <p className="mt-1">{tradeDate}</p>
            </div>
          </div>
          </CardContent>
        </Card>
      ) : null}

      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {state.status === "loading" ? (
        <Card>
          <CardContent className="p-5">
            <LoadingState>正在加载市场规则...</LoadingState>
          </CardContent>
        </Card>
      ) : null}

      {state.status === "ready" && markets.length === 0 ? (
        <Card>
          <CardContent className="p-5">
            <EmptyState>
              暂无市场规则，请先完成基础市场信息维护。
            </EmptyState>
          </CardContent>
        </Card>
      ) : null}

      {selectedMarket ? (
        <Card>
          <CardContent className="flex flex-col gap-4 p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold text-foreground">市场明细查询</h2>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">
                按月份查看交易日历，并按日期、规则代码和交易所查看市场规则版本。
              </p>
            </div>
            <Field className="min-w-48">
              <FieldLabel htmlFor="market-detail-market">市场</FieldLabel>
              <Select
                onValueChange={(value) => {
                  setRuleExchange("");
                  setSelectedMarketCode(value);
                }}
                value={selectedMarketCode}
              >
                <SelectTrigger aria-label="市场" id="market-detail-market">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {markets.map((market) => (
                      <SelectItem key={market.id} value={market.code}>
                        {market.code} · {market.name}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
          </div>

          <div className="grid gap-4 lg:grid-cols-[1fr_1.2fr]">
            <Card className="overflow-hidden shadow-none">
              <CardHeader className="flex flex-wrap items-end justify-between gap-3 border-b border-border bg-muted/35 p-4">
                <div>
                  <CardTitle className="text-sm">交易日历</CardTitle>
                  <p className="mt-1 text-xs text-muted-foreground">{selectedMarket.timezone}</p>
                </div>
                <Field className="min-w-40">
                  <FieldLabel htmlFor="market-calendar-month">月份</FieldLabel>
                  <MonthPicker
                    aria-label="月份"
                    id="market-calendar-month"
                    onChange={setCalendarMonth}
                    value={calendarMonth}
                  />
                </Field>
              </CardHeader>
              <CardContent className="max-h-80 overflow-auto p-0">
                {detailState.status === "loading" ? (
                  <div className="p-4">
                    <LoadingState>正在加载市场明细...</LoadingState>
                  </div>
                ) : null}
                {detailState.status === "error" ? (
                  <div className="p-4">
                    <Alert variant="destructive">
                      <AlertDescription>{detailState.error}</AlertDescription>
                    </Alert>
                  </div>
                ) : null}
                {detailState.status === "ready" && calendarRows.length === 0 ? (
                  <div className="p-4">
                    <EmptyState>该月份暂无交易日历。</EmptyState>
                  </div>
                ) : null}
                {calendarRows.map((calendar) => (
                  <div
                    className="grid grid-cols-[1fr_auto] gap-3 border-b border-border px-4 py-3 text-sm last:border-b-0"
                    key={calendar.id}
                  >
                    <span className="font-medium text-foreground">{calendar.trade_date}</span>
                    <span className={calendar.is_open ? "text-success" : "text-muted-foreground"}>
                      {calendar.is_open ? "开市" : "休市"}
                    </span>
                    {calendar.note ? (
                      <span className="col-span-2 text-xs text-muted-foreground">
                        {calendar.note}
                      </span>
                    ) : null}
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card className="overflow-hidden shadow-none">
              <CardHeader className="border-b border-border bg-muted/35 p-4">
                <CardTitle className="text-sm">规则筛选</CardTitle>
                <div className="mt-3 grid gap-3 sm:grid-cols-3">
                  <Field>
                    <FieldLabel htmlFor="market-rule-date">规则日期</FieldLabel>
                    <DatePicker
                      aria-label="规则日期"
                      id="market-rule-date"
                      onChange={setRuleTradeDate}
                      value={ruleTradeDate}
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="market-rule-code">规则代码</FieldLabel>
                    <Input
                      id="market-rule-code"
                      onChange={(event) => setRuleCode(event.target.value)}
                      placeholder="rule_code"
                      value={ruleCode}
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="market-rule-exchange">交易所</FieldLabel>
                    <Select
                      onValueChange={(value) => setRuleExchange(value === "all" ? "" : value)}
                      value={ruleExchange || "all"}
                    >
                      <SelectTrigger aria-label="交易所" id="market-rule-exchange">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectGroup>
                          <SelectItem value="all">全部交易所</SelectItem>
                          {selectedMarket.exchanges.map((exchange) => (
                            <SelectItem key={exchange.id} value={exchange.code}>
                              {exchange.code}
                            </SelectItem>
                          ))}
                        </SelectGroup>
                      </SelectContent>
                    </Select>
                  </Field>
                </div>
              </CardHeader>
              <CardContent className="p-0">
                <ul className="max-h-80 overflow-auto">
                {filteredRules.map((rule) => (
                  <li
                    className="border-b border-border px-4 py-3 text-sm last:border-b-0"
                    key={rule.id}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium text-foreground">{rule.rule_code}</span>
                      <span className="text-xs text-muted-foreground">
                        {rule.exchange?.code ?? "市场通用"}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {rule.effective_from}
                      {rule.effective_to ? ` 至 ${rule.effective_to}` : " 起"}
                    </p>
                    <p className="mt-2 leading-6 text-muted-foreground">
                      {formatMarketRuleValue(rule.rules)}
                    </p>
                  </li>
                ))}
                {detailState.status === "ready" && filteredRules.length === 0 ? (
                  <li className="p-4">
                    <EmptyState>暂无符合条件的规则。</EmptyState>
                  </li>
                ) : null}
                </ul>
              </CardContent>
            </Card>
          </div>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-5 xl:grid-cols-2">
        {markets.map((market) => {
          const marketDetails = details[market.code] ?? { rules: [], sessions: [] };
          return (
            <Card className="bg-card/90" key={market.code}>
              <CardContent className="p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-sm font-semibold text-primary">{market.code}</p>
                  <h2 className="mt-1 text-xl font-semibold text-foreground">{market.name}</h2>
                </div>
                <div className="text-right text-sm text-muted-foreground">
                  <p>{market.currency}</p>
                  <p className="mt-1">{market.timezone}</p>
                </div>
              </div>

              <div className="mt-5 border-t border-border pt-4">
                <h3 className="text-sm font-semibold text-foreground">交易所</h3>
                <div className="mt-3 flex flex-wrap gap-2">
                  {market.exchanges.map((exchange) => (
                    <Badge key={exchange.id} variant="secondary">
                      {exchange.code} · {exchange.name}
                    </Badge>
                  ))}
                </div>
              </div>

              <div className="mt-5 border-t border-border pt-4">
                <h3 className="text-sm font-semibold text-foreground">交易时段</h3>
                <ul className="mt-3 flex flex-col gap-2 text-sm text-muted-foreground">
                  {marketDetails.sessions.map((session) => (
                    <li className="flex justify-between gap-4" key={session.id}>
                      <span>{formatTradingSession(session)}</span>
                      <span>#{session.order}</span>
                    </li>
                  ))}
                  {marketDetails.sessions.length === 0 ? (
                    <li>
                      <EmptyState>暂无交易时段。</EmptyState>
                    </li>
                  ) : null}
                </ul>
              </div>

              <div className="mt-5 border-t border-border pt-4">
                <h3 className="text-sm font-semibold text-foreground">生效规则</h3>
                <ul className="mt-3 flex flex-col gap-3">
                  {marketDetails.rules.map((rule) => (
                    <li className="text-sm" key={rule.id}>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium text-foreground">{rule.rule_code}</span>
                        <span className="text-xs text-muted-foreground">
                          {rule.effective_from}
                          {rule.effective_to ? ` 至 ${rule.effective_to}` : " 起"}
                        </span>
                      </div>
                      <p className="mt-1 leading-6 text-muted-foreground">
                        {formatMarketRuleValue(rule.rules)}
                      </p>
                    </li>
                  ))}
                  {marketDetails.rules.length === 0 ? (
                    <li>
                      <EmptyState>暂无生效规则。</EmptyState>
                    </li>
                  ) : null}
                </ul>
              </div>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </section>
  );
}
