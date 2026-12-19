"use client";

import { SignalSchedule } from "./signal-schedule";
import { instrumentLink } from "@/features/market/instrument-link";
import {
  dividendCodes,
  dividendMarginCodes,
  financingPercent,
  strategyFamilies,
  strategyFamily,
} from "./model";
import { ActionLink } from "@/components/layout/action-link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Plus,
  ArrowUpRight,
  Archive,
  ChartNoAxesCombined,
  Radio,
  Play,
  RefreshCw,
  ShieldCheck,
  Settings2,
  ArrowLeft,
} from "lucide-react";
import Link from "next/link";
import { useState, useRef, useEffect } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { WorkspaceGroup, WorkspaceSplit } from "@/components/layout/page-layout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { PagedItems } from "@/components/ui/paged-items";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { FeeAccountField } from "../decisions/commission-preset";
import { SelectField } from "@/components/ui/select-field";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { getJson, postJson } from "@/lib/api/core";
import { formatChinaDateTime } from "@/lib/time";

import { phases } from "./dividend-history";
import { HistoryDesk, type ReplaySettings } from "./history";
import { LiveStart, emptySeed, seedPayload, seedReady } from "./live-start";
import type { ComparisonProof } from "./model";
import { LiveControls } from "./live-controls";
import { LiveOverview } from "./live-overview";
import { RunPanel } from "./run-panel";
import { type Mode, type Workspace, livePlanInterval, money, signalStatus, signalLabels } from "./model";

import { dividendSeries, strategyName } from "./strategy-label";

const path = "/api/v1/resonance";
const detail: Record<string, string> = {
  "DIV-G4-J40":
    "上期核心股竞争席位时得分提高 20%，配置权重按原分数计算。单股买入按净资产的 40% 限制，每周超过 45% 时计划减至 40%。",
  "DIV-G4-HF":
    "沿用五股核心复选规则，仅高频入选股可融资。上限为净资产的 100%，防御时降为零，解除后同一期暂停两次股票买入计划。",
  "DIV-G4-C": "升级核心前复核上期排名。5 只核心股占股票预算的 80%，另设 8 只卫星股。",
  "DIV-P12-M": "月榜前 12 名，动态配置股票与国债。",
  "DIV-P16-M": "月榜前 16 名，扩大候选范围。",
};

function listed(code: string) { return dividendCodes.includes(code);
}

const defaultStrategy = "DIV-P12-M";

export function ResonanceWorkspace({
  initialMode = "history",
  initialIdentity = "",
  initialStrategy: requestedCode = "",
}: {
  initialMode?: Mode;
  initialIdentity?: string;
  initialStrategy?: string;
}) {
  const session = useSession();
  const validCode = listed(requestedCode) ? requestedCode : "";
  const initialStrategy = initialMode === "history" ? validCode : "";
  const [liveHint, setLiveHint] = useState(initialMode === "live" ? validCode : "");
  const [initial, setInitial] = useState(initialIdentity);
  const [showDelisted, setShowDelisted] = useState(Boolean(requestedCode && !validCode && !initialIdentity));
  const [mode, setMode] = useState<Mode>(initialMode);
  const [family, setFamily] = useState("dividend");
  const [settings, saveSettings] = useState<Record<string, ReplaySettings>>({});
  const [replayPhase, setReplayPhase] = useState("1");
  const [code, setCode] = useState(initialStrategy || defaultStrategy);
  function switchMode(value: string) {
    if (value !== "live" && value !== "history") return;
    setShowDelisted(false);
    setLiveHint("");
    setInitial("");
    setMode(value);
    const url = new URL(window.location.href);
    url.searchParams.delete("identity");
    url.searchParams.delete("backtest");
    url.searchParams.delete("strategy");
    url.searchParams.set("mode", value);
    if (value === "history")
      url.searchParams.set("strategy", code);
    window.history.replaceState(null, "", url);
  }
  if (session.status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!session.user || !session.accessToken)
    return <LoginRequiredState>登录后管理策略运行。</LoginRequiredState>;
  const owner = session.user.id;
  const write = session.user.roles.some((r) => r === "admin" || r === "trader");
  return (
    <WorkspacePage
      title="策略运行"
      actions={
        <Button asChild variant="outline">
          <Link href="/market/overview">
            市场驾驶舱
            <ArrowUpRight />
          </Link>
        </Button>
      }
      navigation={
        <Tabs value={mode} onValueChange={switchMode}>
          <TabsList aria-label="运行模式" className="[&>button]:flex-1 sm:[&>button]:flex-none">
            <TabsTrigger value="history">
              <ChartNoAxesCombined className="size-4" aria-hidden />
              历史回放
            </TabsTrigger>
            <TabsTrigger value="live">
              <Radio className="size-4" aria-hidden />
              实盘跟踪
            </TabsTrigger>
          </TabsList>
        </Tabs>
      }
    >
      {showDelisted && (
        <Alert>
          <AlertTitle>原策略已下架</AlertTitle>
          <AlertDescription>
            该策略仍在研究中。已有实盘记录可在「实盘跟踪」的运行记录中查看。
          </AlertDescription>
        </Alert>
      )}
      {mode === "history" ? (
        <HistoryDesk
          key={owner + family}
          setFamily={setFamily}
          saved={settings[owner + family]}
          remember={(value) => saveSettings((current) => ({ ...current, [owner + family]: value }))}
          token={session.accessToken}
          owner={owner}
          family="dividend"
          initial={code}
          phase={replayPhase}
          setPhase={setReplayPhase}
          description={detail[code]}
          onStrategy={(value) => {
            setShowDelisted(false);
            setCode(value);
          }}
        />
      ) : (
        <Desk
          initial={initial}
          requested={liveHint}
          key={owner + mode + write}
          mode={mode}
          owner={owner}
          token={session.accessToken}
          write={write}
        />
      )}
    </WorkspacePage>
  );
}

function Desk({
  mode,
  owner,
  token,
  write,
  initial,
  requested,
}: {
  requested: string;
  initial: string;
  mode: "live";
  owner: string;
  token: string;
  write: boolean;
}) {
  const [initialTab, setInitialTab] = useState<"positions" | "account">();
  const [history, setHistory] = useState(initial);
  const [choice, setChoice] = useState(requested || defaultStrategy);
  const [adding, setAdding] = useState(false);
  const [feeAccount, setFeeAccount] = useState("credit");
  const [phase, setPhase] = useState("1");
  const overview = useRef<HTMLDivElement>(null);
  const detailRef = useRef<HTMLDivElement>(null);
  const scrollToDetail = useRef(false);
  const [planFilter, setPlanFilter] = useState({ search: "", status: "all" });
  const [lastViewed, setLastViewed] = useState("");
  const [account, setAccount] = useState("");
  const [seed, setSeed] = useState(emptySeed);
  const [managing, setManaging] = useState(false);
  const finance = Boolean(financingPercent(choice));
  const [stopping, setStopping] = useState(false);
  const [watch, setWatch] = useState(0);
  const client = useQueryClient();
  const key = ["resonance", owner, mode];
  const query = useQuery<Workspace>({
    queryKey: [...key, history],
    placeholderData: (previous) => previous,
    queryFn: ({ signal }) =>
      getJson<Workspace>(
        path +
          "?" +
          new URLSearchParams({
            mode,
            include_dividend: "true",
            ...(history ? { identity: history } : {}),
          }),
        token,
        signal,
      ),
    refetchInterval: (query) =>
      Date.now() < watch ? 3000 : mode === "live" ? livePlanInterval(Date.now(), query.state.data?.runs) : 60000,
  });
  const benchmarks = query.data?.benchmarks.filter((b) => listed(b.code)).map((b) => ({
    ...b, name: strategyName(b.code, b.name) ?? b.name,
  }));
  const active =
    benchmarks?.flatMap((b) => (query.data?.runs ?? []).filter((r) => r.active && r.strategy === b.code)) ??
    [];
  const remaining = benchmarks?.filter((b) => !active.some((r) => r.strategy === b.code)) ?? [];
  // 列表接口会附带默认实例，只有明确选中项目时才展示详情。
  const run = history && query.data?.run?.id === history ? query.data.run : null;
  const listOpen = !history;
  const available =
    query.data?.accounts.filter(
      (a) => !query.data?.runs.some((r) => (r.active || r.bound) && r.account_id === a.id),
    ) ?? [];
  function jump(target: HTMLDivElement | null) {
    target?.focus({ preventScroll: true });
    target?.scrollIntoView?.({ block: "start" });
  }
  useEffect(() => {
    if (scrollToDetail.current && run?.id === history && !query.isPlaceholderData) {
      jump(detailRef.current);
      scrollToDetail.current = false;
    }
  }, [run?.id, history, query.isPlaceholderData, listOpen]);
  function remember(id: string) {
    setHistory(id);
    const url = new URL(window.location.href);
    if (id) url.searchParams.delete("backtest");
    url.searchParams.delete("strategy");
    if (id) url.searchParams.set("identity", id);
    else url.searchParams.delete("identity");
    window.history.replaceState(null, "", url);
  }
  function select(id: string, tab?: "positions" | "account") {
    setInitialTab(tab);
    scrollToDetail.current = Boolean(id);
    if (id) setLastViewed(id);
    setAdding(false);
    remember(id);
    setManaging(false);
    if (!syncing) setWatch(0);
  }

  const change = useMutation({
    mutationFn: async (action: "start" | "stop" | "refresh") =>
      postJson<{ id: string }, object>(
        path +
          (action === "start" ? "" : "/" + run?.id + "/" + action) +
          (action === "stop" ? "?version=" + run?.version : ""),
        action === "start"
          ? {
              mode,
              strategy: choice,
              ...(!finance && feeAccount === "ordinary" ? { fee_account: "ordinary" } : {}),
              ...(choice.startsWith("DIV-") ? { phase: Number(phase) } : {}),
              ...(account ? { account_id: account } : { opening: seedPayload(seed, finance) }),
            }
          : {},
        token,
      ),
    onSuccess: async (result, action) => {
      if (action === "start") scrollToDetail.current = true;
      setStopping(false);
      setAdding(false);
      setAccount("");
      setSeed(emptySeed);
      if (action !== "refresh") setManaging(false);
      if (action !== "refresh") {
        setLastViewed("");
      }
      remember(action === "stop" ? "" : (result?.id ?? ""));
      setWatch(action === "stop" ? 0 : Date.now() + 180000);
      await client.invalidateQueries({ queryKey: key });
    },
  });
  const targets = active.filter((r) => !r.paused);
  const [timedOut, setTimedOut] = useState(false);
  const sync = useMutation({
    mutationFn: async () => {
      const prior = new Map(targets.map((r) => [r.id, r.checked]));
      const ids = await postJson<string[], object>(path + "/refresh-active?mode=" + mode, {}, token);
      return { prior, ids };
    },
    onSuccess: async () => {
      setTimedOut(false);
      setWatch(Date.now() + 180000);
      await client.invalidateQueries({ queryKey: key });
    },
  });
  const tracked = targets.filter((r) => sync.data?.ids.includes(r.id));
  const checked = tracked.filter((r) => r.checked && r.checked !== sync.data?.prior.get(r.id));
  const pending = checked.length < tracked.length;
  const syncing = pending && !timedOut;
  useEffect(() => {
    if (!pending) return;
    const timer = setTimeout(() => setTimedOut(true), 180000);
    return () => clearTimeout(timer);
  }, [pending, sync.data]);
  if (query.isPending) return <LoadingState>正在读取策略与账户</LoadingState>;
  if (query.isError)
    return (
      <>
        <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
        {history && <Button onClick={() => select("")}>返回实盘列表</Button>}
      </>
    );
  const data = query.data;
  const selected = benchmarks?.find((item) => item.code === (run?.strategy ?? choice));
  const canStart = remaining.some((item) => item.code === choice);
  if (history && !query.isPlaceholderData && !run)
    return (
      <EmptyState
        title="未找到该实盘项目"
        action={<Button onClick={() => select("")}>返回实盘列表</Button>}
      />
    );
  if (listOpen && !benchmarks?.length)
    return (
      <Alert>
        <AlertTitle>当前版本尚未加载</AlertTitle>
        <AlertDescription>
          请刷新策略目录并核对 API 版本。
          <Button variant="outline" onClick={() => void query.refetch()}>
            重新读取
          </Button>
        </AlertDescription>
      </Alert>
    );
  const family = strategyFamily(choice);
  function chooseStrategy(value: string) {
    setChoice(value);
    setPhase("1");
    if (financingPercent(value)) setFeeAccount("credit");
    setAccount("");
    setSeed({
      ...emptySeed,
      ...(!account && !seed.stocks.length && !Number(seed.debt)
        ? { cash: seed.cash, start: seed.start, available: seed.available }
        : {}),
    });
  }
  const linked = available.find((a) => a.id === account);
  const fresh = !account;
  const busy = change.isPending || query.isPlaceholderData;

  const archived = data.runs.filter((r) => !r.active);
  const createDialog = listOpen && write && (
    <Dialog
      open={adding}
      onOpenChange={(open) => {
        if (change.isPending) return;
        if (open) {
          const next = remaining.find((item) => item.code === requested) ?? remaining[0];
          if (!next) return;
          setChoice(next.code);
          setPhase("1");
          setFeeAccount("credit");
          setSeed(emptySeed);
          setAccount("");
        }
        change.reset();
        setAdding(open);
      }}
    >
      <DialogTrigger asChild>
        <Button size="sm" disabled={!remaining.length || query.isFetching}>
          <Plus aria-hidden />
          新增实盘
        </Button>
      </DialogTrigger>
      <DialogContent
        size="detail"
        layout="custom"
        className="grid-rows-[auto_minmax(0,1fr)_auto] gap-0 p-0"
        onPointerDownOutside={(event) => event.preventDefault()}
      >
        <DialogHeader className="border-b py-4 pl-5">
          <DialogTitle>新增实盘</DialogTitle>
          <DialogDescription>选择策略并确认起始资金和持仓。启动跟踪不会向券商下单。</DialogDescription>
        </DialogHeader>
        <div inert={change.isPending} className="min-h-0 min-w-0 overflow-y-auto overscroll-contain p-3 sm:p-5">
          {canStart ? (
            <WorkspaceSplit columns="balanced">
              <Card density="compact">
                <CardHeading title="选择实盘策略" />
                <CardContent layout="grid">
                  <FieldGroup>
                    {strategyFamilies.length > 1 && (
                      <SelectField
                        label="策略系列"
                        value={family}
                        options={strategyFamilies.filter((f) =>
                          remaining.some((b) => strategyFamily(b.code) === f.value),
                        )}
                        onChange={(value) => {
                          const first = remaining.find((b) => strategyFamily(b.code) === value);
                          if (first) chooseStrategy(first.code);
                        }}
                      />
                    )}
                    <SelectField
                      label="策略"
                      value={choice}
                      onChange={chooseStrategy}
                      options={remaining
                        .filter((b) => strategyFamily(b.code) === family)
                        .map((b) => ({ value: b.code, label: b.code + " · " + b.name }))}
                    />
                  </FieldGroup>
                  <p className="text-sm text-muted-foreground">
                    {detail[choice] ?? detail[choice.replace(/-R1$/, "-A1")]}
                  </p>
                  <FeeAccountField creation value={feeAccount} onChange={setFeeAccount} financing={finance} />
                  <FactGrid
                    columns={2}
                    facts={[
                      { label: "资金方式", value: finance ? "信用账户 · 现金优先" : "仅使用现金" },
                      { label: "首次计划", value: "最近收盘后可执行的开盘计划" },
                    ]}
                  />
                  <details>
                    <summary>
                      策略规则与参数{family === "dividend" ? " · 第 " + phase + " 调仓周" : ""}
                    </summary>
                    {family === "dividend" && (
                      <SelectField label="调仓周位" value={phase} onChange={setPhase} options={phases} />
                    )}
                    <FactGrid
                      columns={2}
                      facts={
                        [
                              {
                                label: "单股预算上限",
                                value: Math.round((selected?.stock ?? 0) * 100) + "%",
                              },
                              {
                                label: "行业预算上限",
                                value: Math.round((selected?.industry ?? 0) * 100) + "%",
                              },
                            ]
                      }
                    />
                  </details>
                  <Alert>
                    <AlertTitle>
                      {"手动执行 · 独立" + (finance ? "信用" : "现金") + "账户"}
                    </AlertTitle>
                    <AlertDescription>
                        <>
                          {choice.startsWith("DIV-G4-") && (
                            <>
                              起始权益至少 3 万元。低于 5 万元时同步计算 50 万元影子组合，等效本金低于 10
                              万元时参考其整手配置。每周更新选股和防御，按本人已确认持仓调仓。股票和国债按固定数量与限价竞价，不预支卖出款。请先核对全部回报再切换基准。
                            </>
                          )}
                          历史核验不授予交易权限。请核对创业板权限及 {instrumentLink("511010", "国债 ETF")}
                          。缺少当周目标时暂停出单。
                        </>
                      仅生成复核清单，实际委托和成交须在券商端确认。
                    </AlertDescription>
                    {finance && (
                      <AlertDescription>
                        {dividendMarginCodes.includes(choice) && "仅高频入选股可融资，防御期暂停融资。"}
                        现金优先，融资余额上限为净资产的 {financingPercent(choice)}
                        %，另受券商额度限制。请在券商确认可融标的。
                      </AlertDescription>
                    )}
                  </Alert>
                </CardContent>
              </Card>
              <Card density="compact">
                <CardHeader>
                  <CardTitle>
                    {choice} · {selected?.name} · 确认起始资金
                  </CardTitle>
                </CardHeader>
                <CardContent layout="grid" spacing="roomy">
                  <FieldGroup>
                    <SelectField
                      label="资金来源"
                      value={account || "new"}
                      onChange={(v) => setAccount(v === "new" ? "" : v)}
                      options={[
                        { value: "new", label: "新资金 · 默认空仓启动" },
                        ...available.map((a) => ({
                          value: a.id,
                          label: a.name + " · 可用 " + money(Number(a.cash)) + " 元",
                        })),
                      ]}
                      description={
                        account ? "沿用所选账本的全部持仓和资金。" : "已有资金请直接选原账本，避免重复记账。"
                      }
                    />
                    {fresh && <LiveStart value={seed} change={setSeed} finance={finance} />}
                  </FieldGroup>
                  {fresh && seed.cash && !seedReady(seed, finance) && (
                    <p className="text-sm text-warning" role="status">
                      {finance && !seed.credit
                        ? "请填写券商剩余可融额度，无额度填 0。"
                        : seed.stocks.length
                          ? "请核对股票代码、日期、股数、价格和资产净额。"
                          : "请核对资金，净资产需大于零，可用现金不能超过余额。"}
                    </p>
                  )}
                  {(!write || !fresh) && (
                    <p className="text-xs leading-5 text-muted-foreground">
                      {!write ? "当前角色仅可查看。" : "系统不向券商发送委托。确认入账后才会更新持仓。"}
                    </p>
                  )}
                </CardContent>
              </Card>
            </WorkspaceSplit>
          ) : (
            <EmptyState title="该策略已不可用或已在跟踪">请关闭窗口，重新选择可用策略。</EmptyState>
          )}
        </div>
        <div className="grid min-w-0 gap-2 border-t px-4 py-3">
          {change.isError && (
            <div className="max-h-[25dvh] overflow-y-auto">
              <ApiErrorAlert error={change.error} />
            </div>
          )}
          <DialogFooter className="flex-row justify-end">
            <DialogClose asChild>
              <Button variant="outline" disabled={change.isPending}>
                取消
              </Button>
            </DialogClose>
            <Button
              disabled={
                !canStart ||
                !write ||
                busy ||
                (fresh
                  ? !seedReady(seed, finance) ||
                    (choice.startsWith("DIV-G4-") &&
                      Number(seed.cash) +
                        seed.stocks.reduce((sum, p) => sum + Number(p.price) * Number(p.qty), 0) -
                        (finance ? Number(seed.debt || 0) : 0) <
                        30000)
                  : !linked)
              }
              onClick={() => change.mutate("start")}
            >
              <Play />
              {busy ? "正在启动" : fresh ? "确认资金并启动实盘" : "开启实盘跟踪"}
            </Button>
          </DialogFooter>
        </div>
      </DialogContent>
    </Dialog>
  );
  const backToOverview = (
    <Button
      variant="outline"
      disabled={change.isPending}
      onClick={() => {
        select("");
        change.reset();
        if (run?.active) setLastViewed(run.id);
        requestAnimationFrame(() => jump(overview.current));
      }}
    >
      <ArrowLeft aria-hidden />
      返回实盘列表
    </Button>
  );
  return (
    <>
      {sync.isError && <ApiErrorAlert error={sync.error} onRetry={() => sync.mutate()} />}
      <WorkspaceGroup aria-label={"实盘运行"}>
        {listOpen && (
          <Card density="compact">
            <CardContent
              ref={overview}
              tabIndex={-1}
              className="scroll-mt-20"
              layout="stack"
              spacing="compact"
            >
              {tracked.length > 0 && (
                <span role="status" className="text-sm text-muted-foreground">
                  {syncing ? "同步中" : pending ? "部分账户尚未返回，可重新同步" : "同步检查完成"} · 已检查{" "}
                  {checked.length}/{tracked.length}
                  {Object.entries(signalLabels).map(([kind, label]) => {
                    const count = tracked.filter((r) => signalStatus(r)?.kind === kind).length;
                    return count ? <span key={kind}> · {label} {count}</span> : null;
                  })}
                </span>
              )}
              <InlineGroup justify="between" spacing="default">
                <div className="grid gap-1">
                  <h2 className="text-lg font-semibold">实盘项目</h2>
                  <span className="text-sm text-muted-foreground">
                    运行中 {targets.length} · 已暂停 {active.length - targets.length}
                    {write && (remaining.length ? " · 可新增 " + remaining.length : " · 所有策略均已跟踪")}
                  </span>
                </div>
                <InlineGroup className="max-sm:w-full max-sm:gap-1 max-sm:[&>button]:grow max-sm:[&>button]:px-2 max-sm:[&>button>svg]:hidden">
                  <Dialog>
                    <DialogTrigger asChild>
                      <Button variant="outline" size="sm">
                        <ShieldCheck />
                        策略规则
                      </Button>
                    </DialogTrigger>
                    <DialogContent size="wide">
                      <DialogHeader>
                        <DialogTitle>策略执行规则</DialogTitle>
                        <DialogDescription>默认规则与当前实盘设置可能不同。</DialogDescription>
                      </DialogHeader>
                      <Card>
                        <CardHeading
                          title={dividendSeries}
                          description="月榜前 16 名和前 12 名两种方案均按近 12 期入选次数的三次方加权。五股核心复选从前 11 名中筛选，按四次方加权后分配核心股与卫星股预算。开盘竞价不限笔数，股票现金优先，三个现金基准不融资。两个融资版本仅对多次入榜的股票开放融资，国债只用现金。"
                        />
                      </Card>
                    </DialogContent>
                  </Dialog>
                  {archived.length > 0 && (
                    <Dialog>
                      <DialogTrigger asChild>
                        <Button size="sm" variant="outline">
                          <Archive aria-hidden />
                          运行记录
                        </Button>
                      </DialogTrigger>
                      <DialogContent>
                        <DialogHeader>
                          <DialogTitle>运行记录</DialogTitle>
                          <DialogDescription>查看已归档或已下架的实盘项目。</DialogDescription>
                        </DialogHeader>
                        <PagedItems items={archived} size={8} label="实盘运行记录">
                          {(items) =>
                            items.map((item) => (
                              <Button
                                key={item.id}
                                variant="outline"
                                className="h-auto flex-wrap justify-between"
                                onClick={() => select(item.id)}
                              >
                                <span>
                                  {item.delisted ? "已下架" : "已归档"} · {item.strategy}
                                </span>
                                <span className="text-xs tabular-nums text-muted-foreground">
                                  {formatChinaDateTime(item.created)} 启动
                                </span>
                              </Button>
                            ))
                          }
                        </PagedItems>
                      </DialogContent>
                    </Dialog>
                  )}
                  {write && targets.length > 1 && (
                    <Button
                      variant="outline"
                      disabled={busy || sync.isPending || syncing}
                      onClick={() => sync.mutate()}
                    >
                      <RefreshCw />
                      同步全部（{targets.length}）
                    </Button>
                  )}
                  {createDialog}
                </InlineGroup>
              </InlineGroup>
            </CardContent>
          </Card>
        )}
        {listOpen && !active.length && (
          <EmptyState title="暂无实盘项目">
            {write ? "点击「新增实盘」选择策略，再确认资金和持仓。" : "当前账户暂无实盘跟踪记录。"}
          </EmptyState>
        )}
        {listOpen && active.length > 0 && (
          <LiveOverview
            filter={planFilter}
            setFilter={setPlanFilter}
            runs={active}
            accounts={data.accounts}
            selected={lastViewed}
            select={select}
          />
        )}
        {!listOpen && (
          <>
            {query.isPlaceholderData ? (
              <LoadingState>正在切换策略</LoadingState>
            ) : (
              <>
                {run ? (
                  <Card density="compact">
                    <CardContent
                      ref={detailRef}
                      tabIndex={-1}
                      className="flex scroll-mt-20 flex-wrap items-center justify-between gap-3 rounded-lg focus:outline-none focus-visible:ring-1 focus-visible:ring-inset focus-visible:ring-ring"
                    >
                      <div className="grid min-w-0 gap-1.5">
                        <InlineGroup>
                          <h2 className="text-lg font-semibold">
                            {run.strategy} · {selected?.name ?? "历史记录"}
                          </h2>
                          <Badge
                            variant="secondary"
                            className={run?.active && !run.paused ? "bg-primary/10 text-primary" : undefined}
                          >
                            {run?.delisted
                              ? "已下架"
                              : run?.active
                                ? run.paused
                                  ? "已暂停"
                                  : "跟踪中"
                                : "已归档"}
                          </Badge>
                        </InlineGroup>
                        {run && (
                          <InlineGroup className="gap-x-3 gap-y-1 text-xs tabular-nums text-muted-foreground">
                            {run.actual && (
                              <>
                                <span className="font-medium text-foreground">{run.actual.account}</span>
                                <span>
                                  可用现金{" "}
                                  <strong className="text-sm text-foreground">
                                    {money(run.actual.cash)}
                                  </strong>{" "}
                                  元
                                </span>
                              </>
                            )}
                            <span>{formatChinaDateTime(run.created)} 启动</span>
                          </InlineGroup>
                        )}
                      </div>
                      <InlineGroup
                        align="end"
                        className="max-sm:w-full max-sm:gap-1 max-sm:[&>button]:grow max-sm:[&>button]:px-1.5 max-sm:[&>button>svg]:hidden"
                      >
                        {backToOverview}
                        <SignalSchedule run={run} />
                        {write && run?.active ? (
                          <Button
                            variant="outline"
                            disabled={busy || run.paused}
                            onClick={() => change.mutate("refresh")}
                          >
                            <RefreshCw />
                            同步盘后数据
                          </Button>
                        ) : null}
                        {run && (!run.delisted || (run.bound && write)) && (
                          <Dialog open={managing} onOpenChange={setManaging}>
                            <DialogTrigger asChild>
                              <Button variant="outline">
                                <Settings2 aria-hidden />
                                管理策略
                              </Button>
                            </DialogTrigger>
                            <DialogContent size="wide">
                              <DialogHeader>
                                <DialogTitle>管理策略 · {run.strategy}</DialogTitle>
                                <DialogDescription>
                                  {selected?.name ?? "已下架"} · {run.actual?.account ?? "归档账户"}
                                </DialogDescription>
                              </DialogHeader>
                              {!run.delisted && (
                                <LiveControls
                                  key={run.id}
                                  run={run}
                                  data={data}
                                  token={token}
                                  write={write}
                                  onUpdated={(watch, id) => {
                                    if (id) remember(id);
                                    setManaging(false);
                                    setWatch(watch ? Date.now() + 180000 : 0);
                                  }}
                                />
                              )}
                              {run.admission && <ResearchProof proof={run.admission} />}
                              {write && (run.active || run.bound) && (
                                <Dialog open={stopping} onOpenChange={setStopping}>
                                  <DialogTrigger asChild>
                                    <Button variant="outline" className="justify-self-start text-destructive">
                                      <Archive />
                                      停止并归档
                                    </Button>
                                  </DialogTrigger>
                                  <DialogContent>
                                    <DialogHeader>
                                      <DialogTitle>
                                        停止 {run.strategy} 的{"实盘跟踪"}？
                                      </DialogTitle>
                                      <DialogDescription>
                                        保留已有记录，停止生成后续信号。此操作不会卖出持仓或改变券商账户。
                                        {run.delisted
                                          ? "归档后解除账户绑定。"
                                          : "临时中断可用暂停跟踪。归档后也可用原设置新建跟踪。"}
                                      </DialogDescription>
                                    </DialogHeader>
                                    <DialogFooter>
                                      <Button variant="outline" onClick={() => setStopping(false)}>
                                        取消
                                      </Button>
                                      {change.isError && <ApiErrorAlert error={change.error} />}
                                      <Button
                                        variant="destructive"
                                        disabled={busy}
                                        onClick={() => change.mutate("stop")}
                                      >
                                        停止并归档
                                      </Button>
                                    </DialogFooter>
                                  </DialogContent>
                                </Dialog>
                              )}
                            </DialogContent>
                          </Dialog>
                        )}
                      </InlineGroup>
                    </CardContent>
                  </Card>
                ) : null}
                {change.isError ? (
                  <ApiErrorAlert error={change.error} onRetry={() => void query.refetch()} />
                ) : null}
                {run ? (
                  <RunPanel
                    initialTab={initialTab}
                    key={run.id + (run.account_id ?? "")}
                    run={run}
                    write={write && !run.delisted}
                    token={token}
                    onPosted={() => {
                      if (!run.paused) setWatch(Date.now() + 180000);
                    }}
                    onSync={() => {
                      if (!run.paused) change.mutate("refresh");
                    }}
                    syncing={
                      busy ||
                      Boolean(
                        watch &&
                        Date.now() < watch &&
                        (!run.checked || Date.parse(run.checked) < watch - 180000),
                      )
                    }
                  />
                ) : null}
              </>
            )}
          </>
        )}
      </WorkspaceGroup>
    </>
  );
}

function ResearchProof({ proof }: { proof: ComparisonProof }) {
  return (
    <Card variant="inset" density="compact">
      <CardHeading
        title={
          <>
            研究对照 · {proof.title} {proof.version}
          </>
        }
        description={
          <>
            回测区间 {proof.start} 至 {proof.end} · 启动基准 {proof.strategy}
          </>
        }
      />
      <CardContent className="grid gap-2 text-sm">
        {proof.paper_days && (
          <p>
            启动日后模拟 {proof.paper_days} 个交易日 · 截至 {proof.paper_end} 权益 {proof.paper_equity} 元
          </p>
        )}
        {proof.reason && <p className="break-words">{proof.reason}</p>}
        <ActionLink
          href={`/tasks/runs?operation=backtest.fixed&runId=${encodeURIComponent(proof.backtest_id)}#run-detail`}
        >
          查看原回测
        </ActionLink>
      </CardContent>
    </Card>
  );
}
