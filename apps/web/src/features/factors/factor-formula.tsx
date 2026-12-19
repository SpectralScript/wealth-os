import { ArrowRight } from "lucide-react";
import { useState } from "react";

import { WorkspaceBoardHeader } from "@/components/layout/workspace-board-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Detail = OpenApiSchemas["FactorDetailRead"];
type Coverage = OpenApiSchemas["FactorCoverageRead"];

// 只转换含义明确的登记语句。N 是规则中的参数，不能用含预热期的观测窗口替换。
const expressions = new Map([
  ["最近 N 个日收益的样本标准差", "std(最近(日收益, N), ddof=1)"],
  ["最近 N 个日收益中的最大值", "max(最近(日收益, N))"],
  ["最近 N 个日收益中的最小值", "min(最近(日收益, N))"],
  ["真实波幅 TR 的 N 期简单均值", "SMA(TR, N)"],
]);

// 仅对无歧义的单一顶层除法做二维排版。保留嵌套函数、括号和复合表达式的原始顺序。
export function factorFraction(source: string) {
  const formula = source.trim();
  const stack: string[] = [];
  const pairs = new Map([["(", ")"], ["（", "）"], ["[", "]"]]);
  let slash = -1;
  let end = formula.length;
  for (let index = 0; index < formula.length; index++) {
    const token = formula[index];
    const closing = pairs.get(token);
    if (closing) stack.push(closing);
    else if (")]）".includes(token)) {
      if (stack.pop() !== token) return;
    } else if (!stack.length) {
      if (token === "／" || (token === "/" && /\s/.test(formula[index - 1]) && /\s/.test(formula[index + 1]))) {
        if (slash >= 0) return;
        slash = index;
      } else if ("+-−－＋*×÷/，；。:：,;=<>≤≥".includes(token)) {
        if (slash < 0 || !/^[−－-]\s*1$/.test(formula.slice(index))) return;
        end = index;
        break;
      }
    }
  }
  if (stack.length || slash < 1) return;
  const numerator = formula.slice(0, slash).trim();
  const denominator = formula.slice(slash + 1, end).trim();
  if (!denominator || !numerator) return;
  return { numerator, denominator, suffix: formula.slice(end) };
}

export function FactorFormula({ coverage, compact = false }: { coverage: Coverage; compact?: boolean }) {
  const source = coverage.formula.trim();
  if (!source) return <span className="text-sm text-muted-foreground">未登记计算口径</span>;
  const expression = expressions.get(source) ?? source;
  const fraction = factorFraction(expression);
  const equation = fraction || expressions.has(source) || /^[a-zA-Z]+\(.*\)$|^√|[−－×÷]/.test(expression);
  return <div className={compact ? "min-w-0 text-sm" : "min-w-0 rounded-lg bg-muted/50 px-3 py-6 text-base sm:text-xl"}>
    {fraction && <span className="sr-only">{coverage.code} = <span>{source}</span></span>}
    <div aria-hidden={fraction ? true : undefined} className={`flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2 font-medium tabular-nums [overflow-wrap:anywhere] ${compact ? "" : "justify-center"}`}>
      <code className="min-w-0 font-semibold text-primary">{coverage.code} {equation ? "=" : "←"}</code>
      {fraction ? <span className="inline-flex min-w-0 max-w-full items-center gap-2">
        <span className="grid min-w-0 grid-cols-1 text-center">
          <span className="border-b border-current px-2 pb-1">{fraction.numerator}</span>
          <span className="px-2 pt-1">{fraction.denominator}</span>
        </span>
        {fraction.suffix && <span className="shrink-0">{fraction.suffix}</span>}
      </span> : <code className="min-w-0 whitespace-pre-wrap leading-relaxed">{expression}</code>}
    </div>
  </div>;
}

function ruleDeclaration(coverage: Coverage, detail?: Detail) {
  return JSON.stringify({
    code: coverage.code, formula: coverage.formula,
    ...(detail && {
      calculation_id: detail.calculation_id,
      inputs: detail.dependencies.map(({ column }) => column),
      ...(detail.etf_dependencies.length && { etf_inputs: detail.etf_dependencies.map(({ column }) => column) }),
      parameters: detail.parameters,
      window: { length: detail.window_length, unit: detail.window_unit, end_lag: detail.window_end_lag },
      minimum_observations: detail.minimum_observations,
      adjustment: detail.adjustment,
      output_column: detail.output_column, version: detail.version,
    }),
  }, null, 2);
}

function RuleFlow({ detail }: { detail: Detail }) {
  const [etf, setEtf] = useState(!detail.dependencies.length && Boolean(detail.etf_dependencies.length));
  const inputs = etf ? detail.etf_dependencies : detail.dependencies;
  const alternative = detail.dependencies.length > 0 && detail.etf_dependencies.length > 0;
  const parameters = Object.entries(detail.parameters).filter(([, value]) =>
    typeof value === "boolean" || typeof value === "number");
  const stages = [
    { label: etf ? "ETF 输入" : "输入字段", values: inputs.map(({ column }) => column) },
    { label: detail.calculation_id === "identity" ? "直接取值" : "计算规则", values: [detail.calculation_id] },
    { label: "输出字段", values: [detail.output_column] },
  ];
  return <figure aria-label="因子计算流程" className="grid min-w-0 gap-3">
    {alternative && <div className="flex gap-2" role="group" aria-label="流程输入">
      <Button size="sm" variant={etf ? "outline" : "secondary"} aria-pressed={!etf} onClick={() => setEtf(false)}>默认输入</Button>
      <Button size="sm" variant={etf ? "secondary" : "outline"} aria-pressed={etf} onClick={() => setEtf(true)}>ETF 输入</Button>
    </div>}
    <ol className="grid min-w-0 items-center gap-2 md:grid-cols-3">
      {stages.map(({ label, values }, index) => <li key={label} className="flex min-w-0 flex-col items-center gap-2 md:flex-row">
        {index > 0 && <ArrowRight aria-hidden="true" className="size-4 shrink-0 text-primary max-md:rotate-90" />}
        <div className="grid w-full min-w-0 gap-1 text-center">
          <span className="text-xs text-muted-foreground">{label}</span>
          <code className="min-w-0 text-sm font-medium [overflow-wrap:anywhere]">
            {values.length ? values.slice(0, 3).map((value, i) => <span key={i} className="block">{value}</span>) : "未登记"}
          </code>
          {values.length > 3 && <span className="text-xs text-muted-foreground">共 {values.length} 项，详见规则代码</span>}
        </div>
      </li>)}
    </ol>
    {parameters.length > 0 && <div className="flex flex-wrap justify-center gap-2" role="group" aria-label="规则参数">
      {parameters.slice(0, 6).map(([name, value]) =>
        <code className="min-w-0 rounded-md bg-muted px-2 py-1 text-sm [overflow-wrap:anywhere]" key={name}>
          {name} = <strong className="text-primary">{String(value)}</strong>
        </code>)}
      {parameters.length > 6 && <span className="self-center text-xs text-muted-foreground">其余参数详见规则代码</span>}
    </div>}
  </figure>;
}

export function FactorRule({ coverage, detail, note }: { coverage: Coverage; detail?: Detail; note?: string }) {
  const [code, setCode] = useState(false);
  const option = detail?.parameter_options?.find((item) => item.definition_id === detail.factor.name);
  return <Card className="min-w-0 overflow-hidden">
    <WorkspaceBoardHeader title="计算口径" meta={option?.label} actions={
      <Button type="button" size="sm" variant="outline" onClick={() => setCode(!code)}>
        {code ? "查看公式图解" : "查看规则代码"}
      </Button>
    } />
    <CardContent layout="grid">
      {code ? <>
        <span className="text-xs text-muted-foreground">规则声明 · JSON · 只读</span>
        <pre tabIndex={0} aria-label="规则声明" className="max-h-80 min-w-0 overflow-auto whitespace-pre-wrap rounded-lg bg-muted/50 p-4 text-sm leading-6 [overflow-wrap:anywhere]">
          <code>{ruleDeclaration(coverage, detail)}</code>
        </pre>
      </> : <>
        <FactorFormula coverage={coverage} />
        {detail && <RuleFlow detail={detail} />}
      </>}
      {note && <p className="border-t pt-3 text-sm leading-6 text-muted-foreground [overflow-wrap:anywhere]">{note}</p>}
    </CardContent>
  </Card>;
}
