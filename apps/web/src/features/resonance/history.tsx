import { ArrowDown, GitCompareArrows, Play, SlidersHorizontal } from "lucide-react";
import { useIsMobile } from "@/hooks/use-mobile";
import { addDays, format, parseISO, subMonths } from "date-fns";
import { useRef, useState } from "react";
import { queryOptions, useQueries, useQuery } from "@tanstack/react-query";
import { WorkspaceGroup } from "@/components/layout/page-layout";
import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { DatePickerField } from "@/components/ui/date-picker-field";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { InputField } from "@/components/ui/input-field";
import { FeeAccountField } from "../decisions/commission-preset";
import { SelectField } from "@/components/ui/select-field";
import { getJson } from "@/lib/api/core";
import { benchmarkLabel, dividendCodes, dividendMarginCodes, strategyFamilies } from "./model";
import { Comparison } from "./comparison";
import { dividendLedger, phases, type DividendResult } from "./dividend-history";
import { ReplayReport } from "./replay-report";

const options = {
  dividend: dividendCodes.map((value) => ({ value, label: benchmarkLabel(value) })),
};
type Family = keyof typeof options;
export type ReplaySettings = {
  start: string;
  end: string;
  capital: string;
  strategy: string;
  feeAccount: string;
  phase: string;
};
const defaults = {
  dividend: { start: "", end: "", capital: "200000" },
};
function trailingStart(end: string, months: number) {
  return format(addDays(subMonths(parseISO(end), months), 1), "yyyy-MM-dd");
}
export function HistoryDesk({
  owner,
  token,
  family,
  saved,
  remember,
  setFamily,
  initial,
  phase,
  setPhase,
  onStrategy,
  description,
}: {
  owner: string;
  token: string;
  family: Family;
  saved?: ReplaySettings;
  remember: (settings: ReplaySettings) => void;
  setFamily: (family: string) => void;
  initial: string;
  phase: string;
  setPhase: (v: string) => void;
  onStrategy: (v: string) => void;
  description: string;
}) {
  const [draft, setDraft] = useState({
    ...defaults[family],

    feeAccount: "credit",
    phase,
    ...saved,
    strategy: initial,
  });
  const [applied, setApplied] = useState(draft);
  const mobile = useIsMobile();
  const [showParameters, setExpanded] = useState<boolean>();
  const expanded = showParameters ?? !mobile;
  const results = useRef<HTMLDivElement>(null);
  const [comparing, setComparing] = useState(false);
  const dirty = JSON.stringify(draft) !== JSON.stringify(applied);
  function historyQuery(applied: typeof draft, compact = false) {
    return queryOptions({
      queryKey: ["strategy-history", owner, family, applied, compact],
      queryFn: async ({ signal }) => {
        const path = "/api/v1/resonance/";
        const { strategy, capital, start, end } = applied;
          const params = new URLSearchParams({
            strategy,
            phase: applied.phase,
            ...(applied.feeAccount === "ordinary" ? { fee_account: "ordinary" } : {}),
            capital,
            ...(start ? { start } : {}),
            ...(end ? { end } : {}),
            ...(compact ? { compact: "true" } : {}),
          });
          return {
            kind: "dividend" as const,
            data: await getJson<DividendResult>(path + "dividend-history?" + params, token, signal),
          };
      },
      staleTime: 300000,
      refetchInterval: 300000,
      retry: false,
      refetchOnWindowFocus: true,
    });
  }
  const query = useQuery(historyQuery(applied));
  const comparable = options[family].filter(({ value }) =>
    (applied.feeAccount !== "ordinary" || !dividendMarginCodes.includes(value)) &&
    (!value.startsWith("DIV-G4-") || Number(applied.capital) >= 30000),
  );
  const peers = useQueries({
    queries:
      comparing
        ? comparable.map(({ value }) =>
            historyQuery({ ...applied, strategy: value }, value !== applied.strategy),
          )
        : [],
  });
  const failed = peers.find((p) => p.isError);
  const comparisons = peers.flatMap((peer, i) => {
    const source = peer.data;
    if (!source) return [];
    const strategy = comparable[i].value;
    const series: [string, number, boolean][] =
      source.data.daily.map(([day, equity]) => [day, equity, true]);
    return [
      {
        id: strategy,
        strategy,
        capital: source.data.capital,
        series,
      },
    ];
  });
  const result = query.data;
  const first = result?.data.coverage.start;
  const last = result?.data.coverage.end;
  const start = draft.start || first || "",
    end = draft.end || last || "";
  const maximum = 100_000_000;
  const capitalError = !/^\d+(\.\d{1,2})?$/.test(draft.capital) || Number(draft.capital) <= 0
    ? "请输入大于零的本金，最多保留两位小数。"
    : Number(draft.capital) > maximum
      ? "本金不能超过 1 亿元。"
      : draft.strategy.startsWith("DIV-G4-") && Number(draft.capital) < 30000
        ? "增强与进取的回测本金最低为 3 万元。"
        : "";
  const dateError = start && end && start > end
    ? "起始日期晚于结束日期，请调整回放区间。"
    : (first && start && start < first) || (last && end > last)
      ? "日期超出可用区间，请调整日期或选择快捷区间。"
      : "";
  const validCapital = !capitalError;
  const valid = validCapital && !dateError;
  function apply(next: typeof draft) {
    setDraft(next);
    setApplied(next);
    setPhase(next.phase);
    remember(next);
  }
  function select(strategy: string) {
    onStrategy(strategy);
    const next = valid ? draft : applied;
    apply({ ...next, feeAccount: dividendMarginCodes.includes(strategy) ? "credit" : next.feeAccount, strategy });
    setComparing(false);
  }
  const ledger =
    dirty || !result || query.isError
      ? null
      : dividendLedger(result.data, applied.strategy);
  const collapsible = Boolean(ledger?.days.length);
  const label = options[family].find((o) => o.value === applied.strategy)?.label ?? applied.strategy;

  return (
    <WorkspaceGroup aria-label="历史回放">
      <Card density="compact">
        <CardHeading
          level={2}
          title="回放区间"
          description={
            first && last
              ? "可用区间 " + first + " 至 " + last + " · 首日空仓，至少一个交易日"
              : "正在读取可用区间"
          }
          actions={
            <InlineGroup className="max-sm:gap-1 max-sm:[&>button]:px-2">
              {ledger?.days.length ? (
                <Button size="sm" variant="secondary" className="hidden md:inline-flex" onClick={() => {
                  results.current?.focus({ preventScroll: true });
                  results.current?.scrollIntoView({ block: "start" });
                }}>
                  <ArrowDown aria-hidden />查看结果
                </Button>
              ) : null}
              {collapsible && (
                <Button size="sm" variant="secondary" className="px-2"
                  aria-expanded={expanded} aria-controls="replay-fields" onClick={() => setExpanded(!expanded)}>
                  <SlidersHorizontal aria-hidden />{expanded ? "收起参数" : "调整参数"}
                </Button>
              )}
              <Dialog open={comparing} onOpenChange={setComparing}>
                <DialogTrigger asChild>
                  <Button size="sm" variant="outline" disabled={dirty || !ledger?.days.length}>
                    <GitCompareArrows className="hidden sm:block" aria-hidden />策略对比
                  </Button>
                </DialogTrigger>
                <DialogContent size="analysis">
                  <DialogHeader>
                    <DialogTitle>同系列策略对比</DialogTitle>
                    <DialogDescription>
                      {start} 至 {end} · 同区间、同本金
                      {applied.feeAccount === "ordinary" && " · 普通账户仅比较现金策略。"}
                      {Number(applied.capital) < 30000 && " · 本金低于 3 万元，仅比较分散和均衡。"}
                    </DialogDescription>
                  </DialogHeader>
                  {failed ? (
                    <ApiErrorAlert error={failed.error} onRetry={() => void failed.refetch()} />
                  ) : peers.some((p) => p.isPending) ? (
                    <LoadingState>正在计算同系列回放</LoadingState>
                  ) : (
                    <Comparison
                      runs={comparisons}
                      selected={applied.strategy}
                      select={select}
                    />
                  )}
                </DialogContent>
              </Dialog>
            </InlineGroup>
          }
        />
        <CardContent id="replay-fields" layout="stack" className={collapsible && !expanded ? "hidden" : undefined}>
          <form className="grid min-w-0 gap-3" onSubmit={(event) => {
            event.preventDefault();
            if (valid && !query.isFetching) {
              if (dirty) apply(draft);
              else void query.refetch();
            }
          }}>
            <FieldGroup
              layout="filters"
              className={strategyFamilies.length > 1 ? "grid-cols-2 lg:grid-cols-6 xl:grid-cols-[1fr_1.55fr_1fr_1fr_1fr]" : "grid-cols-2 lg:grid-cols-6 xl:grid-cols-[1.55fr_1fr_1fr_1fr]"}
            >
              {strategyFamilies.length > 1 && <SelectField
                label="策略系列"
                className="col-span-full sm:col-span-1 lg:col-span-3 xl:col-span-1"
                value={family}
                onChange={setFamily}
                options={strategyFamilies}
              />}
              <SelectField
                className="col-span-full sm:col-span-1 lg:col-span-3 xl:col-span-1"
                label="策略"
                options={options[family]}
                value={applied.strategy}
                onChange={select}
              />
              <DatePickerField
                fieldClassName="lg:col-span-2 xl:col-span-1"
                label="起始日期"
                value={start}
                minDate={first}
                maxDate={last}
                onChange={(v) => setDraft({ ...draft, start: v })}
              />
              <DatePickerField
                fieldClassName="lg:col-span-2 xl:col-span-1"
                label="结束日期"
                value={end}
                minDate={first}
                maxDate={last}
                onChange={(v) => setDraft({ ...draft, end: v })}
              />
              <InputField
                fieldClassName="col-span-full sm:col-span-1 lg:col-span-2 xl:col-span-1"
                label="每策略本金（元）"
                type="number"
                aria-invalid={Boolean(capitalError)}
                description={capitalError || undefined}
                min={0.01}
                max={maximum}
                step={0.01}
                value={draft.capital}
                onChange={(e) => setDraft({ ...draft, capital: e.target.value })}
              />
            </FieldGroup>
            <InlineGroup justify="between" className="gap-y-1">
              <InlineGroup role="group" aria-label="快捷回放区间" className="gap-1 max-sm:[&>button]:px-2">
                {first &&
                  last &&
                  [
                    ["今年以来", last.slice(0, 4) + "-01-01"],
                    ["近三个月", trailingStart(last, 3)],
                    ["近一年", trailingStart(last, 12)],
                    ["近三年", trailingStart(last, 36)],
                    ["全部", first],
                  ].map(([label, d]) => (
                    <Button
                      key={label}
                      size="sm"
                      type="button"
                      variant="ghost"
                      aria-pressed={start === d && !draft.end && (d !== first || label === "全部")}
                      className="px-2 aria-pressed:bg-accent aria-pressed:text-primary"
                      disabled={!validCapital}
                      onClick={() =>
                        apply({ ...draft, start: d < first ? first : d, end: "" })
                      }
                    >
                      {label}
                    </Button>
                  ))}
              </InlineGroup>
              <InlineGroup role="group" aria-label="快捷设置本金" className="gap-1 max-sm:[&>button]:px-2">
                <span className="mr-1 text-xs text-muted-foreground">本金</span>
                {[5, 10, 20, 50, 100].map(amount => (
                  <Button type="button" size="sm" variant="ghost" key={amount}
                    aria-pressed={Number(draft.capital) === amount * 10000}
                    className="px-2 tabular-nums aria-pressed:bg-accent aria-pressed:text-primary"
                    onClick={() => setDraft({ ...draft, capital: String(amount * 10000) })}>
                    {amount} 万
                  </Button>
                ))}
              </InlineGroup>
            </InlineGroup>
            <InlineGroup justify="between" className="border-t pt-3">
              <span role="status" className={dateError ? "text-sm text-destructive" : dirty ? "text-sm font-medium text-primary" : "text-sm tabular-nums text-muted-foreground"}>
                {dateError || (dirty ? "参数已更改，重新回放后查看对应账本。" :
                  ledger?.days.length ? ledger.days.length + " 个交易日 · " + (draft.end ? "固定结束日期" : "跟随最新收盘") : "")}
              </span>
              <InlineGroup className="max-sm:w-full max-sm:[&>button]:grow">
                {draft.end && (
                  <Button
                    type="button"
                    variant="outline"
                    disabled={!validCapital || Boolean(last && start > last)}
                    onClick={() => apply({ ...draft, end: "" })}
                  >
                    跟随最新
                  </Button>
                )}
                {dirty && <Button type="button" variant="outline" onClick={() => setDraft(applied)}>
                  还原参数
                </Button>}
                <Button
                  disabled={!valid || query.isFetching}
                  type="submit"
                >
                  <Play aria-hidden />{query.isFetching ? "计算中" : "重新回放"}
                </Button>
              </InlineGroup>
            </InlineGroup>
          </form>
          <details>
            <summary>策略规则与参数</summary>
            <p className="my-2 text-sm text-muted-foreground">
              {description}
              {"回测与实盘竞价均不限笔数。"}
              {draft.strategy.startsWith("DIV-G4-") && "起始资金最低 3 万元，不足 5 万元时启用影子账户。"}
            </p>
            <FieldGroup layout="filters">
              {<FeeAccountField value={draft.feeAccount} financing={dividendMarginCodes.includes(draft.strategy)}
                onChange={(feeAccount) => setDraft({ ...draft, feeAccount })} />}
                <SelectField
                  label="调仓周位"
                  options={phases}
                  value={draft.phase}
                  onChange={(phase) => setDraft({ ...draft, phase })}
                />
            </FieldGroup>
          </details>
        </CardContent>
      </Card>
      {query.isError ? (
        <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
      ) : query.isPending ? (
        <LoadingState>正在读取策略回放</LoadingState>
      ) : null}
      {ledger && (
        <ReplayReport
          resultRef={results}
          key={JSON.stringify(applied)}
          ledger={ledger}
          title={label}
          parameters={{ ...applied, start, end }}
        />
      )}
    </WorkspaceGroup>
  );
}
