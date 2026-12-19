import { FieldGroup } from "@/components/ui/field";
import { instrumentLink } from "@/features/market/instrument-link";
import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { History, Pause, Play, Settings2 } from "lucide-react";
import { useState } from "react";
import { InlineGroup } from "@/components/layout/inline-group";
import { InputField } from "@/components/ui/input-field";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { SelectField } from "@/components/ui/select-field";
import { Textarea } from "@/components/ui/textarea";
import { postJson } from "@/lib/api/core";
import { formatChinaDateTime } from "@/lib/time";
import {
  dividendMarginCodes,
  usesFinancing,
  type Run,
  type Workspace,
  type Rules,
  type Intervention,
  type ControlState,
  executionSignals,
  type Signal,
  money,
} from "./model";

const defaults: Rules = { budget: 100, loss: 5, take: 1.5, days: 20 };
const names = {
  fee_account: "切换账户类型",
  financing: "调整融资比例",
  switch: "切换红利基准",
  restart: "从归档设置新建跟踪",
  pause: "暂停跟踪",
  resume: "恢复跟踪",
  configure: "调整运行设置",
  rebuild: "重新计算",
  adjust: "调整计划",
  skip: "本次跳过",
  restore: "撤销调整",
  exit: "人工退出计划",
};
type Action = Exclude<keyof typeof names, "fee_account">;
const commonReasons: Record<Action, string[]> = {
  financing: ["调整融资预算", "降低负债", "停止新增融资"],
  pause: ["暂时停止交易", "等待账户核对"],
  resume: ["账户已核对", "恢复日常跟踪"],
  rebuild: ["已更新券商流水", "重新核对持仓"],
  configure: ["调整仓位预算", "更新风险偏好", "更换跟踪账户"],
  switch: ["调整核心股数量", "调整持仓集中度"],
  restart: ["恢复原策略跟踪"],
  adjust: ["可用资金变化", "券商交易限制", "降低仓位"],
  skip: ["本次不参与", "未能成交", "资金不足"],
  restore: ["撤销误操作", "按原计划执行"],
  exit: ["主动降低风险", "需要释放资金"],
};
const labels = {
  budget: "开仓预算比例（%）",
  loss: "成本止损幅度（%）",
  take: "收盘止盈幅度（%）",
  days: "最长持有交易日",
};
function ruleText(r: Rules) {
  return (
    (r.budget === 0 ? "只卖不买" : "开仓预算 " + r.budget + "%") +
    " · 止损 −" +
    r.loss +
    "% · 止盈 +" +
    r.take +
    "% · 最长 " +
    r.days +
    " 日"
  );
}
function planText(s: Signal | null | undefined) {
  return s
    ? executionSignals([s]).map(p => (p.funding ?? p.side) + " " + p.qty + (s.symbol.startsWith("5") ? " 份" : " 股")).join(" + ") +
      (s.limit ? " · 限价 " + (s.symbol.startsWith("5") ? s.limit.toFixed(3) : money(s.limit)) + " 元" : "")
    : s === null
      ? "跳过"
      : "无计划";
}
function describe(event: Intervention, state: ControlState, data: Workspace) {
  if (event.action === "fee_account") return state.fee_account === "ordinary" ? "普通账户" : "信用账户";
  if (event.action === "financing") return "融资比例 " + (state.financing_pct ?? 0) + "%";
  if (event.symbol) {
    const value =
      event.symbol in state.changes
        ? state.changes[event.symbol]
        : event.original.find((s) => s.symbol === event.symbol);
    return planText(value);
  }
  return [
    state.strategy,
    data.accounts.find((a) => a.id === state.account_id)?.name ?? state.account_id,
    state.strategy.startsWith("DIV-") ? "固定规则" : ruleText(state.rules),
    state.paused ? "暂停" : "跟踪中",
  ].join(" · ");
}

export function LiveControls({
  run,
  data,
  token,
  write,
  onUpdated,
}: {
  run: Run;
  data: Workspace;
  token: string;
  write: boolean;
  onUpdated: (watch: boolean, id?: string) => void;
}) {
  const [draft, setDraft] = useState<{ action: Action; symbol?: string; version?: number }>();
  const [log, setLog] = useState(false);
  const [account, setAccount] = useState("");
  const [code, setCode] = useState("");
  const [rules, setRules] = useState<Record<keyof Rules, string>>({
    budget: "",
    loss: "",
    take: "",
    days: "",
  });
  const [reason, setReason] = useState("");
  const [qty, setQty] = useState("");
  const [limit, setLimit] = useState("");
  const query = useQueryClient();
  const action = draft?.action;
  const configuring = action === "configure" || action === "restart";
  const originals = run.original ?? run.signals;
  const changes = run.changes ?? {};
  const entries = run.interventions ?? [];
  const usable =
    write && run.active && !run.paused && !run.expired && !run.error && !run.rebuild && Boolean(run.due);
  const editable = write && run.active;
  const occupied = data.runs.filter((r) => r.active && r.id !== run.id);
  const accounts = data.accounts.filter((a) => !occupied.some((r) => r.account_id === a.id));
  const auction = run.strategy.startsWith("DDR-");
  const dividend = auction || run.strategy.startsWith("DIV-");
  const strategies = data.benchmarks.filter(
    (b) => !b.code.startsWith("DIV-") && !b.code.startsWith("DDR-") && !occupied.some((r) => r.strategy === b.code),
  );
  const selected = originals.find((s) => s.symbol === draft?.symbol);
  const buy = action === "adjust" && selected?.side === "买入";
  const size = action === "adjust" || action === "exit";
  const holding = run.positions.find((p) => p.symbol === draft?.symbol);
  const maximum = selected?.qty ?? holding?.available ?? holding?.qty ?? 0;
  const numeric = {
    budget: Number(rules.budget),
    loss: Number(rules.loss),
    take: Number(rules.take),
    days: Number(rules.days),
  };
  const alternatives = data.benchmarks.filter(
    (b) => b.code.startsWith("DIV-") && b.code !== run.strategy &&
      (run.fee_account !== "ordinary" || !dividendMarginCodes.includes(b.code)) &&
      !occupied.some((r) => r.strategy === b.code),
  );
  const switching = action === "switch";
  const valid = switching ? alternatives.some((b) => b.code === code) : configuring
    ? accounts.some((a) => a.id === account) &&
      strategies.some((s) => s.code === code) &&
      rules.budget !== "" &&
      numeric.budget >= 0 &&
      numeric.budget <= 100 &&
      numeric.loss > 0 &&
      numeric.loss < 100 &&
      numeric.take > 0 &&
      Number.isFinite(numeric.take) &&
      Number.isInteger(numeric.days) &&
      numeric.days >= 1 &&
      numeric.days <= 120
    : !size ||
      (Number.isInteger(Number(qty)) &&
        Number(qty) > 0 &&
        Number(qty) <= maximum &&
        (!buy || (Number(limit) > 0 && Number(limit) <= Number(selected?.limit))));
  const mutation = useMutation({
    mutationFn: () =>
      postJson<{ id: string }, object>(
        "/api/v1/resonance/" + run.id + "/intervene",
        {
          action,
          reason: reason.trim(),
          version: draft?.version,
          ...(switching ? { strategy: code } : {}),
          ...(configuring ? { strategy: code, account_id: account, rules: numeric } : {}),
          ...(draft?.symbol ? { symbol: draft.symbol, due: run.due } : {}),
          ...(size ? { qty: Number(qty) } : {}),
          ...(buy ? { limit: Number(limit) } : {}),
        },
        token,
      ),
    onSuccess: async (result) => {
      setDraft(undefined);
      onUpdated(
        switching || action === "resume" || action === "restart" || (!run.paused && (configuring || action === "rebuild")),
        switching || action === "restart" ? result.id : undefined,
      );
      await query.invalidateQueries({ queryKey: ["resonance"] });
    },
    onError: () => void query.invalidateQueries({ queryKey: ["resonance"] }),
  });
  function fill(v: Rules) {
    setRules({ budget: String(v.budget), loss: String(v.loss), take: String(v.take), days: String(v.days) });
  }
  function open(a: Action, symbol?: string, prior?: ControlState) {
    mutation.reset();
    setLog(false);
    setReason("");
    setCode(a === "switch" ? "" : prior?.strategy ?? run.strategy);
    setAccount(prior?.account_id ?? run.account_id ?? "");
    fill(prior?.rules ?? run.rules ?? defaults);
    const plan = changes[symbol ?? ""] ?? originals.find((s) => s.symbol === symbol);
    const position = run.positions.find((p) => p.symbol === symbol);
    setQty(String(plan?.qty ?? position?.available ?? position?.qty ?? ""));
    setLimit(String(plan?.limit ?? ""));
    setDraft({ action: a, symbol, version: run.version });
  }

  return (
    <>
      <Card>
        <CardHeader layout="toolbar">
          <div className="grid gap-1">
            <CardTitle className="flex items-center gap-2">
              实盘管理
              <Badge variant="secondary">
                {!run.active
                  ? "已归档"
                  : run.paused
                    ? "已暂停"
                    : run.rules?.budget === 0
                      ? "只卖不买"
                      : "跟踪中"}
              </Badge>
            </CardTitle>
            <CardDescription>
              {auction ? "竞价版 · 可缩减单笔计划或跳过，后续按已确认持仓重算" : dividend
                ? (run.fee_account === "ordinary" ? "普通账户" : "信用账户") + " · 每月第 " + run.phase + " 个调仓周 · 变更基准或周位请先归档"
                : ruleText(run.rules ?? defaults)}
            </CardDescription>
          </div>
          <InlineGroup>
            {!dividend && !run.active && write ? (
              <Button variant="outline" size="sm" onClick={() => open("restart")}>
                从归档设置新建跟踪
              </Button>
            ) : null}
            {editable ? (
              <>
                <Button variant="outline" size="sm" onClick={() => open(run.paused ? "resume" : "pause")}>
                  {run.paused ? <Play /> : <Pause />}
                  {run.paused ? "恢复跟踪" : "暂停跟踪"}
                </Button>
                {run.strategy.startsWith("DIV-") && run.paused && alternatives.length > 0 && (
                  <Button type="button" variant="outline" size="sm" onClick={() => open("switch")}>
                    切换红利基准
                  </Button>
                )}
                {!dividend && (
                  <Button size="sm" variant="outline" onClick={() => open("configure")}>
                    <Settings2 />
                    运行设置
                  </Button>
                )}
                {!run.paused && run.review_changes ? (
                  <Button size="sm" variant="outline" onClick={() => open("rebuild")}>
                    重新计算
                  </Button>
                ) : null}
              </>
            ) : null}
            <Button size="sm" variant="ghost" onClick={() => setLog(true)}>
              <History />
              调整记录 · {entries.length}
            </Button>
          </InlineGroup>
        </CardHeader>
        {run.paused ? (
          <CardContent className="text-sm text-muted-foreground">
            已暂停盘后计算和买卖提示。券商持仓、挂单不会改变，仍可核对和补录实际成交。
          </CardContent>
        ) : null}
        {usable && (originals.length || run.positions.length) ? (
          <CardContent layout="grid" spacing="compact">
            <span className="text-xs text-muted-foreground">
              仅调整 {run.due} 的开盘计划。
              {dividend ? "未执行部分按实际持仓重算。" : "跳过卖出后，未清仓的退出信号下一交易日仍会顺延。"}
            </span>
            {Array.from(
              new Set([...originals.map((s) => s.symbol), ...run.positions.map((p) => p.symbol)]),
            ).map((symbol) => {
              const original = originals.find((s) => s.symbol === symbol);
              const pos = run.positions.find((p) => p.symbol === symbol);
              const changed = symbol in changes;
              return (
                <div key={symbol} className="flex flex-wrap items-center justify-between gap-2 border-t pt-3">
                  <div className="grid gap-1 text-sm">
                    <strong>
                      {instrumentLink(symbol, original?.name ?? pos?.name)}
                    </strong>
                    <span className="text-muted-foreground">
                      {original ? planText(original) : "持有 " + pos?.qty + " 股"}
                      {changed ? " → " + planText(changes[symbol]) : ""}
                    </span>
                  </div>
                  <InlineGroup align="stretch">
                    {original ? (
                      <>
                        <Button size="sm" variant="outline" onClick={() => open("adjust", symbol)}>
                          调整数量{original.side === "买入" ? "与限价" : ""}
                        </Button>
                        {changes[symbol] !== null ? (
                          <Button variant="outline" size="sm" onClick={() => open("skip", symbol)}>
                            本次跳过
                          </Button>
                        ) : null}
                      </>
                    ) : !dividend && !pos?.stale && pos?.available !== 0 ? (
                      <Button variant="outline" size="sm" onClick={() => open("exit", symbol)}>
                        计划卖出
                      </Button>
                    ) : null}
                    {changed ? (
                      <Button variant="ghost" size="sm" onClick={() => open("restore", symbol)}>
                        撤销调整
                      </Button>
                    ) : null}
                  </InlineGroup>
                </div>
              );
            })}
          </CardContent>
        ) : null}
      </Card>
      <Dialog
        open={Boolean(draft)}
        onOpenChange={(v) => {
          if (!v && !mutation.isPending) setDraft(undefined);
        }}
      >
        <DialogContent size="form">
          <DialogHeader>
            <DialogTitle>
              {run.strategy} · {action && names[action]}
            </DialogTitle>
            <DialogDescription>
              {run.actual?.account ?? "实盘跟踪"} · 只修改 Wealth OS 的跟踪和计划，不会下单、撤单或改写成交。
            </DialogDescription>
          </DialogHeader>
          {switching && (
            <FieldGroup>
              <SelectField
                label="新红利基准"
                value={code}
                onChange={setCode}
                options={alternatives.map((b) => ({ value: b.code, label: b.name }))}
                description={`归档当前运行，保留第 ${run.phase} 调仓周。新基准沿用已确认现金和 ${run.positions.length} 项持仓，重新计算委托。${dividendMarginCodes.includes(code) ? "新策略允许高频入选股融资，最高为净资产的 100%，请核对授信。" : usesFinancing(run) ? "新策略只用现金，请先清偿融资负债。" : "新策略只用现金。"}请先在券商端核对未成交委托。`}
              />
            </FieldGroup>
          )}
          {action === "restart" ? (
            <p className="text-sm">
              仅复用运行参数。将从当前已确认账本新建跟踪，保留原归档，不继承旧委托。请选择空闲的策略和账户。
            </p>
          ) : null}
          {configuring ? (
            <>
              {!accounts.some((a) => a.id === account) || !strategies.some((b) => b.code === code) ? (
                <p role="alert" className="text-sm text-destructive">
                  原账户或基准不可用，请选择未占用的账户与基准。
                </p>
              ) : null}
              <ContentLayout layout="pair" spacing="compact">
                <SelectField
                  label="策略基准"
                  value={code}
                  onChange={setCode}
                  options={strategies.map((b) => ({ value: b.code, label: b.code + " · " + b.name }))}
                />
                <SelectField
                  label="跟踪账户"
                  value={account}
                  onChange={setAccount}
                  options={accounts.map((a) => ({
                    value: a.id,
                    label: a.name + " · " + money(Number(a.cash)) + " 元",
                  }))}
                />
                {(Object.keys(labels) as (keyof Rules)[]).map((k) => (
                  <Field key={k}>
                    <FieldLabel htmlFor={"rule-" + k}>{labels[k]}</FieldLabel>
                    <Input
                      id={"rule-" + k}
                      type="number"
                      step={k === "days" ? 1 : "any"}
                      value={rules[k]}
                      onChange={(e) => setRules({ ...rules, [k]: e.target.value })}
                    />
                  </Field>
                ))}
              </ContentLayout>
              <InlineGroup align="stretch">
                <Button size="sm" variant="outline" onClick={() => fill({ ...numeric, budget: 0 })}>
                  只卖不买
                </Button>
                <Button size="sm" variant="ghost" onClick={() => fill(defaults)}>
                  重置参数
                </Button>
              </InlineGroup>
              <p className="text-sm text-muted-foreground">
                预算按原策略计划的 0–100% 缩放，融资组仍可能超出可用现金。止损填正数且低于
                100，止盈须大于零，持有期 1–120 个交易日。退出规则也应用于已有持仓。
              </p>
              {account !== run.account_id && action !== "restart" ? (
                <Alert>
                  <AlertTitle>将切换跟踪账户</AlertTitle>
                  <AlertDescription>
                    旧账户停止跟踪，不转移资金或持仓。新账户全部持仓将纳入计算，请确认旧账户未完成的交易已核对。
                  </AlertDescription>
                </Alert>
              ) : null}
              {code.startsWith("F") ? (
                <p className="text-sm">融资账户的实际授信、负债和担保比例仍需在券商核实。</p>
              ) : null}
            </>
          ) : null}
          {action === "pause" ? (
            <p className="text-sm">
              暂停后不再生成买卖提示，包含止损提示。若只想停止开仓，请在运行设置中选择「只卖不买」。
            </p>
          ) : null}
          {action === "resume" ? (
            <p className="text-sm">恢复后按当前已确认账本和最近收盘核对计划。暂停期间不会补造交易。</p>
          ) : null}
          {action === "configure" || action === "rebuild" ? (
            <p className="text-sm font-medium">
              将清除本次临时修改和顺延退出计划，{run.paused ? "恢复跟踪后" : "保存后"}
              按当前规则重新判断，历史记录保留。
            </p>
          ) : null}
          {draft?.symbol ? (
            <ContentLayout layout="grid" spacing="compact">
              <p className="text-sm">
                {run.due} · {instrumentLink(draft.symbol, selected?.name ?? holding?.name)} ·{" "}
                {selected ? planText(selected) : "持仓 " + maximum + " 股"}
              </p>
              {size ? (
                <ContentLayout layout="pair" spacing="compact">
                  <Field>
                    <FieldLabel htmlFor="manual-qty">计划数量（最多 {maximum} {selected?.symbol.startsWith("5") ? "份" : "股"}）</FieldLabel>
                    <Input
                      id="manual-qty"
                      type="number"
                      min={1}
                      max={maximum}
                      value={qty}
                      onChange={(e) => setQty(e.target.value)}
                    />
                  </Field>
                  {buy ? (
                    <InputField
                      label="买入限价（元）"
                      id="manual-limit"
                      type="number"
                      min={0.01}
                      step={selected?.symbol.startsWith("5") ? 0.001 : 0.01}
                      max={selected?.limit ?? undefined}
                      value={limit}
                      onChange={(e) => setLimit(e.target.value)}
                    />
                  ) : null}
                </ContentLayout>
              ) : null}
              {action === "restore" ? <p className="text-sm">将恢复为{planText(selected)}。</p> : null}
              <p className="text-sm text-muted-foreground">
                仅对本次开盘生效。
                {selected?.side === "买入"
                  ? "买入数量与限价不得超过原计划。"
                  : "卖出前请核对券商可卖数量，已有退出信号可能顺延。"}
              </p>
            </ContentLayout>
          ) : null}
          <Field>
            <FieldLabel htmlFor="control-reason">调整原因（必填）</FieldLabel>
            <InlineGroup align="stretch">
              {action &&
                commonReasons[action].map((text) => (
                  <Button
                    key={text}
                    type="button"
                    variant={reason === text ? "secondary" : "outline"}
                    size="sm"
                    disabled={mutation.isPending}
                    onClick={() => setReason(text)}
                  >
                    {text}
                  </Button>
                ))}
            </InlineGroup>
            <Textarea
              id="control-reason"
              value={reason}
              maxLength={300}
              onChange={(e) => setReason(e.target.value)}
            />
          </Field>
          {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
          {draft?.version !== run.version ? (
            <p role="alert" className="text-sm text-destructive">
              数据已变化，请关闭后重新核对。
            </p>
          ) : null}
          <DialogFooter className="sticky bottom-0 bg-card">
            <Button variant="outline" disabled={mutation.isPending} onClick={() => setDraft(undefined)}>
              取消
            </Button>
            <Button
              disabled={!valid || !reason.trim() || mutation.isPending || draft?.version !== run.version}
              onClick={() => mutation.mutate()}
            >
              确认{action && names[action]}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={log} onOpenChange={setLog}>
        <DialogContent size="form">
          <DialogHeader>
            <DialogTitle>调整记录</DialogTitle>
            <DialogDescription>按时间倒序保留原始信号与人工修改，恢复设置仍需重新确认。</DialogDescription>
          </DialogHeader>
          {!entries.length ? <p className="text-sm">尚无调整记录。</p> : null}
          {[...entries].reverse().map((event) => (
            <div key={event.version} className="grid gap-2 border-t pt-3 text-sm">
              <strong>
                {names[event.action]} {event.symbol && instrumentLink(event.symbol, event.original.find(s => s.symbol === event.symbol)?.name)} ·{" "}
                {formatChinaDateTime(event.at)}
              </strong>
              <span className="break-words">{event.reason}</span>
              {event.due ? (
                <span className="text-xs text-muted-foreground">对应开盘日 {event.due}</span>
              ) : null}
              {!event.symbol && event.original.length ? (
                <div className="grid gap-1 text-xs text-muted-foreground">
                  {event.original.map((o) => (
                    <span key={o.symbol}>
                      原信号　{instrumentLink(o.symbol, o.name)} · {planText(o)}
                    </span>
                  ))}
                </div>
              ) : null}
              <span className="text-muted-foreground">原设置　{describe(event, event.before, data)}</span>
              <span>调整后　{describe(event, event.after, data)}</span>
              {editable && event.action === "configure" ? (
                <Button
                  size="sm"
                  variant="outline"
                  className="w-fit"
                  onClick={() => open("configure", undefined, event.before)}
                >
                  恢复此次修改前的设置
                </Button>
              ) : null}
            </div>
          ))}
        </DialogContent>
      </Dialog>
    </>
  );
}
