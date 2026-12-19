import { instrumentLink } from "@/features/market/instrument-link";
import { useStockLabel } from "@/features/market/stock-label";
import { PagedItems } from "@/components/ui/paged-items";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { WorkspaceGroup } from "@/components/layout/page-layout";
import { ReviewButton } from "@/features/signals/review-button";
import { EvidenceLink } from "@/features/signals/evidence-link";
import { InlineGroup } from "@/components/layout/inline-group";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { InputField } from "@/components/ui/input-field";
import { FactGrid } from "@/components/ui/fact-grid";
import { Badge } from "@/components/ui/badge";
import { Actual } from "./actual";
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup, Field, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { SelectField } from "@/components/ui/select-field";
import { money, pct } from "@/features/resonance/model";
import { getJson, postJson } from "@/lib/api/core";
import { formatChinaDateTime } from "@/lib/time";
import {
  type Account,
  type Center,
  type Detail,
  type Plan,
  type Portfolio,
  type Summary,
  path,
} from "./model";
import { DatePicker } from "@/components/ui/date-picker";
import { Diagnostics, Shadow } from "./evaluation";
import { SummaryTable } from "@/components/ui/summary-table";
import { Go } from "./shared";

const labels = { ready: "已冻结", archived: "已归档" };
const actions: Record<string, string> = {
  review: "记录复核",
  reject: "记录不采纳",
};
const rate = (v: number | null) => (v == null ? "—" : pct(v));
type Props = {
  owner: string;
  token: string;
  data: Center;
  id?: string;
  code?: string;
  write: boolean;
  validation: boolean;
};
export function Portfolios({ owner, token, data, id, code, write, validation }: Props) {
  const stockLabel = useStockLabel();
  const cache = useQueryClient();
  const [selected, setSelected] = useState(id ?? data.portfolios[0]?.id ?? "");
  const [editing, setEditing] = useState(!!code || !data.portfolios.length);
  const [view, setView] = useState("account");
  const [scope, setScope] = useState("portfolio");
  const [draft, setDraft] = useState<Plan | null>(null);
  const [decision, setDecision] = useState("none");
  const decisionSymbol = data.decisions?.find((item) => item.id === decision)?.symbol;
  const [note, setNote] = useState("");
  const query = useQuery({
    queryKey: ["strategy-center", owner, selected],
    queryFn: ({ signal }) =>
      getJson<Detail>(path + "/" + encodeURIComponent(selected) + "?compact=true", token, signal),
    enabled: !!selected,
  });
  const detail = query.data;
  useEffect(() => {
    function openReview() {
      if (window.location.hash !== "#plan-review") return;
      setScope("portfolio");
      setView("review");
      requestAnimationFrame(() =>
        document.getElementById("plan-review")?.scrollIntoView?.({ block: "start" }),
      );
    }
    openReview();
    window.addEventListener("hashchange", openReview);
    return () => window.removeEventListener("hashchange", openReview);
  }, [detail?.id]);
  function switchView(next: string) {
    setView(next);
    if (window.location.hash === "#plan-review" && next !== "review") {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
  }
  const drafting = !validation && write && editing;
  const mutation = useMutation({
    mutationFn: (
      body:
        | Plan
        | {
            action: string;
            revision: number;
            note: string;
            decision_id?: string;
          },
    ) =>
      postJson<Portfolio, typeof body>(
        "action" in body ? path + "/" + encodeURIComponent(selected) : path,
        body,
        token,
      ),
    onSuccess: async (p) => {
      if (editing) switchView("account");
      setSelected(p.id);
      setNote("");
      setDecision("none");
      setDraft(null);
      setEditing(false);
      await cache.invalidateQueries({ queryKey: ["strategy-center", owner] });
    },
  });
  const pending = mutation.isPending;
  const initial = code && Object.hasOwn(data.benchmarks, code) ? { [code]: 100 } : { N4: 50, N稳: 50 };
  return (
    <>
      {validation && (
        <Tabs value={scope} onValueChange={setScope}>
          <TabsList aria-label="验证范围">
            <TabsTrigger value="portfolio">组合回放</TabsTrigger>
            <TabsTrigger value="actual">真实账户归因</TabsTrigger>
            <TabsTrigger value="studies">主观判断增量</TabsTrigger>
          </TabsList>
        </Tabs>
      )}
      {(!validation || scope === "portfolio") && (
        <>
          <Card>
            <CardContent>
              <FieldGroup layout="toolbar" className="items-end">
                {data.portfolios.length > 0 ? (
                  <SelectField
                    className="min-w-0 flex-1 basis-64"
                    label="组合版本"
                    value={selected}
                    disabled={pending || drafting}
                    onChange={(v) => {
                      setSelected(v);
                      setNote("");
                      setDecision("none");
                      mutation.reset();
                    }}
                    options={data.portfolios.map((p) => ({
                      value: p.id,
                      label:
                        p.plan.name +
                        " · " +
                        (p.rule_id ?? p.digest).slice(0, 8) +
                        " / " +
                        p.id.slice(0, 6) +
                        " · " +
                        labels[p.status],
                    }))}
                  />
                ) : (
                  <p>还没有冻结的组合。{validation && <Go href="/strategies/portfolios">创建组合</Go>}</p>
                )}
                {!validation && write && (
                  <Button
                    className="w-fit"
                    variant={editing ? "outline" : "default"}
                    disabled={pending}
                    onClick={() => {
                      setDraft(null);
                      setEditing(!editing);
                    }}
                  >
                    {editing ? "取消编辑" : "新建组合"}
                  </Button>
                )}
              </FieldGroup>
            </CardContent>
          </Card>
          {drafting && (
            <Editor
              key={JSON.stringify(draft)}
              initial={
                draft ?? {
                  name: "",
                  capital: 100000,
                  weights: initial,
                  confirmations: 1,
                  cap: 150,
                  portfolio_stock: 150,
                  portfolio_industry: 150,
                  gross_limit: 150,
                  industry_cap: 150,
                  trend: false,
                  financing: false,
                  start: "2023-01-01",
                  end: "2026-12-11",
                }
              }
              names={data.benchmarks}
              pending={pending}
              save={(plan) => mutation.mutate(plan)}
            />
          )}
          {mutation.isError && <ApiErrorAlert error={mutation.error} onRetry={() => void query.refetch()} />}
          {!drafting && (
            <>
              {query.isLoading && <LoadingState>正在读取组合账本</LoadingState>}
              {query.isError ? (
                <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
              ) : (
                detail && (
                  <>
                    <WorkspaceGroup aria-label="组合与账本">
                      <Card>
                        <CardHeading
                          title={
                            <>
                              {detail.plan.name} <Badge variant="secondary">{labels[detail.status]}</Badge>
                            </>
                          }
                          description={
                            <>
                              {formatChinaDateTime(detail.created)} 冻结 · {detail.engine} · 输入{" "}
                              {detail.history.slice(0, 12)}
                            </>
                          }
                        />
                        <CardContent layout="stack">
                          <FactGrid
                            facts={[
                              { label: "初始本金", value: money(detail.plan.capital) + " 元" },
                              {
                                label: "成员预算",
                                value: Object.entries(detail.plan.weights)
                                  .map(([c, w]) => c + " " + w + "%")
                                  .join("、"),
                              },
                              {
                                label: "未分配现金",
                                value: money(detail.replay.comparisons.at(-1)!.reserve) + " 元",
                              },
                              {
                                label: "入选条件",
                                value:
                                  "至少 " +
                                  detail.plan.confirmations +
                                  " 个方案 · " +
                                  (detail.plan.trend ? "上证指数高于 20 个交易日前才开仓" : "不限制市场趋势"),
                              },
                              {
                                label: "成员新开仓上限",
                                value:
                                  "单股 " +
                                  detail.plan.cap +
                                  "% · 单行业 " +
                                  detail.plan.industry_cap +
                                  "% · " +
                                  (detail.plan.financing ? "允许模拟融资" : "仅现金"),
                              },
                              ...(detail.plan.portfolio_stock
                                ? [
                                    {
                                      label: "组合新开仓约束",
                                      value:
                                        "单股 " +
                                        detail.plan.portfolio_stock +
                                        "% · 行业 " +
                                        detail.plan.portfolio_industry +
                                        "% · 总市值 " +
                                        detail.plan.gross_limit +
                                        "%",
                                    },
                                  ]
                                : []),
                            ]}
                          />
                          <InlineGroup>
                            <Go
                              href={
                                "/strategies/" +
                                (validation ? "portfolios" : "validation") +
                                "?id=" +
                                detail.id
                              }
                            >
                              {validation ? "查看逐日账本" : "核对验证结果"}
                            </Go>
                            {!validation && write && (
                              <Button
                                variant="outline"
                                disabled={pending}
                                onClick={() => {
                                  setEditing(true);
                                  setDraft({
                                    ...(Object.fromEntries(
                                      Object.entries(detail.plan).filter(([key]) => key !== "shadow"),
                                    ) as Plan),
                                    portfolio_stock: detail.plan.portfolio_stock ?? 150,
                                    portfolio_industry: detail.plan.portfolio_industry ?? 150,
                                    gross_limit: detail.plan.gross_limit ?? 150,
                                    name: detail.plan.name + " 副本",
                                  });
                                  window.scrollTo(0, 0);
                                }}
                              >
                                复制为新草稿
                              </Button>
                            )}
                          </InlineGroup>
                        </CardContent>
                      </Card>
                      <Tabs value={view} onValueChange={switchView}>
                        <TabsList aria-label="组合内容" level={2}>
                          <TabsTrigger value="account">{validation ? "回放结果" : "回放账本"}</TabsTrigger>
                          <TabsTrigger value="review">人工复核与管理</TabsTrigger>
                        </TabsList>
                        <TabsContent value="account" className="grid gap-3 data-[state=inactive]:hidden">
                          {validation ? (
                            <Comparison detail={detail} />
                          ) : (
                            <Accounts
                              owner={owner}
                              token={token}
                              key={detail.id + detail.revision}
                              detail={detail}
                            />
                          )}
                        </TabsContent>
                        <TabsContent value="review">
                          <Card id="plan-review" className="scroll-mt-24">
                            <CardHeading title={"人工复核 · " + detail.plan.name} />
                            <CardContent layout="stack">
                              {write && (
                                <>
                                  <InputField
                                    label="核对说明"
                                    id="note"
                                    maxLength={500}
                                    value={note}
                                    onChange={(e) => setNote(e.target.value)}
                                  />
                                  <SelectField
                                    label="关联正式决定（仅复核或不采纳时保存）"
                                    description={decisionSymbol ? instrumentLink(decisionSymbol) : undefined}
                                    value={decision}
                                    onChange={setDecision}
                                    options={[
                                      { value: "none", label: "不关联" },
                                      ...(data.decisions ?? [])
                                        .filter((d) => d.current && d.symbol)
                                        .map((d) => ({
                                          value: d.id,
                                          label:
                                            stockLabel(d.symbol ?? "—") +
                                            " · " +
                                            d.name +
                                            " · " +
                                            formatChinaDateTime(d.at) +
                                            " · " +
                                            { approved: "批准", deferred: "暂缓", rejected: "拒绝" }[
                                              d.choice
                                            ],
                                        })),
                                    ]}
                                  />
                                  <InlineGroup align="stretch">
                                    {["review", "reject"].map((action) => (
                                      <Button
                                        key={action}
                                        variant={"outline"}
                                        disabled={pending || !note.trim()}
                                        onClick={() =>
                                          mutation.mutate({
                                            action,
                                            note,
                                            revision: detail.revision,
                                            decision_id:
                                              decision !== "none" && ["review", "reject"].includes(action)
                                                ? decision
                                                : undefined,
                                          })
                                        }
                                      >
                                        {actions[action]}
                                      </Button>
                                    ))}
                                  </InlineGroup>
                                </>
                              )}
                              <SummaryTable
                                title="复核历史"
                                headers={["时间", "操作", "说明", "正式决定与核验"]}
                                rows={detail.reviews.map((r) => {
                                  const d = data.decisions?.find((item) => item.id === r.decision_id);
                                  const params =
                                    d &&
                                    new URLSearchParams({
                                      portfolio: d.portfolio,
                                      account: d.account,
                                      decision: d.id,
                                    });
                                  return [
                                    formatChinaDateTime(r.at),
                                    <>{actions[r.action] ?? "历史记录"}{r.reference?.code && " · "+r.reference.code}
                                    {r.reference?.symbol && <> · {instrumentLink(r.reference.symbol)}</>}</>,
                                    r.reference?.flows
                                      ? r.note +
                                        " · " +
                                        Object.entries(r.reference.flows)
                                          .map(([c, v]) => c + " " + money(v))
                                          .join("、")
                                      : r.note,
                                    d ? (
                                      <Go
                                        key={d.id}
                                        href={
                                          (d.current ? "/reviews/decisions?" : "/decisions/records?") + params
                                        }
                                      >
                                        {d.name} ·{" "}
                                        {!d.current
                                          ? "已失效"
                                          : d.result
                                            ? {
                                                completed: "已完成",
                                                partial: "部分执行",
                                                not_executed: "未执行",
                                                deviated: "存在偏差",
                                              }[d.result]
                                            : "待核验"}
                                      </Go>
                                    ) : r.decision_id ? (
                                      "不可用"
                                    ) : (
                                      "—"
                                    ),
                                  ];
                                })}
                              />
                            </CardContent>
                          </Card>
                        </TabsContent>
                      </Tabs>
                    </WorkspaceGroup>
                  </>
                )
              )}
            </>
          )}
        </>
      )}
      {validation && scope === "actual" && <Actual token={token} owner={owner} write={write} />}
      {validation && scope === "studies" && (
        <Card>
          <CardHeading
            title="主观判断的增量"
            description="各研究项目按自己的母集、成本与期限对照，结果不计入组合收益。"
          />
          <CardContent>
            <PagedItems items={data.studies} size={2} label="主观判断增量">
              {(visibleItems) =>
                visibleItems.map((s) => (
                  <div key={s.id}>
                    <Go href={"/research/projects/" + s.project + "#fusion-studies"}>{s.title}</Go>
                    {s.origin === "synthetic" ? "合成样本" : "项目证据"} · {s.start} 至 {s.end} · 人工增量{" "}
                    {rate(s.report.incremental_net_return)}
                    <SummaryTable
                      title="纸面对照"
                      headers={["分组", "入选", "净收益", "回撤", "研究分钟"]}
                      numeric={[1, 2, 3, 4]}
                      rows={s.report.arms.map((a) => [
                        { q: "纯量化", qh: "量化加人工", h: "纯主观" }[a.arm],
                        a.selected,
                        rate(a.net_return),
                        rate(a.drawdown),
                        a.research_minutes,
                      ])}
                    />
                  </div>
                ))
              }
            </PagedItems>
            {!data.studies.length && "尚无完成的纸面对照。"}
            <Go href="/research/projects">研究项目</Go>
            <Go href="/quant/experiments">实验与回测</Go>
          </CardContent>
        </Card>
      )}
    </>
  );
}

function Editor({
  initial,
  names,
  pending,
  save,
}: {
  initial: Plan;
  names: Record<string, string>;
  pending: boolean;
  save: (p: Plan) => void;
}) {
  const [plan, setPlan] = useState(initial);
  const allocated = Object.values(plan.weights).reduce((a, b) => a + b, 0);
  const invalid =
    allocated > 100 ||
    !allocated ||
    plan.confirmations > Object.keys(plan.weights).length ||
    Object.entries(plan.weights).some(
      ([c, w]) => plan.capital * w < 100000 || (!plan.financing && c.startsWith("F")),
    );
  return (
    <Card>
      <CardHeading
        title="组合草稿"
        description="权重填 0 即不参与。每个账户至少 1,000 元，合计不超过 100%。融资方案须单独开启模拟融资。"
      />
      <CardContent>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!invalid && !pending) save(plan);
          }}
        >
          <FieldGroup>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {(
                [
                  ["name", "组合名称", "text"],
                  ["capital", "本金（元）", "number"],
                  ["start", "回放起点", "date"],
                  ["end", "回放终点", "date"],
                  ["confirmations", "最少入选方案数", "number"],
                  ["portfolio_stock", "组合单股上限（%）", "number"],
                  ["portfolio_industry", "组合行业上限（%）", "number"],
                  ["gross_limit", "总市值上限（%）", "number"],
                  ["cap", "单股新开仓上限（%）", "number"],
                  ["industry_cap", "单行业新开仓上限（%）", "number"],
                ] as const
              ).map(([key, label, type]) => (
                <Field key={key}>
                  <FieldLabel htmlFor={key}>{label}</FieldLabel>
                  {type === "date" ? (
                    <DatePicker
                      id={key}
                      aria-label={label}
                      value={plan[key]}
                      minDate="2020-07-06"
                      maxDate="2026-12-11"
                      onChange={(v) => {
                        if (v) setPlan({ ...plan, [key]: v });
                      }}
                    />
                  ) : (
                    <Input
                      id={key}
                      type={type}
                      value={plan[key]}
                      required
                      maxLength={60}
                      min={key === "capital" ? 1000 : 1}
                      max={key === "capital" ? 100000000 : key === "confirmations" ? 7 : 150}
                      onChange={(e) =>
                        setPlan({
                          ...plan,
                          [key]: type === "number" ? Number(e.target.value) : e.target.value,
                        })
                      }
                    />
                  )}
                </Field>
              ))}
              {(["trend", "financing"] as const).map((k) => (
                <Field key={k} orientation="horizontal">
                  <Checkbox
                    id={k}
                    checked={plan[k]}
                    onCheckedChange={(v) => setPlan({ ...plan, [k]: v === true })}
                  />
                  <FieldLabel htmlFor={k}>
                    {k === "trend" ? "启用上证指数 20 日趋势过滤" : "允许模拟融资"}
                  </FieldLabel>
                </Field>
              ))}
            </div>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {Object.entries(names).map(([c, title]) => (
                <Field key={c}>
                  <FieldLabel htmlFor={"w" + c}>
                    {c} · {title}（%）
                  </FieldLabel>
                  <Input
                    id={"w" + c}
                    type="number"
                    min={0}
                    max={100}
                    value={plan.weights[c] ?? ""}
                    placeholder="0"
                    onChange={(e) => {
                      const weights = { ...plan.weights };
                      if (Number(e.target.value)) weights[c] = Number(e.target.value);
                      else delete weights[c];
                      setPlan({ ...plan, weights });
                    }}
                  />
                </Field>
              ))}
            </div>
            <p role="status">
              已分配 {allocated}% ·{" "}
              {invalid
                ? "请核对资金、入选数及融资开关"
                : "预留现金 " + money((plan.capital * (100 - allocated)) / 100) + " 元"}
            </p>
            <Button
              className="w-fit"
              type="submit"
              disabled={invalid || pending || !plan.name.trim() || plan.start > plan.end}
            >
              {pending ? "正在处理" : "冻结并回放"}
            </Button>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  );
}

function Comparison({ detail }: { detail: Detail }) {
  const { replay, forward } = detail;
  function metrics(rows: Summary[]) {
    return (
      <SummaryTable
        title="对照指标"
        headers={[
          "方案",
          "净收益",
          "最大回撤",
          "最差单日",
          "费用和利息（元）",
          "双边成交额 / 本金",
          "重叠日",
          "分歧日",
        ]}
        numeric={[1, 2, 3, 4, 5, 6, 7]}
        rows={rows.map((s) => [
          s.label,
          pct(s.net),
          pct(s.drawdown),
          rate(s.worst),
          money(s.costs),
          pct(s.turnover),
          s.overlap,
          s.opposed,
        ])}
      />
    );
  }
  return (
    <Card>
      <CardHeading
        title="同区间回放"
        description={
          <>
            {replay.start} 至 {replay.end} · 上证指数 {pct(replay.benchmark)}
            。单策略使用全部本金，移除成员后保留其预算为现金。收盘计划按次日开盘撮合，包含费用。历史回放不作为样本外证据。
          </>
        }
      />
      <CardContent layout="stack">
        {replay.filters && (
          <p>
            候选来源 {replay.filters.sources} 个 · 交易日与证券去重后 {replay.filters.before} →{" "}
            {replay.filters.after} · 拦截 {replay.filters.removed} 条成员候选 · 降权 {replay.filters.reduced}{" "}
            条 ·{" "}
            {replay.filters.first_difference
              ? "资金首次变化 " + replay.filters.first_difference
              : "相对固定预算，权益与现金无变化"}
          </p>
        )}
        {metrics(replay.comparisons)}
        {!!replay.experiments?.length && (
          <>
            <p>融合规则重新运行 · 移除成员后重新计算入选方案数，保留原门槛与现金。</p>
            {metrics(replay.experiments.filter((r) => !r.blocked))}
            {replay.experiments
              .filter((r) => r.blocked)
              .map((r) => (
                <p key={r.label}>
                  {r.label} · {r.blocked}
                </p>
              ))}
          </>
        )}
        {replay.regimes && (
          <SummaryTable
            title="前收盘市场环境"
            headers={["前收盘状态", "交易日", "平均日收益", "正收益日占比"]}
            numeric={[1, 2, 3]}
            rows={Object.entries(replay.regimes).map(([label, d]) => [
              label,
              d.count,
              d.count ? pct(d.total / d.count) : null,
              d.count ? pct(d.positive / d.count) : null,
            ])}
          />
        )}
        <Diagnostics summary={replay.comparisons.at(-1)!} capital={detail.plan.capital} />
        <Shadow detail={detail} />
        <p>
          关联决定的已确认成交 · 仅核对同一证券、账户、日期和方向，冲销后不再显示。成交不重复计入组合收益。
        </p>
        <SummaryTable
          title="已确认成交"
          headers={["交易日", "证券", "方向", "数量", "成交价", "入账行"]}
          numeric={[3, 4, 5]}
          rows={(detail.trades ?? []).map((t) => [
            t.day,
            instrumentLink(t.symbol),
            t.side === "buy" ? "买入" : "卖出",
            t.qty,
            t.price,
            t.posting.slice(0, 8) + " · " + t.row,
          ])}
        />
        {forward && (
          <>
            <p>
              归档记录自 {forward.start} 开始 · 按时 {forward.summary.timely} 日 · 已记录{" "}
              {forward.summary.count} 日
            </p>
            <Diagnostics summary={forward.summary} capital={detail.plan.capital} />
            {forward.summary.count > 0 && metrics([forward.summary])}
          </>
        )}
      </CardContent>
    </Card>
  );
}

function Accounts({ detail, owner, token }: { detail: Detail; owner: string; token: string }) {
  const [mode, setMode] = useState(detail.forward ? "forward" : "replay");
  const [index, setIndex] = useState(-1);
  const source = mode === "forward" ? detail.forward : detail.replay;
  const summary = mode === "forward" ? detail.forward?.summary : detail.replay.comparisons.at(-1);
  const days = summary?.daily ?? [];
  const i = index < 0 ? days.length - 1 : index;
  const day = days[i];
  const lookup = useQuery({
    queryKey: ["strategy-center", owner, detail.id, detail.revision, mode, i],
    queryFn: ({ signal }) =>
      getJson<Record<string, Account>>(path + "/" + detail.id + "/day/" + i + "?mode=" + mode, token, signal),
    enabled: !!day && !source?.accounts,
  });
  const accounts = Object.entries(source?.accounts ?? lookup.data ?? {});
  const offset = source?.accounts ? i : 0;
  const positions = accounts.flatMap(
    ([code, a]) => a.days[offset]?.positions.map((p) => ({ ...p, code })) ?? [],
  );
  const exposures = new Map<string, number>();
  for (const p of positions) exposures.set(p.industry, (exposures.get(p.industry) ?? 0) + p.qty * p.close);
  return (
    <Card>
      <CardHeading
        title="独立回放账本"
        description="各成员分别撮合。重叠持仓按市值汇总，方向相反时不跨账户抵销。"
      />
      <CardContent layout="stack">
        {detail.forward && (
          <SelectField
            label="账本"
            value={mode}
            options={{ forward: "归档记录", replay: "过滤后回放" }}
            onChange={(v) => {
              setMode(v);
              setIndex(-1);
            }}
          />
        )}
        {day ? (
          <>
            <DatePickerField
              label="复盘日期"
              id="day"
              aria-label="复盘日期"
              value={day.day}
              minDate={days[0].day}
              maxDate={days.at(-1)?.day}
              onChange={(v) => {
                if (v) setIndex(days.findIndex((d) => d.day >= v));
              }}
            />
            <InlineGroup>
              <Button variant="outline" disabled={!i} onClick={() => setIndex(i - 1)}>
                上一日
              </Button>
              <Button variant="outline" disabled={i === days.length - 1} onClick={() => setIndex(i + 1)}>
                下一日
              </Button>
              权益 {money(day.equity)} 元 · 现金 {money(day.cash)} 元 · 负债 {money(day.debt)} 元
            </InlineGroup>
            {lookup.isLoading && <LoadingState>正在读取当日账本</LoadingState>}
            {lookup.isError && <ApiErrorAlert error={lookup.error} onRetry={() => void lookup.refetch()} />}
            {day.risk && (
              <>
                <p>
                  重叠市值 {money(day.risk.overlap_value)} 元 · 最大单股 {rate(day.risk.stock_max)} · 最大行业{" "}
                  {rate(day.risk.industry_max)} · 全部持仓下跌 10% 的市值变化 {money(day.risk.shock)} 元
                </p>
                {day.risk.breaches.length > 0 && (
                  <p role="alert">收盘超限 · {day.risk.breaches.join("、")}。仅约束开仓，不强制卖出。</p>
                )}
                <SummaryTable
                  key={mode + day.day}
                  title="组合证券合计"
                  headers={["证券", "合计市值（元）", "权益占比"]}
                  numeric={[1, 2]}
                  rows={Object.entries(day.risk.symbols).map(([s, v]) => [
                    instrumentLink(s),
                    money(v),
                    day.equity > 0 ? pct(v / day.equity) : "—",
                  ])}
                />
              </>
            )}
            <Tabs defaultValue="members">
              <TabsList level={2} aria-label="回放账本明细">
                <TabsTrigger value="members">成员账户</TabsTrigger>
                <TabsTrigger value="positions">持仓</TabsTrigger>
                <TabsTrigger value="trades">成交</TabsTrigger>
                <TabsTrigger value="changes">候选变化</TabsTrigger>
                <TabsTrigger value="plans">次日意图</TabsTrigger>
              </TabsList>
              <TabsContent value="members" className="grid gap-3 data-[state=inactive]:hidden">
                <p className="text-sm text-muted-foreground">
                  再平衡差额按扣除预留现金后的成员权益和预算比例计算，负数为调出。变更资金安排请复制草稿并重新验证。
                </p>
                <SummaryTable
                  key={mode + day.day}
                  title="成员账户"
                  headers={[
                    "成员",
                    "预算",
                    "本金",
                    "权益",
                    "损益",
                    "现金",
                    "负债",
                    "回到预算所需净调入",
                    "当日依据",
                  ]}
                  numeric={[1, 2, 3, 4, 5, 6, 7]}
                  rows={accounts.map(([c, a]) => {
                    const d = a.days[offset];
                    return [
                      c,
                      detail.plan.weights[c] + "%",
                      money(a.capital),
                      money(d.equity),
                      money(d.equity - a.capital - (d.net_transfers ?? 0)),
                      money(d.cash),
                      money(d.debt),
                      money(
                        ((day.equity - (summary?.reserve ?? 0)) * detail.plan.weights[c]) /
                          Object.values(detail.plan.weights).reduce((a, b) => a + b, 0) -
                          d.equity,
                      ),
                      d.reason + (mode === "forward" && d.replayed ? " · 补算" : ""),
                    ];
                  })}
                />
              </TabsContent>
              <TabsContent value="positions" className="grid gap-3 data-[state=inactive]:hidden">
                <SummaryTable
                  key={mode + day.day}
                  title="持仓"
                  headers={["成员", "证券", "行业", "股数", "成本", "收盘", "市值"]}
                  numeric={[3, 4, 5, 6]}
                  rows={positions.map((p) => [
                    p.code,
                    instrumentLink(p.symbol),
                    p.industry,
                    p.qty,
                    money(p.cost),
                    money(p.close),
                    money(p.qty * p.close),
                  ])}
                />
                <p>
                  行业市值（元） ·{" "}
                  {Array.from(exposures, ([k, v]) => k + " " + money(v)).join("、") || "空仓"}
                </p>
              </TabsContent>
              <TabsContent value="trades" className="grid gap-3 data-[state=inactive]:hidden">
                <SummaryTable
                  key={mode + day.day}
                  title="成交"
                  headers={["成员", "当日成交", "方向", "数量", "价格", "费用", "状态"]}
                  numeric={[3, 4, 5]}
                  rows={accounts.flatMap(([c, a]) =>
                    a.fills
                      .filter((f) => f.day === day.day)
                      .map((f) => [c, instrumentLink(f.symbol), f.side, f.qty, f.price, money(f.fee), f.status]),
                  )}
                />
              </TabsContent>
              <TabsContent value="changes" className="grid gap-3 data-[state=inactive]:hidden">
                <SummaryTable
                  key={mode + day.day}
                  title="候选变化"
                  headers={["成员", "候选证券", "原权重", "过滤后", "依据", "核对"]}
                  numeric={[2, 3]}
                  rows={accounts.flatMap(([code, a]) => {
                    const audit = a.days[offset].filter;
                    if (!audit) return [];
                    return audit.before.map((r) => {
                      const after = audit.after.find((item) => item.symbol === r.symbol);
                      const event = {
                        day: day.day,
                        label: [
                          detail.plan.name,
                          code,
                          mode === "forward"
                            ? a.days[offset].replayed
                              ? "归档记录补算候选"
                              : "归档记录候选"
                            : "回放候选",
                        ].join(" · "),
                        reason:
                          "原权重 " +
                          pct(r.weight) +
                          " · 过滤后 " +
                          (after ? pct(after.weight) : "未入选") +
                          " · 方案摘要 " +
                          detail.digest,
                        href: "/strategies/portfolios?id=" + detail.id,
                      };
                      return [
                        code,
                        instrumentLink(r.symbol),
                        pct(r.weight),
                        after ? pct(after.weight) : "—",
                        !audit.market_allowed
                          ? "市场趋势未通过"
                          : !after
                            ? "入选方案不足"
                            : after.weight < r.weight - 1e-10
                              ? "仓位上限"
                              : "保留候选",
                        <InlineGroup key="candidate">
                          <ReviewButton symbol={r.symbol} event={event} />
                          <EvidenceLink symbol={r.symbol} event={event} />
                        </InlineGroup>,
                      ];
                    });
                  })}
                />
              </TabsContent>
              <TabsContent value="plans" className="grid gap-3 data-[state=inactive]:hidden">
                <SummaryTable
                  key={mode + day.day}
                  title="次日意图"
                  headers={["成员", "计划日", "证券", "方向", "数量", "理由"]}
                  numeric={[4]}
                  rows={accounts.flatMap(([c, a]) =>
                    a.days[offset].signals.map((s) => [
                      c,
                      s.due,
                      instrumentLink(s.symbol),
                      s.side,
                      s.qty,
                      s.reason,
                    ]),
                  )}
                />
              </TabsContent>
            </Tabs>
          </>
        ) : (
          <p>等待 {source?.start} 起的首个收盘。交易日 17 点后可更新。</p>
        )}
      </CardContent>
    </Card>
  );
}
